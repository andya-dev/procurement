"""
BUYAMIA Like-for-Like Price Check — Universal CLI File Evaluator
================================================================
Ready to run on Buyamia's official ~30 sample cases (.json, .csv, or .xlsx)!

Usage:
  python cli/evaluate_file.py datasets/synthetic_30_cases.json --engine c --profile P1_HYBRID_L1
  python cli/evaluate_file.py path/to/buyamia_official_30_cases.xlsx --engine a --output cli/outputs/eval_report.json
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import json
import sys
import time
from pathlib import Path
from typing import Any

import httpx


def _parse_number(val: Any) -> float:
    if val is None or val == "":
        return 0.0
    if isinstance(val, (int, float)):
        return float(val)
    s = str(val).strip().replace("Rp", "").replace("IDR", "").replace(" ", "")
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".")
    elif s.count(".") >= 1 and len(s.split(".")[-1]) == 3:
        s = s.replace(".", "")
    elif "," in s:
        s = s.replace(",", ".")
    return float(s)


def load_cases(path: Path) -> list[dict[str, Any]]:
    suffix = path.suffix.lower()
    if suffix == ".json":
        raw = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(raw, dict) and "cases" in raw:
            return raw["cases"]
        if isinstance(raw, dict) and "items" in raw:
            return raw["items"]
        if isinstance(raw, list):
            return raw
        raise ValueError(f"Unsupported JSON shape in {path}")

    rows: list[dict[str, Any]] = []
    if suffix == ".csv":
        with path.open("r", encoding="utf-8-sig", newline="") as f:
            rows = list(csv.DictReader(f))
    elif suffix in (".xlsx", ".xls"):
        try:
            import openpyxl
        except ImportError as exc:
            raise RuntimeError("Install openpyxl to evaluate Excel files: pip install openpyxl") from exc
        wb = openpyxl.load_workbook(path, data_only=True)
        ws = wb.active
        headers = [str(cell.value or "").strip() for cell in ws[1]]
        for r in ws.iter_rows(min_row=2, values_only=True):
            if any(v is not None and str(v).strip() != "" for v in r):
                rows.append(dict(zip(headers, r)))
    else:
        raise ValueError(f"Unsupported file format '{suffix}'. Use .json, .csv, or .xlsx")

    # Normalize flat tabular rows into standard Buyamia API cases
    grouped: dict[str, dict[str, Any]] = {}
    for idx, r in enumerate(rows, start=1):
        norm = {str(k).strip().lower().replace(" ", "_"): v for k, v in r.items() if k is not None}
        case_id = str(norm.get("case_id") or norm.get("id") or f"ROW-{idx:03d}")
        client_name = str(norm.get("client_item_name") or norm.get("client_item") or norm.get("item_name") or norm.get("name") or "").strip()
        client_unit = str(norm.get("client_unit") or norm.get("unit") or "1 pcs").strip()
        client_qty = _parse_number(norm.get("client_quantity") or norm.get("quantity") or norm.get("qty") or 1)
        client_price = _parse_number(norm.get("client_price") or norm.get("current_price") or norm.get("baseline_price") or 0)

        offer_name = str(norm.get("supplier_product_name") or norm.get("offer_name") or norm.get("supplier_item") or norm.get("product_name") or "").strip()
        offer_pack = str(norm.get("supplier_pack") or norm.get("pack_description") or norm.get("pack") or "").strip()
        offer_price = _parse_number(norm.get("supplier_price") or norm.get("offer_price") or norm.get("price") or 0)
        supplier_name = str(norm.get("supplier_name") or norm.get("supplier") or "").strip() or None

        key = f"{case_id}::{client_name}::{client_unit}"
        if key not in grouped:
            grouped[key] = {
                "case_id": case_id,
                "client_item": {
                    "name": client_name,
                    "unit": client_unit,
                    "quantity": client_qty,
                    "current_price": client_price,
                },
                "offers": [],
                "ground_truth": [],
            }
        grouped[key]["offers"].append({
            "product_name": offer_name,
            "pack_description": offer_pack,
            "price": offer_price,
            "supplier_name": supplier_name,
        })
        exp_match = norm.get("expected_match") or norm.get("label") or norm.get("match")
        if exp_match is not None and str(exp_match).strip() != "":
            exp_price_raw = norm.get("expected_converted_price_idr") or norm.get("expected_price")
            exp_price = None if (exp_price_raw is None or str(exp_price_raw).strip().lower() in ("", "null", "none")) else _parse_number(exp_price_raw)
            grouped[key]["ground_truth"].append({
                "expected_match": str(exp_match).strip().lower(),
                "expected_converted_price_idr": exp_price,
            })

    return list(grouped.values())


async def evaluate(args: argparse.Namespace) -> int:
    input_path = Path(args.input)
    if not input_path.exists():
        print(f"[ERROR] File not found: {input_path}", file=sys.stderr)
        return 1

    cases = load_cases(input_path)
    print(f"Loaded {len(cases)} cases from {input_path.name} -> target={args.router}/route/{args.engine}/v1/check (profile={args.profile})")

    results_out: list[dict[str, Any]] = []
    total_offers = 0
    labeled_offers = 0
    match_correct = 0
    math_correct = 0
    silent_guesses = 0
    single_q_violations = 0
    total_llm_calls = 0
    total_cost_usd = 0.0
    t0 = time.perf_counter()

    async with httpx.AsyncClient(base_url=args.router, timeout=60.0) as client:
        for case in cases:
            payload = {
                "client_item": case["client_item"],
                "offers": case["offers"],
                "arch_profile": args.profile,
            }
            resp = await client.post(
                f"/route/{args.engine}/v1/check",
                json=payload,
                headers={"X-Arch-Profile": args.profile},
            )
            resp.raise_for_status()
            body = resp.json()
            m = body["metrics"]
            total_llm_calls += int(m.get("llm_calls", 0))
            total_cost_usd += float(m.get("estimated_cost_usd", 0.0))

            gts = case.get("ground_truth") or []
            for i, res in enumerate(body["results"]):
                total_offers += 1
                if res["match"] == "unsure":
                    q = res.get("clarification_question") or ""
                    if q.count("?") != 1:
                        single_q_violations += 1
                elif res.get("clarification_question") is not None:
                    single_q_violations += 1

                if "unit_mismatch" in res.get("flags", []) and res["converted_price_idr"] is not None:
                    silent_guesses += 1

                if i < len(gts) and gts[i].get("expected_match"):
                    labeled_offers += 1
                    if res["match"] == gts[i]["expected_match"]:
                        match_correct += 1
                    exp_p = gts[i].get("expected_converted_price_idr")
                    if exp_p is None and res["converted_price_idr"] is None:
                        math_correct += 1
                    elif exp_p is not None and res["converted_price_idr"] is not None and abs(res["converted_price_idr"] - exp_p) <= 1.0:
                        math_correct += 1

            results_out.append({
                "case_id": case.get("case_id"),
                "trace_id": body["trace_id"],
                "client_item": case["client_item"],
                "results": body["results"],
                "metrics": m,
            })

            if args.pace > 0 and int(m.get("llm_calls", 0)) > 0:
                await asyncio.sleep(args.pace)

    wall_s = round(time.perf_counter() - t0, 2)
    summary = {
        "input_file": str(input_path),
        "engine": args.engine,
        "profile": args.profile,
        "cases": len(cases),
        "total_offers": total_offers,
        "labeled_offers": labeled_offers,
        "match_accuracy_pct": round(100.0 * match_correct / labeled_offers, 1) if labeled_offers else None,
        "math_accuracy_pct": round(100.0 * math_correct / labeled_offers, 1) if labeled_offers else None,
        "zero_silent_guess_violations": silent_guesses,
        "single_question_violations": single_q_violations,
        "llm_calls": total_llm_calls,
        "total_cost_usd": round(total_cost_usd, 6),
        "total_cost_idr": round(total_cost_usd * 16000.0, 2),
        "wall_clock_s": wall_s,
    }

    print("\n=== EVALUATION SUMMARY ===")
    print(json.dumps(summary, indent=2))

    if args.output:
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps({"summary": summary, "cases": results_out}, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"\nSaved detailed results -> {out_path}")

    return 0 if silent_guesses == 0 else 2


def main() -> None:
    parser = argparse.ArgumentParser(description="BUYAMIA Like-for-Like Price Check CLI File Evaluator")
    parser.add_argument("input", help="Path to .json, .csv, or .xlsx procurement test file")
    parser.add_argument("--router", default="http://127.0.0.1:8010", help="Router base URL (default: http://127.0.0.1:8010)")
    parser.add_argument("--engine", default="c", choices=["a", "b", "c"], help="Backend engine: a=Python FastAPI, b=Rust Actix-web, c=Go Fiber")
    parser.add_argument("--profile", default="P1_HYBRID_L1", choices=["P0_NAIVE_CLOUD", "P1_HYBRID_L1", "P2_HYBRID_L1_L2", "P3_CLOUD_CASCADE"])
    parser.add_argument("--pace", type=float, default=0.0, help="Optional pause seconds after live LLM calls to avoid free-tier 429 bursts")
    parser.add_argument("--output", default="", help="Optional output JSON report path")
    raise SystemExit(asyncio.run(evaluate(parser.parse_args())))


if __name__ == "__main__":
    main()
