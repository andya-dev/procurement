from __future__ import annotations

import json
import httpx
import pytest

from app.config import Settings
from app.domain.models import SemanticVerdict
from app.infra.qdrant_cache import (
    DEFAULT_TENANT_ID,
    CloudQdrantL2Cache,
    build_collection_schema,
    build_lexical_sparse,
)


def _fnv1a_bucket(token: str) -> int:
    h = 2166136261
    for b in token.encode("utf-8"):
        h ^= b
        h = (h * 16777619) & 0xFFFFFFFF
    return h % 262_144


def test_collection_schema_has_named_multivectors_and_int8_quantization() -> None:
    schema = build_collection_schema()
    assert schema["vectors"]["text_dense"] == {"size": 768, "distance": "Cosine"}
    assert schema["vectors"]["image_dense"] == {
        "size": 512,
        "distance": "Cosine",
        "on_disk": True,
    }
    assert schema["sparse_vectors"]["lexical_sparse"] == {"modifier": "idf"}
    assert schema["hnsw_config"] == {"m": 16, "payload_m": 16}
    assert schema["quantization_config"]["scalar"] == {
        "type": "int8",
        "quantile": 0.99,
        "always_ram": True,
    }


def test_build_lexical_sparse_is_deterministic_and_sorted() -> None:
    sp = build_lexical_sparse("Greenfields UHT Milk 1L || greenfields fresh uht")
    assert sp["indices"] == sorted(sp["indices"])
    assert len(sp["indices"]) == len(sp["values"])
    # "greenfields" appears twice, "uht" appears twice, "milk" once, "1l" once, "fresh" once
    gf_bucket = _fnv1a_bucket("greenfields")
    uht_bucket = _fnv1a_bucket("uht")
    idx_map = dict(zip(sp["indices"], sp["values"]))
    assert idx_map[gf_bucket] == 2.0
    assert idx_map[uht_bucket] == 2.0
    # Single-char tokens are ignored
    assert build_lexical_sparse("a b c")["indices"] == []


@pytest.mark.asyncio
async def test_ensure_collection_upgrades_legacy_and_creates_tenant_indexes() -> None:
    recorded: list[tuple[str, str, dict | None]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode()) if request.content else None
        recorded.append((request.method, str(request.url), body))
        if request.method == "GET" and request.url.path.endswith("/collections/lfl_test"):
            # Legacy unnamed single-vector response
            return httpx.Response(
                200,
                json={
                    "result": {
                        "config": {
                            "params": {
                                "vectors": {"size": 768, "distance": "Cosine"}
                            }
                        }
                    }
                },
            )
        return httpx.Response(200, json={"result": True})

    settings = Settings(qdrant_url="http://qdrant.local:6333", qdrant_collection="lfl_test")
    cache = CloudQdrantL2Cache(settings)
    await cache.aclose()
    cache.client = httpx.AsyncClient(transport=httpx.MockTransport(handler))

    await cache.ensure_collection()
    await cache.aclose()

    methods_paths = [(m, u.split("qdrant.local:6333", 1)[1]) for m, u, _ in recorded]
    assert ("DELETE", "/collections/lfl_test") in methods_paths
    assert ("PUT", "/collections/lfl_test") in methods_paths

    index_calls = [body for m, u, body in recorded if m == "PUT" and "/index" in u]
    assert {
        "field_name": "tenant_id",
        "field_schema": {"type": "keyword", "is_tenant": True},
    } in index_calls
    assert {"field_name": "match", "field_schema": "keyword"} in index_calls


@pytest.mark.asyncio
async def test_lookup_and_store_enforce_tenant_filter_and_named_vectors() -> None:
    captured_search: dict = {}
    captured_upsert: dict = {}
    fake_vec = [0.01] * 768
    verdict = SemanticVerdict(
        match="yes",
        reason="Exact same dairy SKU",
        different_brand=False,
        different_size_spec=False,
        clarification_question=None,
        source="llm_live",
    )

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode()) if request.content else None
        if ":embedContent" in str(request.url):
            return httpx.Response(200, json={"embedding": {"values": fake_vec}})
        if request.url.path.endswith("/points/search"):
            captured_search.update(body or {})
            return httpx.Response(
                200,
                json={
                    "result": [
                        {
                            "score": 0.97,
                            "payload": {
                                "tenant_id": "COMP-BALI-HORIZON",
                                "match": "yes",
                                "verdict_json": verdict.model_dump_json(),
                            },
                        }
                    ]
                },
            )
        if "/points" in request.url.path and request.method == "PUT":
            captured_upsert.update(body or {})
            return httpx.Response(200, json={"result": {"status": "acknowledged"}})
        return httpx.Response(200, json={"result": True})

    settings = Settings(
        qdrant_url="http://qdrant.local:6333",
        qdrant_collection="lfl_test",
        gemini_api_key="test-key",
    )
    cache = CloudQdrantL2Cache(settings)
    await cache.aclose()
    cache.client = httpx.AsyncClient(transport=httpx.MockTransport(handler))

    hit, vec, cost = await cache.lookup(
        "client: greenfields uht || supplier: greenfields fresh uht",
        tenant_id="COMP-BALI-HORIZON",
    )
    assert hit is not None
    assert hit.source == "qdrant_l2_semantic_cache"
    assert hit.cache_hit is True
    assert vec is not None and len(vec) == 768
    assert cost > 0
    assert captured_search["vector"]["name"] == "text_dense"
    assert captured_search["filter"] == {
        "must": [{"key": "tenant_id", "match": {"value": "COMP-BALI-HORIZON"}}]
    }

    await cache.store(
        "hash123",
        "client: greenfields uht || supplier: greenfields fresh uht",
        fake_vec,
        verdict,
        tenant_id=None,
    )
    await cache.aclose()

    pt = captured_upsert["points"][0]
    assert "text_dense" in pt["vector"]
    assert "lexical_sparse" in pt["vector"]
    assert pt["payload"]["tenant_id"] == DEFAULT_TENANT_ID
    assert pt["payload"]["match"] == "yes"
