from __future__ import annotations

import re
import uuid
from typing import Any

import httpx

from app.config import Settings
from app.domain.models import SemanticVerdict

# Gemini Embedding 001 cost (~$0.15 / 1M tokens)
_EMBED_COST_PER_M = 0.15
DEFAULT_TENANT_ID = "buyamia_global"
_SPARSE_BUCKETS = 262_144
_TOKEN_RE = re.compile(r"[a-z0-9]+")


def build_lexical_sparse(text: str) -> dict[str, list[Any]]:
    """
    Deterministic FNV-1a 32-bit sparse lexical vector for Qdrant `lexical_sparse` (IDF modifier).
    Captures exact SKU codes, brand tokens, and pack markers alongside dense embeddings.
    """
    counts: dict[int, float] = {}
    for tok in _TOKEN_RE.findall(text.lower()):
        if len(tok) < 2:
            continue
        h = 2166136261
        for b in tok.encode("utf-8"):
            h ^= b
            h = (h * 16777619) & 0xFFFFFFFF
        idx = h % _SPARSE_BUCKETS
        counts[idx] = counts.get(idx, 0.0) + 1.0
    indices = sorted(counts.keys())
    values = [counts[i] for i in indices]
    return {"indices": indices, "values": values}


def build_collection_schema() -> dict[str, Any]:
    """
    Production Buyamia Qdrant Collection Schema:
      - Named Multi-Vectors:
          * text_dense (768d Cosine)  — bilingual ID/EN semantic embeddings
          * image_dense (512d Cosine, on_disk) — multimodal FF&E / OS&E / packaging slot
      - Sparse Vector:
          * lexical_sparse (IDF modifier) — exact SKU, brand, & Indonesian pack markers
      - Filterable HNSW (payload_m=16, m=16) + INT8 Scalar Quantization (4x lower RAM)
    """
    return {
        "vectors": {
            "text_dense": {"size": 768, "distance": "Cosine"},
            "image_dense": {"size": 512, "distance": "Cosine", "on_disk": True},
        },
        "sparse_vectors": {
            "lexical_sparse": {"modifier": "idf"},
        },
        "hnsw_config": {"m": 16, "payload_m": 16},
        "quantization_config": {
            "scalar": {"type": "int8", "quantile": 0.99, "always_ram": True}
        },
    }


