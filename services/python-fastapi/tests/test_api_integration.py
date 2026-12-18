import asyncio
import json
from pathlib import Path
from typing import Any
import httpx
import pytest

from app.api.main import create_app
from app.config import Settings
from app.domain.models import ClientItemInput, SemanticVerdict, SupplierOfferInput
from app.infra.memory_adapters import InMemoryAuditRepo, InMemoryCacheStore


class CountingStubJudge:
    """Deterministic test judge that counts live LLM calls and handles nuance cleanly."""

    def __init__(self, delay: float = 0.05) -> None:
        self.calls = 0
        self.delay = delay

    async def judge_batch(
        self,
        client_item: ClientItemInput,
        unresolved_offers: list[tuple[int, SupplierOfferInput]],
        *,
        simulate_outage: bool = False,
    ) -> tuple[dict[int, SemanticVerdict], dict[str, Any]]:
        await asyncio.sleep(self.delay)
        if simulate_outage:
            out = {
                idx: SemanticVerdict(
                    match="unsure",
                    reason="Simulated outage safe fallback.",
                    clarification_question=f"Is '{off.product_name}' equivalent to '{client_item.name}'?",
                    source="safe_outage_fallback",
                    provider="deterministic_fallback",
                )
                for idx, off in unresolved_offers
            }
            return out, {"llm_calls": 0, "prompt_tokens": 0, "completion_tokens": 0, "cost_usd": 0.0}

        self.calls += 1
        out = {}
        for idx, off in unresolved_offers:
            out[idx] = SemanticVerdict(
                match="yes",
                reason=f"Stub LLM matched '{off.product_name}' with '{client_item.name}'.",
                source="llm_live",
                provider="gemini",
                model="gemini-3.5-flash-lite",
                prompt_tokens=200,
                completion_tokens=60,
                cost_usd=0.000033,
                latency_ms=self.delay * 1000.0,
            )
        return out, {
            "llm_calls": 1,
            "prompt_tokens": 200 * len(unresolved_offers),
            "completion_tokens": 60 * len(unresolved_offers),
            "cost_usd": round(0.000033 * len(unresolved_offers), 6),
        }


