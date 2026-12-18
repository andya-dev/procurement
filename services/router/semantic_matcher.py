"""
Write-Time Dual-Index Qdrant HNSW Semantic Catalog Matcher for BUYAMIA Router.

Architecture (Zero `category == category` dependence · O(log N) write · O(1) read):
  - Two Qdrant HNSW collections using Named Multi-Vectors (1024d Cosine):
      1. `buyamia_supplier_catalog_v1`: Supplier SKUs indexed once when published.
      2. `buyamia_open_rfqs_v1`:        Open Buyer RFQs indexed once when published.
  - Each point stores TWO named vectors computed locally at Rp 0:
      - `bge_dense`:   1024d Ollama `bge-m3` multilingual vector (ID <-> EN cross-lingual recall).
      - `tuned_dense`: 1024d RTX-trained 4 MB ResidualContrastiveAdapter vector (hard-negative trap veto).
  - Write-Time Matching:
      - Buyer creates RFQ -> embed 1 text (~40ms) -> upsert to `open_rfqs` -> Qdrant HNSW search
        against `supplier_catalog` (filter: supplier_company_id != buyer_company_id, score >= 0.64)
        -> Stage-2 Adapter Veto (reject lexical traps where tuned_cos < 0.32)
        -> materialize matches into `rfq_to_catalogs` map.
      - Seller adds SKU -> embed 1 text (~40ms) -> upsert to `supplier_catalog` -> reverse HNSW search
        against `open_rfqs` (filter: buyer_company_id != supplier_company_id) -> materialize matches.
  - Read-Time (`GET /api/marketplace/state`):
      - Pure O(1) dictionary lookup from `rfq_to_catalogs` (0 embeddings, 0 Qdrant calls, <1 ms).
  - Graceful Fallback:
      - When Ollama/Qdrant is unavailable (or `BUYAMIA_DISABLE_SEMANTIC_MATCHER=1` in unit tests),
        falls back cleanly to pure meaningful-token matching (NEVER blind `category == category`).
"""

from __future__ import annotations

import logging
import math
import os
import re
import uuid
from pathlib import Path
from typing import Any

import httpx

logger = logging.getLogger("buyamia.semantic_matcher")

OLLAMA_URL = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/")
QDRANT_URL = os.getenv("QDRANT_URL", "http://127.0.0.1:6333").rstrip("/")
EMBED_MODEL = os.getenv("BUYAMIA_EMBED_MODEL", "bge-m3")

CATALOG_COLLECTION = "buyamia_supplier_catalog_v1"
RFQ_COLLECTION = "buyamia_open_rfqs_v1"
VECTOR_DIM = 1024

# Empirically calibrated on real Buyamia ID <-> EN pairs vs. hard-negative traps
RETRIEVAL_THRESHOLD = float(os.getenv("BUYAMIA_CATALOG_RETRIEVAL_THRESHOLD", "0.62"))
ADAPTER_VETO_THRESHOLD = float(os.getenv("BUYAMIA_ADAPTER_VETO_THRESHOLD", "0.32"))
TOP_K = 25

_SM_HERE = Path(__file__).resolve()
_ADAPTER_CANDIDATES = [
    _SM_HERE.parent / "final-arch" / "models" / "bge_m3_contrastive_adapter_rtx4050.pt",
    Path("/app/final-arch/models/bge_m3_contrastive_adapter_rtx4050.pt"),
]
if len(_SM_HERE.parents) > 2:
    _ADAPTER_CANDIDATES.insert(0, _SM_HERE.parents[2] / "final-arch" / "models" / "bge_m3_contrastive_adapter_rtx4050.pt")
ADAPTER_PATH = next((p for p in _ADAPTER_CANDIDATES if p.exists()), _ADAPTER_CANDIDATES[0])