class CloudQdrantL2Cache:
    """
    Cloud-Native Multi-Vector, Tenant-Isolated Qdrant L2 Semantic Cache for Option A (Python):
      - Named vectors (`text_dense` 768d + `image_dense` 512d + `lexical_sparse` IDF)
      - Tenant-aware HNSW (`tenant_id` payload index with `is_tenant: true`) for White-Label SaaS
      - Indexed `match` keyword field for O(1) stale `unsure` invalidation
      - INT8 Scalar Quantization (4x RAM reduction)
    """

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.collection = settings.qdrant_collection
        self.client = httpx.AsyncClient(timeout=httpx.Timeout(10.0, connect=3.0))

    async def aclose(self) -> None:
        await self.client.aclose()

    async def _ensure_payload_indexes(self) -> None:
        base = f"{self.settings.qdrant_url}/collections/{self.collection}/index"
        indexes = [
            {"field_name": "tenant_id", "field_schema": {"type": "keyword", "is_tenant": True}},
            {"field_name": "match", "field_schema": "keyword"},
        ]
        for body in indexes:
            try:
                await self.client.put(f"{base}?wait=true", json=body)
            except Exception:
                pass

    async def ensure_collection(self) -> None:
        url = f"{self.settings.qdrant_url}/collections/{self.collection}"
        try:
            r = await self.client.get(url)
            if r.status_code == 200:
                vectors_cfg = (
                    r.json()
                    .get("result", {})
                    .get("config", {})
                    .get("params", {})
                    .get("vectors", {})
                )
                if isinstance(vectors_cfg, dict) and "text_dense" in vectors_cfg:
                    await self._ensure_payload_indexes()
                    return
                # Auto-upgrade legacy single-vector collection to Named Multi-Vectors
                await self.client.delete(url)
            await self.client.put(url, json=build_collection_schema())
            await self._ensure_payload_indexes()
        except Exception:
            pass

    async def embed_cloud(self, text: str) -> tuple[list[float] | None, float]:
        if not self.settings.gemini_api_key:
            return None, 0.0
        url = (
            f"{self.settings.gemini_base_url}/models/"
            f"{self.settings.gemini_embed_model}:embedContent?key={self.settings.gemini_api_key}"
        )
        try:
            r = await self.client.post(
                url,
                json={
                    "content": {"parts": [{"text": text}]},
                    "outputDimensionality": 768,
                },
            )
            if r.status_code != 200:
                return None, 0.0
            vals = r.json().get("embedding", {}).get("values", [])
            if len(vals) != 768:
                return None, 0.0
            est_toks = max(len(text) / 4.0, 4.0)
            embed_cost = (est_toks / 1_000_000.0) * _EMBED_COST_PER_M
            return vals, embed_cost
        except Exception:
            return None, 0.0

    async def lookup(
        self, pair_text: str, tenant_id: str | None = None
    ) -> tuple[SemanticVerdict | None, list[float] | None, float]:
        vec, embed_cost = await self.embed_cloud(pair_text)
        if vec is None:
            return None, None, embed_cost
        tid = (tenant_id or DEFAULT_TENANT_ID).strip() or DEFAULT_TENANT_ID
        try:
            r = await self.client.post(
                f"{self.settings.qdrant_url}/collections/{self.collection}/points/search",
                json={
                    "vector": {"name": "text_dense", "vector": vec},
                    "filter": {"must": [{"key": "tenant_id", "match": {"value": tid}}]},
                    "limit": 1,
                    "with_payload": True,
                    "score_threshold": self.settings.qdrant_threshold,
                },
            )
            if r.status_code != 200:
                return None, vec, embed_cost
            hits = r.json().get("result", [])
            if not hits:
                return None, vec, embed_cost
            top = hits[0]
            raw_v = top.get("payload", {}).get("verdict_json")
            if not raw_v:
                return None, vec, embed_cost
            v = SemanticVerdict.model_validate_json(raw_v)
            v.cache_hit = True
            v.source = "qdrant_l2_semantic_cache"
            v.prompt_tokens = 0
            v.completion_tokens = 0
            v.cost_usd = round(embed_cost, 6)
            v.latency_ms = 0.0
            return v, vec, embed_cost
        except Exception:
            return None, vec, embed_cost

    async def store(
        self,
        pair_hash: str,
        pair_text: str,
        vec: list[float] | None,
        verdict: SemanticVerdict,
        tenant_id: str | None = None,
    ) -> None:
        if vec is None:
            vec, _ = await self.embed_cloud(pair_text)
        if vec is None:
            return
        tid = (tenant_id or DEFAULT_TENANT_ID).strip() or DEFAULT_TENANT_ID
        pt_id = str(uuid.uuid5(uuid.NAMESPACE_OID, f"{tid}:{pair_hash}"))
        vectors_payload: dict[str, Any] = {"text_dense": vec}
        sparse = build_lexical_sparse(pair_text)
        if sparse["indices"]:
            vectors_payload["lexical_sparse"] = sparse
        try:
            await self.client.put(
                f"{self.settings.qdrant_url}/collections/{self.collection}/points?wait=false",
                json={
                    "points": [
                        {
                            "id": pt_id,
                            "vector": vectors_payload,
                            "payload": {
                                "tenant_id": tid,
                                "match": verdict.match,
                                "pair_hash": pair_hash,
                                "pair_text": pair_text,
                                "verdict_json": verdict.model_dump_json(),
                            },
                        }
                    ]
                },
            )
        except Exception:
            pass

    async def clear(self) -> None:
        url = f"{self.settings.qdrant_url}/collections/{self.collection}"
        try:
            await self.client.delete(url)
            await self.ensure_collection()
        except Exception:
            pass

    async def health(self) -> dict[str, Any]:
        try:
            r = await self.client.get(f"{self.settings.qdrant_url}/collections/{self.collection}")
            return {
                "status": "ok" if r.status_code == 200 else "degraded",
                "backend": "qdrant",
                "collection": self.collection,
                "vectors": ["text_dense(768d)", "image_dense(512d)", "lexical_sparse(idf)"],
                "quantization": "int8",
                "tenant_index": True,
            }
        except Exception as exc:
            return {"status": "error", "backend": "qdrant", "error": str(exc)}