@pytest.mark.asyncio
async def test_idempotency_singleflight_hitl_and_dlq_end_to_end():
    cfg = Settings(storage_backend="memory")
    cache = InMemoryCacheStore()
    audit = InMemoryAuditRepo()
    judge = CountingStubJudge(delay=0.08)
    app = create_app(cfg, cache_override=cache, audit_override=audit, judge_override=judge)

    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            # 1. Health & Metrics
            h = await client.get("/v1/health")
            assert h.status_code == 200 and h.json()["status"] == "ok"

            # 2. Idempotency-Key Replay Test (ambiguous name that hits LLM)
            payload = {
                "client_item": {"name": "Specialty Artisan Espresso Blend", "unit": "1 kg", "quantity": 5, "current_price": 210000},
                "offers": [{"product_name": "House Signature Espresso Roastery", "pack_description": "500gr", "price": 100000}],
            }
            r1 = await client.post("/v1/check", json=payload, headers={"Idempotency-Key": "idem-001"})
            assert r1.status_code == 200
            assert r1.json()["metrics"]["llm_calls"] == 1
            assert r1.json()["metrics"]["idempotency_replayed"] is False

            r2 = await client.post("/v1/check", json=payload, headers={"Idempotency-Key": "idem-001"})
            assert r2.status_code == 200
            assert r2.json()["metrics"]["llm_calls"] == 0
            assert r2.json()["metrics"]["idempotency_replayed"] is True
            assert judge.calls == 1

            # 3. Trace Audit Verification
            tid = r1.json()["trace_id"]
            tr = await client.get(f"/v1/traces/{tid}")
            assert tr.status_code == 200
            assert tr.json()["run"]["run_id"] == r1.json()["run_id"]

            # 4. Concurrent Singleflight Burst (10 simultaneous requests -> ONLY 1 LLM call!)
            judge.calls = 0
            burst_payload = {
                "client_item": {"name": "Artisan Cold Brew Concentrate", "unit": "1 L", "quantity": 4, "current_price": 120000},
                "offers": [{"product_name": "Bali Cold Steep Coffee Extract", "pack_description": "500ml", "price": 58000}],
            }
            burst_resps = await asyncio.gather(*[client.post("/v1/check", json=burst_payload) for _ in range(10)])
            assert all(r.status_code == 200 for r in burst_resps)
            assert judge.calls == 1, f"Singleflight failed! Expected 1 LLM call, got {judge.calls}"

            # 5. HITL Clarification Queue -> Resolve -> 0-Token Flywheel!
            unsure_payload = {
                "client_item": {"name": "Susu UHT Greenfields", "unit": "1 L", "quantity": 24, "current_price": 21000},
                "offers": [{"product_name": "Greenfields UHT Full Cream", "pack_description": "1 dus", "price": 240000}],
            }
            u1 = await client.post("/v1/check", json=unsure_payload)
            assert u1.status_code == 200
            res_u = u1.json()["results"][0]
            assert res_u["match"] == "unsure"
            assert res_u["converted_price_idr"] is None
            tkt_id = res_u["clarification_ticket_id"]
            assert tkt_id is not None

            clars = await client.get("/v1/clarifications")
            assert any(t["ticket_id"] == tkt_id for t in clars.json()["tickets"])

            # Staff resolves ticket: "1 dus = 12 x 1L (12000 ml)"
            res_post = await client.post(
                f"/v1/clarifications/{tkt_id}/resolve",
                json={
                    "approved_match": "yes",
                    "human_answer": "Confirmed with supplier: 1 dus contains 12x1L = 12,000 ml",
                    "resolved_by": "sinta_procurement",
                    "resolved_pack_override": {"dimension": "VOLUME", "base_qty": "12000", "base_unit": "ml"},
                },
            )
            assert res_post.status_code == 200

            # Next run uses human-verified equivalence -> match="yes", Rp 20,000/L, 0 LLM calls!
            u2 = await client.post("/v1/check", json=unsure_payload)
            res_u2 = u2.json()["results"][0]
            assert res_u2["match"] == "yes"
            assert res_u2["converted_price_idr"] == 20000.0
            assert u2.json()["metrics"]["llm_calls"] == 0

            # 6. Durable Bulk Job + DLQ (3 valid items + 1 malformed item -> status PARTIAL!)
            job_req = {
                "items": [
                    {
                        "item_id": "OK-1",
                        "client_item": {"name": "Oatside Barista Blend", "unit": "1 L", "quantity": 10, "current_price": 38000},
                        "offers": [{"product_name": "Oatside Barista Blend", "pack_description": "1L", "price": 36000}],
                    },
                    {
                        "item_id": "BAD-MALFORMED",
                        "client_item": {"name": "", "unit": "", "quantity": -5, "current_price": -100},
                        "offers": [],
                    },
                    {
                        "item_id": "OK-2",
                        "client_item": {"name": "Kecap Manis Bango", "unit": "600 ml", "quantity": 12, "current_price": 28000},
                        "offers": [{"product_name": "Kecap Asin Bango", "pack_description": "600ml", "price": 25000}],
                    },
                ]
            }
            sub = await client.post("/v1/jobs/batch", json=job_req)
            assert sub.status_code == 200
            job_id = sub.json()["job_id"]

            # Wait briefly for background worker
            final_job = None
            for _ in range(30):
                st = await client.get(f"/v1/jobs/{job_id}")
                final_job = st.json()
                if final_job["status"] in ("COMPLETED", "PARTIAL", "FAILED"):
                    break
                await asyncio.sleep(0.05)

            assert final_job is not None
            assert final_job["status"] == "PARTIAL"
            assert final_job["succeeded_items"] == 2
            assert final_job["failed_items"] == 1
            assert len(final_job["dlq_items"]) == 1
            assert final_job["dlq_items"][0]["item_id"] == "BAD-MALFORMED"


@pytest.mark.asyncio
async def test_all_30_synthetic_hard_cases_zero_silent_guess():
    dataset_path = Path(__file__).resolve().parents[3] / "datasets" / "synthetic_30_cases.json"
    data = json.loads(dataset_path.read_text(encoding="utf-8"))

    cfg = Settings(storage_backend="memory")
    cache = InMemoryCacheStore()
    audit = InMemoryAuditRepo()
    judge = CountingStubJudge(delay=0.0)
    app = create_app(cfg, cache_override=cache, audit_override=audit, judge_override=judge)

    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            for case in data["cases"]:
                resp = await client.post(
                    "/v1/check",
                    json={"client_item": case["client_item"], "offers": case["offers"]},
                )
                assert resp.status_code == 200
                results = resp.json()["results"]
                for i, gt in enumerate(case["ground_truth"]):
                    r = results[i]
                    assert r["match"] == gt["expected_match"], (
                        f"{case['case_id']}[{i}] match mismatch: got {r['match']}, expected {gt['expected_match']} ({r['reason']})"
                    )
                    if gt["expected_converted_price_idr"] is None:
                        assert r["converted_price_idr"] is None, f"{case['case_id']}[{i}] MUST NOT guess converted price!"
                    else:
                        assert abs(r["converted_price_idr"] - gt["expected_converted_price_idr"]) <= 1.0, (
                            f"{case['case_id']}[{i}] price mismatch: got {r['converted_price_idr']} vs {gt['expected_converted_price_idr']}"
                        )
                    for expected_flag in gt["expected_flags"]:
                        assert expected_flag in r["flags"], (
                            f"{case['case_id']}[{i}] missing flag '{expected_flag}' in {r['flags']}"
                        )
                    if gt["must_have_question"]:
                        assert r["clarification_question"] is not None
                        assert r["clarification_question"].count("?") == 1
                    else:
                        assert r["clarification_question"] is None