_STOPWORDS = {
    "dan", "yang", "untuk", "per", "isi", "pcs", "pack", "botol", "karton", "dus",
    "box", "bag", "kaleng", "pouch", "jerigen", "fresh", "blend", "original", "pure",
    "putih", "asli", "the", "and", "with", "for", "ml", "kg", "gr", "ltr", "liter",
    "bottle", "can", "gallon", "galon", "sack", "karung", "roll", "tray", "dozen",
    "lusin", "rim", "pak", "murni", "refill", "premium", "eco", "hotel", "commercial",
    "kitchen", "catering", "house", "whole", "extra", "block", "fillet", "skin",
    "white", "black", "red", "green", "new", "nov", "order", "restock",
}


_OFFLINE_BILINGUAL_CANON = {
    "madu": "honey",
    "gula": "sugar",
    "gulaku": "sugar",
    "minyak": "oil",
    "goreng": "oil",
    "aqua": "water",
    "air": "water",
    "mineral": "water",
    "beras": "rice",
    "telur": "eggs",
    "cabai": "chilli",
    "cabe": "chilli",
    "sabun": "soap",
    "cuci": "dish",
    "tisu": "tissue",
    "kopi": "coffee",
    "susu": "milk",
    "mentega": "butter",
    "keju": "cheese",
    "handuk": "towel",
    "sampo": "shampoo",
}


def meaningful_tokens(text: str) -> set[str]:
    raw = re.findall(r"[a-z0-9]+", (text or "").lower())
    out: set[str] = set()
    for t in raw:
        if len(t) < 3 or t in _STOPWORDS or t.isdigit():
            continue
        out.add(_OFFLINE_BILINGUAL_CANON.get(t, t))
    return out


def token_fallback_match(item: dict[str, Any], rfq: dict[str, Any]) -> bool:
    """Pure token-overlap fallback when Ollama/Qdrant is offline (NEVER matches on category!)."""
    rfq_tokens = meaningful_tokens((rfq.get("client_item") or {}).get("name", ""))
    item_tokens = meaningful_tokens(item.get("product_name", ""))
    return bool(rfq_tokens & item_tokens)


_EMBED_NOISE_RE = re.compile(
    r"\b(organic|pure|eco|commercial|heavy[- ]duty|fresh|premium|luxury|plush|botanical|catering|house|wild|raw)\b",
    re.IGNORECASE,
)


def _clean_for_embed(text: str) -> str:
    cleaned = _EMBED_NOISE_RE.sub(" ", str(text or ""))
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned or str(text or "").strip()


def _point_uuid(kind: str, raw_id: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"buyamia:{kind}:{raw_id.strip().upper()}"))


def _l2_normalize(vec: list[float]) -> list[float]:
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


def _dot(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b))


class _ContrastiveAdapterWrapper:
    """Optional 4 MB PyTorch ResidualContrastiveAdapter running on CPU (<1 ms/vector)."""

    def __init__(self, path: Path) -> None:
        self._model = None
        self._torch = None
        if not path.exists():
            return
        try:
            import torch
            import torch.nn as nn
            import torch.nn.functional as F

            class ResidualContrastiveAdapter(nn.Module):
                def __init__(self, dim: int = 1024, hidden: int = 512) -> None:
                    super().__init__()
                    self.net = nn.Sequential(
                        nn.Linear(dim, hidden),
                        nn.LayerNorm(hidden),
                        nn.GELU(),
                        nn.Dropout(0.15),
                        nn.Linear(hidden, dim),
                    )
                    self.alpha = nn.Parameter(torch.tensor(0.35))

                def forward(self, x: torch.Tensor) -> torch.Tensor:
                    return F.normalize(x + self.alpha * self.net(x), p=2, dim=-1)

            model = ResidualContrastiveAdapter(dim=VECTOR_DIM, hidden=512)
            ckpt = torch.load(path, map_location="cpu", weights_only=False)
            state_dict = ckpt["state_dict"] if isinstance(ckpt, dict) and "state_dict" in ckpt else ckpt
            model.load_state_dict(state_dict)
            model.eval()
            self._model = model
            self._torch = torch
        except Exception as exc:
            logger.warning("Could not load 4 MB contrastive adapter (%s); using raw bge-m3", exc)
            self._model = None

    @property
    def loaded(self) -> bool:
        return self._model is not None

    def project(self, raw_vecs: list[list[float]]) -> list[list[float]]:
        if not self._model or not self._torch or not raw_vecs:
            return raw_vecs
        torch = self._torch
        with torch.no_grad():
            t = torch.tensor(raw_vecs, dtype=torch.float32)
            t = torch.nn.functional.normalize(t, p=2, dim=-1)
            out = self._model(t)
            return out.tolist()


