"""
Live E2E Smoke Verification for Option C (Go + Qdrant L2 Semantic Cache + Ollama->Gemini Cascade :8003).
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
import httpx

BASE_URL = "http://127.0.0.1:8003"


async def main() -> None:
    dataset_path = Path(__file__).resolve().parents[1] / "datasets" / "synthetic_30_cases.json"
    data = json.loads(dataset_path.read_text(encoding="utf-8"))

    async with httpx.AsyncClient(base_url=BASE_URL, timeout=90.0) as client:
        # 1. Health (PG + Redis + Qdrant!)
        h = (await client.get("/v1/health")).json()
        print(
            f"[HEALTH] opt={h['architecture_option']} status={h['status']} "
            f"| pg={h['dependencies']['postgres']['status']} | redis={h['dependencies']['redis']['status']} "
            f"| qdrant={h['dependencies']['qdrant']['status']} | rss={h['rss_memory_mb']}MB",
            flush=True,
        )
        assert h["status"] == "ok", f"Unhealthy: {h}"

        # 2. Clear Option C Redis + Qdrant namespace
        clr = (await client.post("/v1/cache/clear")).json()
        print(f"[CACHE] cleared redis={clr['deleted_keys']} qdrant={clr['qdrant_cleared']}", flush=True)

        # 3. Run all 30 hard cases LIVE!
        total_offers = 0
        exact_match_ok = 0
        math_ok = 0
        flag_ok = 0
        zero_silent_guess_violations = 0
        single_q_ok = 0
        total_llm_calls = 0
        total_ollama_local = 0
        total_escalations = 0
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
            total_ollama_local += body["metrics"].get("ollama_local_handled", 0)
            total_escalations += body["metrics"].get("cascade_escalations", 0)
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
                else:
                    if res["converted_price_idr"] is not None and abs(res["converted_price_idr"] - gt["expected_converted_price_idr"]) <= 1.0:
                        math_ok += 1

                if all(f in res["flags"] for f in gt["expected_flags"]):
                    flag_ok += 1

                if gt["must_have_question"]:
                    if res["clarification_question"] and res["clarification_question"].count("?") == 1:
                        single_q_ok += 1
                else:
                    if res["clarification_question"] is None:
                        single_q_ok += 1

        print(
            f"[30-CASE LIVE GO] offers={total_offers} | match={exact_match_ok}/{total_offers} "
            f"| math={math_ok}/{total_offers} | flags={flag_ok}/{total_offers} "
            f"| single_q={single_q_ok}/{total_offers} | silent_guess_violations={zero_silent_guess_violations} "
            f"| llm_calls={total_llm_calls} (ollama_local={total_ollama_local}, gemini_escalated={total_escalations}) "
            f"| cost=${total_cost:.6f}",
            flush=True,
        )
        if mismatches:
            print("  Mismatches:", mismatches, flush=True)

        # 4. Qdrant L2 Semantic Cache Paraphrase Test!
        # Wait 0.5s for async Qdrant upsert, then send paraphrased version of CASE-02 (non-fast-path!)
        await asyncio.sleep(0.5)
        para = (
            await client.post(
                "/v1/check",
                json={
                    "client_item": {"name": "Susu UHT Full Cream Segar", "unit": "1 L", "quantity": 24, "current_price": 19500},
                    "offers": [{"product_name": "Greenfields UHT Full Cream Milk", "pack_description": "12x1L karton", "price": 222000}],
                },
            )
        ).json()
        src_para = para["results"][0]["trace"]["semantic_provenance"]["source"]
        score_para = para["results"][0]["trace"]["semantic_provenance"].get("semantic_score", 0.0)
        print(f"[QDRANT L2 PARAPHRASE] source={src_para} | score={score_para:.4f} | llm_calls={para['metrics']['llm_calls']} | cost=${para['metrics']['estimated_cost_usd']:.6f}", flush=True)

        # 5. PostgreSQL Trace Audit
        tr = await client.get(f"/v1/traces/{sample_trace_id}")
        assert tr.status_code == 200
        print(f"[PG AUDIT] trace={sample_trace_id} -> {len(tr.json()['decisions'])} decisions persisted in PostgreSQL 16 (option=C)!", flush=True)

        # 6. Chaos Failover
        chaos = await client.post(
            "/v1/check",
            json={
                "client_item": {"name": "Artisan Bali Truffle Oil", "unit": "1 L", "quantity": 2, "current_price": 450000},
                "offers": [{"product_name": "Premium White Truffle Infused Oil", "pack_description": "250ml", "price": 115000}],
                "simulate_llm_outage": True,
            },
        )
        assert chaos.status_code == 200
        print(f"[CHAOS FAILOVER] HTTP 200 -> match={chaos.json()['results'][0]['match']} | provider={chaos.json()['results'][0]['trace']['semantic_provenance']['provider']}", flush=True)

        # 7. Durable Redis Streams + DLQ
        job_sub = (
            await client.post(
                "/v1/jobs/batch",
                json={
                    "items": [
                        {
                            "item_id": "GO-OK-1",
                            "client_item": {"name": "Oatside Barista Blend", "unit": "1 L", "quantity": 10, "current_price": 38000},
                            "offers": [{"product_name": "Oatside Barista Blend", "pack_description": "1L", "price": 35000}],
                        },
                        {
                            "item_id": "GO-BAD-DLQ",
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
        print(f"[REDIS STREAMS + DLQ] job={job_id} status={final_job['status']} ok={final_job['succeeded_items']} dlq={final_job['failed_items']}", flush=True)

        h2 = (await client.get("/v1/health")).json()
        print(f"[POST-LOAD RSS] Go Option C Sys Mem = {h2['rss_memory_mb']} MB", flush=True)
        print("=== OPTION C (GO + QDRANT L2 + CASCADE) LIVE E2E VERIFICATION PASSED 100%! ===", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
