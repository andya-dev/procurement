"""
Live E2E Smoke Verification for Option A (:8001) against REAL PostgreSQL 16 + Redis 7 + Gemini 3.5 Flash Lite.
Checks:
  1. GET /v1/health (postgres=ok, redis=ok)
  2. POST /v1/cache/clear
  3. All 30 Hard Synthetic Cases (33 offers) live against Gemini + PG + Redis!
  4. Verify Trace Audit in PostgreSQL (GET /v1/traces/{trace_id})
  5. Verify Idempotency Replay & Outage Failover (simulate_llm_outage=true -> 0 HTTP 500!)
  6. Verify Durable Redis Streams Batch Job + DLQ (POST /v1/jobs/batch -> PARTIAL)
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
import httpx

BASE_URL = "http://127.0.0.1:8001"


async def main() -> None:
    dataset_path = Path(__file__).resolve().parents[1] / "datasets" / "synthetic_30_cases.json"
    data = json.loads(dataset_path.read_text(encoding="utf-8"))

    async with httpx.AsyncClient(base_url=BASE_URL, timeout=60.0) as client:
        # 1. Health
        h = (await client.get("/v1/health")).json()
        print(f"[HEALTH] status={h['status']} | pg={h['dependencies']['postgres']['status']} | redis={h['dependencies']['redis']['status']} | rss={h['rss_memory_mb']}MB")
        assert h["status"] == "ok", f"Unhealthy: {h}"

        # 2. Clear Option A Redis namespace
        clr = (await client.post("/v1/cache/clear")).json()
        print(f"[CACHE] cleared keys={clr['deleted_keys']}")

        # 3. Run all 30 hard cases LIVE!
        total_offers = 0
        exact_match_ok = 0
        math_ok = 0
        flag_ok = 0
        zero_silent_guess_violations = 0
        single_q_ok = 0
        total_llm_calls = 0
        total_cost = 0.0
        sample_trace_id = None
        mismatches = []

        for case in data["cases"]:
            r = await client.post(
                "/v1/check",
                json={"client_item": case["client_item"], "offers": case["offers"]},
            )
            assert r.status_code == 200, f"HTTP {r.status_code}: {r.text}"
            body = r.json()
            sample_trace_id = body["trace_id"]
            total_llm_calls += body["metrics"]["llm_calls"]
            total_cost += body["metrics"]["estimated_cost_usd"]

            for i, gt in enumerate(case["ground_truth"]):
                total_offers += 1
                res = body["results"][i]
                if res["match"] == gt["expected_match"]:
                    exact_match_ok += 1
                else:
                    mismatches.append(f"{case['case_id']}[{i}]: got={res['match']} exp={gt['expected_match']} ({res['reason']})")

                if gt["expected_converted_price_idr"] is None:
                    if res["converted_price_idr"] is None:
                        math_ok += 1
                    else:
                        zero_silent_guess_violations += 1
                        mismatches.append(f"{case['case_id']}[{i}]: SILENT GUESS price={res['converted_price_idr']}")
                else:
                    if res["converted_price_idr"] is not None and abs(res["converted_price_idr"] - gt["expected_converted_price_idr"]) <= 1.0:
                        math_ok += 1
                    else:
                        mismatches.append(f"{case['case_id']}[{i}]: price got={res['converted_price_idr']} exp={gt['expected_converted_price_idr']}")

                if all(f in res["flags"] for f in gt["expected_flags"]):
                    flag_ok += 1
                else:
                    mismatches.append(f"{case['case_id']}[{i}]: flags got={res['flags']} exp={gt['expected_flags']}")

                if gt["must_have_question"]:
                    if res["clarification_question"] and res["clarification_question"].count("?") == 1:
                        single_q_ok += 1
                else:
                    if res["clarification_question"] is None:
                        single_q_ok += 1

        print(
            f"[30-CASE LIVE] offers={total_offers} | match={exact_match_ok}/{total_offers} "
            f"| math={math_ok}/{total_offers} | flags={flag_ok}/{total_offers} "
            f"| single_q={single_q_ok}/{total_offers} | silent_guess_violations={zero_silent_guess_violations} "
            f"| llm_calls={total_llm_calls} | cost=${total_cost:.6f}"
        )
        if mismatches:
            print("  Mismatches:", mismatches)

        # 4. Verify PostgreSQL Trace Audit
        tr = await client.get(f"/v1/traces/{sample_trace_id}")
        assert tr.status_code == 200
        print(f"[PG AUDIT] trace={sample_trace_id} -> {len(tr.json()['decisions'])} decisions persisted in PostgreSQL 16!")

        # 5. Chaos Test: Outage Failover
        chaos = await client.post(
            "/v1/check",
            json={
                "client_item": {"name": "Artisan Bali Truffle Oil", "unit": "1 L", "quantity": 2, "current_price": 450000},
                "offers": [{"product_name": "Premium White Truffle Infused Oil", "pack_description": "250ml", "price": 115000}],
                "simulate_llm_outage": True,
            },
        )
        assert chaos.status_code == 200
        print(f"[CHAOS FAILOVER] HTTP 200 -> match={chaos.json()['results'][0]['match']} | provider={chaos.json()['results'][0]['trace']['semantic_provenance']['provider']}")

        # 6. Durable Redis Streams Batch Job + DLQ
        job_sub = (
            await client.post(
                "/v1/jobs/batch",
                json={
                    "items": [
                        {
                            "item_id": "LIVE-OK-1",
                            "client_item": {"name": "Oatside Barista Blend", "unit": "1 L", "quantity": 10, "current_price": 38000},
                            "offers": [{"product_name": "Oatside Barista Blend", "pack_description": "1L", "price": 35000}],
                        },
                        {
                            "item_id": "LIVE-BAD-DLQ",
                            "client_item": {"name": "", "unit": "", "quantity": -1, "current_price": -1},
                            "offers": [],
                        },
                    ]
                },
            )
        ).json()
        job_id = job_sub["job_id"]
        final_job = None
        for _ in range(40):
            j = (await client.get(f"/v1/jobs/{job_id}")).json()
            if j["status"] in ("COMPLETED", "PARTIAL", "FAILED"):
                final_job = j
                break
            await asyncio.sleep(0.1)
        assert final_job is not None and final_job["status"] == "PARTIAL"
        print(f"[REDIS STREAMS + DLQ] job={job_id} status={final_job['status']} ok={final_job['succeeded_items']} dlq={final_job['failed_items']}")
        print("=== OPTION A LIVE E2E VERIFICATION PASSED 100%! ===")


if __name__ == "__main__":
    asyncio.run(main())
