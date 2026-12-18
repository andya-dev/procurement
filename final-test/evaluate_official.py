"""
BUYAMIA Official 30-Case Final Test Evaluator
=============================================
Runs the 30 official Buyamia Bali hospitality purchasing cases through any engine
(A=Python FastAPI :8001, B=Rust Actix-web 4 :8002, C=Go Fiber v3 :8003) via Router :8010
or directly, grades the 15 odd-numbered cases against the official answer key, and
exports full 30-case results (JSON + CSV + Markdown) with exact cost & timing.
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import json
import statistics
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

DIR = Path(__file__).resolve().parent
CASES_CSV = DIR / "buyamia_official_30_cases.csv"
KEY_CSV = DIR / "buyamia_official_answer_key_15.csv"


def load_cases() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with CASES_CSV.open("r", encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            raw_price = (r.get("client_price_per_unit_idr") or "").strip()
            rows.append(
                {
                    "case_id": int(r["case_id"]),
                    "client_item": r["client_item"].strip(),
                    "client_unit": r["client_unit"].strip(),
                    "client_price": float(raw_price) if raw_price else None,
                    "supplier_product": r["supplier_product"].strip(),
                    "supplier_pack": r["supplier_pack"].strip(),
                    "supplier_price": float(r["supplier_price_idr"].strip()),
                }
            )
    return rows


def load_answer_key() -> dict[int, dict[str, Any]]:
    key: dict[int, dict[str, Any]] = {}
    with KEY_CSV.open("r", encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            raw_cp = (r.get("converted_price_idr") or "").strip()
            key[int(r["case_id"])] = {
                "same_product": r["same_product"].strip().lower(),
                "converted_price_idr": int(round(float(raw_cp))) if raw_cp else None,
                "flags": (r.get("flags") or "").strip(),
                "question_for_a_person": (r.get("question_for_a_person") or "").strip(),
            }
    return key


async def run_eval(
    base_url: str,
    engine: str,
    profile: str,
    clear_cache: bool,
    pace_s: float,
    tag: str,
) -> dict[str, Any]:
    cases = load_cases()
    ans_key = load_answer_key()

    prefix = f"/route/{engine}" if engine in ("a", "b", "c") else ""
    results: list[dict[str, Any]] = []
    latencies: list[float] = []
    total_llm_calls = 0
    total_prompt_tokens = 0
    total_completion_tokens = 0
    total_cost_usd = 0.0
    total_cache_hits = 0
    total_qdrant_l2 = 0
    total_fallbacks = 0

    async with httpx.AsyncClient(base_url=base_url, timeout=60.0) as client:
        if clear_cache:
            try:
                await client.post(f"{prefix}/v1/cache/clear")
            except Exception:
                pass

        t_wall_start = time.perf_counter()
        for row in cases:
            payload: dict[str, Any] = {
                "client_item": {
                    "name": row["client_item"],
                    "unit": row["client_unit"],
                    "quantity": 1,
                    "current_price": row["client_price"],
                },
                "offers": [
                    {
                        "product_name": row["supplier_product"],
                        "pack_description": row["supplier_pack"],
                        "price": row["supplier_price"],
                    }
                ],
                "arch_profile": profile,
            }

            t0 = time.perf_counter()
            r = await client.post(
                f"{prefix}/v1/check",
                json=payload,
                headers={"X-Arch-Profile": profile},
            )
            dt_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            latencies.append(dt_ms)

            if r.status_code != 200:
                results.append(
                    {
                        "case_id": row["case_id"],
                        "http_error": r.status_code,
                        "detail": r.text[:300],
                    }
                )
                continue

            body = r.json()
            res = body["results"][0]
            m = body["metrics"]
            src = res.get("trace", {}).get("semantic_provenance", {}).get("source", "")
            if src == "safe_outage_fallback":
                total_fallbacks += 1

            llm_c = int(m.get("llm_calls", 0))
            cost_val = float(m.get("estimated_cost_usd", m.get("cost_usd", 0.0)))
            total_llm_calls += llm_c
            total_prompt_tokens += int(m.get("prompt_tokens", 0))
            total_completion_tokens += int(m.get("completion_tokens", 0))
            total_cost_usd += cost_val
            total_cache_hits += int(m.get("cache_hits", 0))
            total_qdrant_l2 += int(m.get("qdrant_l2_hits", 0))

            cp_raw = res.get("converted_price_idr")
            cp_rounded = int(round(float(cp_raw))) if cp_raw is not None else None

            item_out: dict[str, Any] = {
                "case_id": row["case_id"],
                "client_item": row["client_item"],
                "client_unit": row["client_unit"],
                "client_price_idr": row["client_price"],
                "supplier_product": row["supplier_product"],
                "supplier_pack": row["supplier_pack"],
                "supplier_price_idr": row["supplier_price"],
                "same_product": res.get("match"),
                "reason": res.get("reason"),
                "converted_price_idr": cp_rounded,
                "price_diff_idr": res.get("diff_idr"),
                "price_diff_pct": res.get("diff_pct"),
                "flags": res.get("flags", []),
                "question_for_a_person": res.get("clarification_question") or "",
                "source": src,
                "latency_ms": dt_ms,
                "llm_calls": llm_c,
                "cost_usd": cost_val,
            }

            # Grade against odd-numbered official answer key
            if row["case_id"] in ans_key:
                exp = ans_key[row["case_id"]]
                match_ok = item_out["same_product"] == exp["same_product"]
                if exp["converted_price_idr"] is None:
                    price_ok = item_out["converted_price_idr"] is None
                else:
                    price_ok = (
                        item_out["converted_price_idr"] is not None
                        and abs(item_out["converted_price_idr"] - exp["converted_price_idr"]) <= 2
                    )
                item_out["expected"] = exp
                item_out["match_ok"] = match_ok
                item_out["price_ok"] = price_ok

            results.append(item_out)
            if llm_c > 0 and pace_s > 0:
                await asyncio.sleep(pace_s)

        wall_s = round(time.perf_counter() - t_wall_start, 2)

    graded = [r for r in results if "expected" in r]
    match_pass = sum(1 for r in graded if r.get("match_ok"))
    price_pass = sum(1 for r in graded if r.get("price_ok"))
    both_pass = sum(1 for r in graded if r.get("match_ok") and r.get("price_ok"))

    # Check single-question discipline
    q_violations = 0
    for r in results:
        q = (r.get("question_for_a_person") or "").strip()
        if q.count("?") > 1:
            q_violations += 1
        if r.get("same_product") == "unsure" and not q:
            q_violations += 1

    # Extrapolated 100-item cost & time (linear scaling from 30 real items)
    cost_100_usd = round(total_cost_usd * (100.0 / 30.0), 6)
    luna_chat_usd = (total_prompt_tokens / 1e6) * 0.10 + (total_completion_tokens / 1e6) * 0.50
    luna_100_usd = round(luna_chat_usd * (100.0 / 30.0), 6)

    summary = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "tag": tag,
        "engine": engine,
        "profile": profile,
        "total_cases": len(cases),
        "graded_odd_cases": len(graded),
        "odd_match_pass": match_pass,
        "odd_price_pass": price_pass,
        "odd_both_pass": both_pass,
        "question_discipline_violations": q_violations,
        "llm_calls": total_llm_calls,
        "bypass_pct": round((1 - total_llm_calls / len(cases)) * 100.0, 1),
        "cache_hits": total_cache_hits,
        "qdrant_l2_hits": total_qdrant_l2,
        "fallbacks": total_fallbacks,
        "prompt_tokens": total_prompt_tokens,
        "completion_tokens": total_completion_tokens,
        "total_cost_usd": round(total_cost_usd, 6),
        "total_cost_idr": round(total_cost_usd * 16000.0, 2),
        "extrapolated_100_items_gemini_usd": cost_100_usd,
        "extrapolated_100_items_gemini_idr": round(cost_100_usd * 16000.0, 2),
        "extrapolated_100_items_luna_usd": luna_100_usd,
        "extrapolated_100_items_luna_idr": round(luna_100_usd * 16000.0, 2),
        "wall_clock_s": wall_s,
        "p50_ms": round(statistics.median(latencies), 2) if latencies else 0.0,
        "results": results,
    }

    out_json = DIR / f"official_30_results_{tag}.json"
    out_json.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")

    # Export clean submission CSV
    out_csv = DIR / f"official_30_results_{tag}.csv"
    with out_csv.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(
            [
                "case_id",
                "client_item",
                "client_unit",
                "client_price_per_unit_idr",
                "supplier_product",
                "supplier_pack",
                "supplier_price_idr",
                "same_product",
                "converted_price_idr",
                "price_diff_idr",
                "price_diff_pct",
                "flags",
                "question_for_a_person",
                "reason",
            ]
        )
        for r in results:
            if "http_error" in r:
                w.writerow([r["case_id"], "HTTP_ERROR", r["http_error"], r.get("detail", "")])
                continue
            w.writerow(
                [
                    r["case_id"],
                    r["client_item"],
                    r["client_unit"],
                    "" if r["client_price_idr"] is None else int(r["client_price_idr"]),
                    r["supplier_product"],
                    r["supplier_pack"],
                    int(r["supplier_price_idr"]),
                    r["same_product"],
                    "" if r["converted_price_idr"] is None else r["converted_price_idr"],
                    "" if r["price_diff_idr"] is None else round(r["price_diff_idr"]),
                    "" if r["price_diff_pct"] is None else f"{r['price_diff_pct']}%",
                    "; ".join(r["flags"]),
                    r["question_for_a_person"],
                    r["reason"],
                ]
            )

    print(f"\n=== OFFICIAL 30-CASE EVAL ({tag} | engine={engine} | profile={profile}) ===")
    print(
        f"  Odd Key Match: {match_pass}/15 | Odd Key Price: {price_pass}/15 | Both Exact: {both_pass}/15 | Q-Violations: {q_violations}"
    )
    print(
        f"  LLM Calls: {total_llm_calls}/30 (bypass {summary['bypass_pct']}%) | Fallbacks: {total_fallbacks} | Cost: ${total_cost_usd:.6f} (Rp {summary['total_cost_idr']})"
    )
    print(
        f"  Extrapolated 100 items: Gemini ${cost_100_usd:.5f} (Rp {summary['extrapolated_100_items_gemini_idr']}) | GPT-6 Luna ${luna_100_usd:.5f} (Rp {summary['extrapolated_100_items_luna_idr']})"
    )
    print("\n--- ODD CASES MISMATCHES / AUDIT ---")
    for r in graded:
        status = "PASS" if (r["match_ok"] and r["price_ok"]) else "DIFF"
        exp = r["expected"]
        print(
            f"  Case {r['case_id']:2d} [{status}] got=({r['same_product']:6s}, {str(r['converted_price_idr']):>7s}) "
            f"exp=({exp['same_product']:6s}, {str(exp['converted_price_idr']):>7s}) "
            f"| flags={r['flags']} | src={r['source']}"
        )
        if status == "DIFF":
            print(f"      reason: {r['reason']}")
            print(f"      got Q : {r['question_for_a_person']}")
            print(f"      exp Q : {exp['question_for_a_person']}")

    print("\n--- EVEN CASES (15 JUDGED BY WAYNE) ---")
    for r in results:
        if "expected" not in r:
            if "http_error" in r:
                print(f"  Case {r['case_id']:2d} [HTTP {r['http_error']}] {r['detail']}")
            else:
                print(
                    f"  Case {r['case_id']:2d} got=({r['same_product']:6s}, {str(r['converted_price_idr']):>7s}, diff={r['price_diff_pct']}%) "
                    f"| flags={r['flags']} | Q={r['question_for_a_person'][:70]} | src={r['source']}"
                )

    return summary


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:8001")
    ap.add_argument("--engine", default="direct")
    ap.add_argument("--profile", default="P1_HYBRID_L1")
    ap.add_argument("--no-clear", action="store_true")
    ap.add_argument("--pace", type=float, default=1.5)
    ap.add_argument("--tag", default="baseline")
    args = ap.parse_args()
    asyncio.run(
        run_eval(
            base_url=args.url,
            engine=args.engine,
            profile=args.profile,
            clear_cache=not args.no_clear,
            pace_s=args.pace,
            tag=args.tag,
        )
    )