class SemanticCatalogMatcher:
    """
    Event-driven Dual Qdrant HNSW semantic matcher with O(1) materialized read lookups.
    """

    def __init__(self) -> None:
        self.disabled = os.getenv("BUYAMIA_DISABLE_SEMANTIC_MATCHER", "0").strip() in ("1", "true", "yes")
        self.active = False
        self.mode = "token_fallback"
        self.adapter = _ContrastiveAdapterWrapper(ADAPTER_PATH) if not self.disabled else None
        # Materialized O(1) read index: rfq_id (upper) -> {catalog_id: score}
        self.rfq_to_catalogs: dict[str, dict[str, float]] = {}
        # Local vector cache for fast Stage-2 adapter veto without extra Qdrant round-trips
        self._catalog_tuned_vecs: dict[str, list[float]] = {}
        self._rfq_tuned_vecs: dict[str, list[float]] = {}
        self._catalog_count = 0
        self._rfq_count = 0

    def status_dict(self) -> dict[str, Any]:
        return {
            "active": self.active,
            "mode": self.mode,
            "adapter_loaded": bool(self.adapter and self.adapter.loaded),
            "retrieval_threshold": RETRIEVAL_THRESHOLD,
            "adapter_veto_threshold": ADAPTER_VETO_THRESHOLD,
            "catalog_vectors": self._catalog_count,
            "open_rfq_vectors": self._rfq_count,
            "materialized_rfq_matches": sum(len(v) for v in self.rfq_to_catalogs.values()),
            "collections": [CATALOG_COLLECTION, RFQ_COLLECTION],
        }

    def _check_dependencies(self) -> bool:
        if self.disabled:
            return False
        try:
            with httpx.Client(timeout=2.5) as client:
                qr = client.get(f"{QDRANT_URL}/collections")
                if qr.status_code != 200:
                    return False
                or_ = client.get(f"{OLLAMA_URL}/api/tags")
                if or_.status_code != 200:
                    return False
                models = [m.get("name", "") for m in or_.json().get("models", [])]
                return any(EMBED_MODEL in m for m in models)
        except Exception:
            return False

    def _ensure_collection(self, client: httpx.Client, name: str) -> None:
        r = client.get(f"{QDRANT_URL}/collections/{name}")
        if r.status_code == 200:
            return
        body = {
            "vectors": {
                "bge_dense": {"size": VECTOR_DIM, "distance": "Cosine"},
                "tuned_dense": {"size": VECTOR_DIM, "distance": "Cosine"},
            },
            "hnsw_config": {"m": 16, "ef_construct": 100},
        }
        cr = client.put(f"{QDRANT_URL}/collections/{name}", json=body)
        cr.raise_for_status()

    def _embed_batch(self, client: httpx.Client, texts: list[str]) -> tuple[list[list[float]], list[list[float]]]:
        if not texts:
            return [], []
        clean_texts = [_clean_for_embed(t) for t in texts]
        resp = client.post(
            f"{OLLAMA_URL}/api/embed",
            json={"model": EMBED_MODEL, "input": clean_texts},
            timeout=60.0,
        )
        resp.raise_for_status()
        raw_vecs = [_l2_normalize(v) for v in resp.json()["embeddings"]]
        tuned_vecs = self.adapter.project(raw_vecs) if (self.adapter and self.adapter.loaded) else raw_vecs
        return raw_vecs, tuned_vecs

    def _passes_stage2_veto(self, rfq_tuned: list[float], cat_tuned: list[float]) -> bool:
        if not self.adapter or not self.adapter.loaded:
            return True
        return _dot(rfq_tuned, cat_tuned) >= ADAPTER_VETO_THRESHOLD

    def sync_all(self, rfqs: list[dict[str, Any]], catalog_items: list[dict[str, Any]]) -> bool:
        """
        Startup bootstrap: batch-embed all catalog SKUs + open RFQs once, upsert into Dual Qdrant HNSW
        collections, and materialize the O(1) `rfq_to_catalogs` index.
        """
        if not self._check_dependencies():
            self.active = False
            self.mode = "token_fallback"
            return False

        try:
            with httpx.Client(timeout=60.0) as client:
                self._ensure_collection(client, CATALOG_COLLECTION)
                self._ensure_collection(client, RFQ_COLLECTION)

                open_rfqs = [r for r in rfqs if r.get("status", "OPEN") == "OPEN"]
                cat_texts = [str(c.get("product_name") or "").strip() for c in catalog_items]
                rfq_texts = [str((r.get("client_item") or {}).get("name") or "").strip() for r in open_rfqs]

                cat_raw, cat_tuned = self._embed_batch(client, cat_texts)
                rfq_raw, rfq_tuned = self._embed_batch(client, rfq_texts)

                # Upsert Supplier Catalog Points
                if catalog_items:
                    cat_points = []
                    for c, rv, tv in zip(catalog_items, cat_raw, cat_tuned):
                        cid = c["catalog_id"]
                        self._catalog_tuned_vecs[cid] = tv
                        cat_points.append(
                            {
                                "id": _point_uuid("catalog", cid),
                                "vector": {"bge_dense": rv, "tuned_dense": tv},
                                "payload": {
                                    "catalog_id": cid,
                                    "supplier_company_id": str(c.get("supplier_company_id") or "").upper(),
                                    "product_name": c.get("product_name", ""),
                                    "stock_status": c.get("stock_status", "IN_STOCK"),
                                },
                            }
                        )
                    client.put(
                        f"{QDRANT_URL}/collections/{CATALOG_COLLECTION}/points?wait=true",
                        json={"points": cat_points},
                    ).raise_for_status()

                # Upsert Open RFQ Points
                if open_rfqs:
                    rfq_points = []
                    for r, rv, tv in zip(open_rfqs, rfq_raw, rfq_tuned):
                        rid = r["rfq_id"].upper()
                        self._rfq_tuned_vecs[rid] = tv
                        rfq_points.append(
                            {
                                "id": _point_uuid("rfq", rid),
                                "vector": {"bge_dense": rv, "tuned_dense": tv},
                                "payload": {
                                    "rfq_id": r["rfq_id"],
                                    "buyer_company_id": str(r.get("buyer_company_id") or "").upper(),
                                    "item_name": (r.get("client_item") or {}).get("name", ""),
                                    "status": "OPEN",
                                },
                            }
                        )
                    client.put(
                        f"{QDRANT_URL}/collections/{RFQ_COLLECTION}/points?wait=true",
                        json={"points": rfq_points},
                    ).raise_for_status()

                # Materialize O(1) matches via Qdrant HNSW search for each Open RFQ
                self.rfq_to_catalogs.clear()
                for r, rv, tv in zip(open_rfqs, rfq_raw, rfq_tuned):
                    rid = r["rfq_id"].upper()
                    buyer_cid = str(r.get("buyer_company_id") or "").upper()
                    self.rfq_to_catalogs[rid] = self._query_catalog_for_rfq(client, rv, tv, buyer_cid)

                self._catalog_count = len(catalog_items)
                self._rfq_count = len(open_rfqs)
                self.active = True
                self.mode = "qdrant_bge_m3_adapter" if (self.adapter and self.adapter.loaded) else "qdrant_bge_m3"
                logger.info(
                    "Dual Qdrant Semantic Matcher ready (%s): %d catalog SKUs, %d open RFQs, %d materialized matches",
                    self.mode,
                    self._catalog_count,
                    self._rfq_count,
                    sum(len(v) for v in self.rfq_to_catalogs.values()),
                )
                return True
        except Exception as exc:
            logger.warning("Semantic matcher bootstrap failed (%s); using token fallback", exc)
            self.active = False
            self.mode = "token_fallback"
            return False

    def _query_catalog_for_rfq(
        self,
        client: httpx.Client,
        rfq_raw: list[float],
        rfq_tuned: list[float],
        buyer_company_id: str,
    ) -> dict[str, float]:
        body = {
            "vector": {"name": "bge_dense", "vector": rfq_raw},
            "limit": TOP_K,
            "score_threshold": RETRIEVAL_THRESHOLD,
            "with_payload": True,
            "filter": {
                "must_not": [
                    {"key": "supplier_company_id", "match": {"value": buyer_company_id.upper()}}
                ]
            },
        }
        r = client.post(f"{QDRANT_URL}/collections/{CATALOG_COLLECTION}/points/search", json=body)
        if r.status_code != 200:
            return {}
        matched: dict[str, float] = {}
        for hit in r.json().get("result", []):
            payload = hit.get("payload") or {}
            cid = payload.get("catalog_id")
            if not cid:
                continue
            cat_tuned = self._catalog_tuned_vecs.get(cid)
            if cat_tuned is not None and not self._passes_stage2_veto(rfq_tuned, cat_tuned):
                continue
            matched[cid] = round(float(hit.get("score", 0.0)), 4)
        return matched

    def index_new_rfq(self, rfq: dict[str, Any]) -> dict[str, float]:
        """Write-time O(log N): embed 1 new RFQ, upsert into Qdrant, query matching catalog SKUs."""
        if not self.active:
            return {}
        rid = rfq["rfq_id"].upper()
        buyer_cid = str(rfq.get("buyer_company_id") or "").upper()
        text = str((rfq.get("client_item") or {}).get("name") or "").strip()
        if not text:
            return {}
        try:
            with httpx.Client(timeout=15.0) as client:
                raw_vecs, tuned_vecs = self._embed_batch(client, [text])
                rv, tv = raw_vecs[0], tuned_vecs[0]
                self._rfq_tuned_vecs[rid] = tv
                client.put(
                    f"{QDRANT_URL}/collections/{RFQ_COLLECTION}/points?wait=true",
                    json={
                        "points": [
                            {
                                "id": _point_uuid("rfq", rid),
                                "vector": {"bge_dense": rv, "tuned_dense": tv},
                                "payload": {
                                    "rfq_id": rfq["rfq_id"],
                                    "buyer_company_id": buyer_cid,
                                    "item_name": text,
                                    "status": "OPEN",
                                },
                            }
                        ]
                    },
                ).raise_for_status()
                matches = self._query_catalog_for_rfq(client, rv, tv, buyer_cid)
                self.rfq_to_catalogs[rid] = matches
                self._rfq_count = len(self._rfq_tuned_vecs)
                return matches
        except Exception as exc:
            logger.warning("index_new_rfq failed for %s: %s", rid, exc)
            return {}

    def index_new_catalog_item(self, item: dict[str, Any]) -> list[str]:
        """Write-time O(log N) reverse search: embed 1 new SKU, upsert, match against open RFQs."""
        if not self.active:
            return []
        cid = item["catalog_id"]
        sup_cid = str(item.get("supplier_company_id") or "").upper()
        text = str(item.get("product_name") or "").strip()
        if not text:
            return []
        try:
            with httpx.Client(timeout=15.0) as client:
                raw_vecs, tuned_vecs = self._embed_batch(client, [text])
                rv, tv = raw_vecs[0], tuned_vecs[0]
                self._catalog_tuned_vecs[cid] = tv
                client.put(
                    f"{QDRANT_URL}/collections/{CATALOG_COLLECTION}/points?wait=true",
                    json={
                        "points": [
                            {
                                "id": _point_uuid("catalog", cid),
                                "vector": {"bge_dense": rv, "tuned_dense": tv},
                                "payload": {
                                    "catalog_id": cid,
                                    "supplier_company_id": sup_cid,
                                    "product_name": text,
                                    "stock_status": item.get("stock_status", "IN_STOCK"),
                                },
                            }
                        ]
                    },
                ).raise_for_status()

                # Reverse HNSW query against open buyer RFQs
                body = {
                    "vector": {"name": "bge_dense", "vector": rv},
                    "limit": TOP_K,
                    "score_threshold": RETRIEVAL_THRESHOLD,
                    "with_payload": True,
                    "filter": {
                        "must": [{"key": "status", "match": {"value": "OPEN"}}],
                        "must_not": [{"key": "buyer_company_id", "match": {"value": sup_cid}}],
                    },
                }
                sr = client.post(f"{QDRANT_URL}/collections/{RFQ_COLLECTION}/points/search", json=body)
                matched_rfqs: list[str] = []
                if sr.status_code == 200:
                    for hit in sr.json().get("result", []):
                        rid = str((hit.get("payload") or {}).get("rfq_id") or "").upper()
                        if not rid:
                            continue
                        rfq_tv = self._rfq_tuned_vecs.get(rid)
                        if rfq_tv is not None and not self._passes_stage2_veto(rfq_tv, tv):
                            continue
                        self.rfq_to_catalogs.setdefault(rid, {})[cid] = round(float(hit.get("score", 0.0)), 4)
                        matched_rfqs.append(rid)
                self._catalog_count = len(self._catalog_tuned_vecs)
                return matched_rfqs
        except Exception as exc:
            logger.warning("index_new_catalog_item failed for %s: %s", cid, exc)
            return []

    def remove_rfq(self, rfq_id: str) -> None:
        rid = rfq_id.upper()
        self.rfq_to_catalogs.pop(rid, None)
        self._rfq_tuned_vecs.pop(rid, None)
        if not self.active:
            return
        try:
            with httpx.Client(timeout=5.0) as client:
                client.post(
                    f"{QDRANT_URL}/collections/{RFQ_COLLECTION}/points/delete?wait=true",
                    json={"points": [_point_uuid("rfq", rid)]},
                )
            self._rfq_count = len(self._rfq_tuned_vecs)
        except Exception:
            pass

    def remove_catalog_item(self, catalog_id: str) -> None:
        self._catalog_tuned_vecs.pop(catalog_id, None)
        for m in self.rfq_to_catalogs.values():
            m.pop(catalog_id, None)
        if not self.active:
            return
        try:
            with httpx.Client(timeout=5.0) as client:
                client.post(
                    f"{QDRANT_URL}/collections/{CATALOG_COLLECTION}/points/delete?wait=true",
                    json={"points": [_point_uuid("catalog", catalog_id)]},
                )
            self._catalog_count = len(self._catalog_tuned_vecs)
        except Exception:
            pass

    def is_match(self, item: dict[str, Any], rfq: dict[str, Any]) -> bool:
        """
        O(1) Read-Time check:
          - If Dual Qdrant Semantic Matcher is active -> pure O(1) lookup in materialized map.
          - Otherwise -> clean token-overlap fallback (ZERO category matching!).
        """
        if self.active:
            rid = str(rfq.get("rfq_id") or "").upper()
            cid = str(item.get("catalog_id") or "")
            return cid in self.rfq_to_catalogs.get(rid, {})
        return token_fallback_match(item, rfq)
