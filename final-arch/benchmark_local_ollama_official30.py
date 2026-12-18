"""
Experiment 3 — Local Self-Hosted Ollama LLM Judges vs Cloud Gemini on Official 30 Cases
=======================================================================================
Runs the EXACT SAME deterministic pipeline (unit_parser + price_math + fast_path + policy)
from `services/python-fastapi` on Buyamia's Official 30-Case Sample File while swapping ONLY
the semantic LLM judge backend between:
  1. Local Ollama `llama3.2:3b` (2.0 GB, RTX 4050 6 GB VRAM, $0 API)
  2. Local Ollama `qwen2.5:7b` (4.7 GB, untuned raw system prompt, RTX 4050, $0 API)
  3. Local Ollama `buyamia-judge-qwen7b` (custom tuned Modelfile w/ domain calibration & few-shots, RTX 4050, $0 API)
  4. Reference Baseline: Cloud `gemini-3.5-flash-lite` (measured earlier: 15/15, $0.01377, 600ms p50)

Measures real accuracy (15 odd keys), exact price accuracy, silent guesses, question
discipline, latency (p50/p95/wall), measured tokens/sec on RTX 4050, and live VRAM!
"""

from __future__ import annotations

import csv
import json
import statistics
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import httpx

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "services" / "python-fastapi"))

from app.domain.models import ClientItemInput, MatchVerdict, SemanticVerdict, SupplierOfferInput
from app.rules.fast_path import evaluate_fast_path
from app.rules.policy import synthesize_policy_decision
from app.rules.price_math import compute_price_conversion
from app.rules.unit_parser import parse_client_unit, parse_supplier_unit

OLLAMA_URL = "http://127.0.0.1:11434"
CASES_CSV = ROOT / "final-test" / "buyamia_official_30_cases.csv"
KEY_CSV = ROOT / "final-test" / "buyamia_official_answer_key_15.csv"

RAW_PROMPT = """You are a procurement product matcher. Compare client_item with supplier_offers.
Return ONLY valid JSON:
{"verdicts":[{"offer_index":0,"match":"yes"|"no"|"unsure","reason":"<1 sentence>","different_brand":false,"different_size_spec":false,"clarification_question":null,"confidence":0.9}]}"""


def load_cases() -> list[dict[str, Any]]:
    rows = []
    with CASES_CSV.open("r", encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            rp = (r.get("client_price_per_unit_idr") or "").strip()
            rows.append({
                "case_id": int(r["case_id"]),
                "client_item": r["client_item"].strip(),
                "client_unit": r["client_unit"].strip(),
                "client_price": float(rp) if rp else None,
                "supplier_product": r["supplier_product"].strip(),
                "supplier_pack": r["supplier_pack"].strip(),
                "supplier_price": float(r["supplier_price_idr"].strip()),
            })
    return rows


def load_key() -> dict[int, dict[str, Any]]:
    k = {}
    with KEY_CSV.open("r", encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            cp = (r.get("converted_price_idr") or "").strip()
            k[int(r["case_id"])] = {
                "same_product": r["same_product"].strip().lower(),
                "converted_price_idr": int(round(float(cp))) if cp else None,
            }
    return k


def query_vram_used_mb() -> int:
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
            text=True,
            timeout=5,
        ).strip()
        return int(out.splitlines()[0].strip())
    except Exception:
        return 0


def parse_json_verdict(raw_text: str, client_name: str, supplier_name: str) -> SemanticVerdict:
    s = raw_text.strip()
    if s.startswith("```"):
        s = "\n".join(ln for ln in s.splitlines() if not ln.strip().startswith("```"))
    st, en = s.find("{"), s.rfind("}")
    if st != -1 and en > st:
        s = s[st : en + 1]
    try:
        data = json.loads(s)
        item = (data.get("verdicts") or [data])[0]
        m_str = str(item.get("match", "unsure")).strip().lower()
        mv = m_str if m_str in ("yes", "no", "unsure") else "unsure"
        q = item.get("clarification_question") if mv == "unsure" else None
        return SemanticVerdict(
            match=mv,
            reason=str(item.get("reason") or "Local Ollama semantic verdict"),
            different_brand=bool(item.get("different_brand", False)),
            different_size_spec=bool(item.get("different_size_spec", False)),
            clarification_question=q,
            confidence=float(item.get("confidence", 0.85)),
            source="ollama_local",
        )
    except Exception as exc:
        return SemanticVerdict(
            match="unsure",
            reason=f"JSON parse fallback ({exc})",
            clarification_question=f"Is '{supplier_name}' equivalent to '{client_name}'?",
            confidence=0.0,
            source="ollama_parse_fallback",
        )


def eval_ollama_model(
    model_name: str,
    use_modelfile_system: bool,
    cases: list[dict[str, Any]],
    ans_key: dict[int, dict[str, Any]],
) -> dict[str, Any]:
    lat_ms: list[float] = []
    llm_lat_ms: list[float] = []
    tok_speeds: list[float] = []
    odd_match = 0
    odd_price = 0
    odd_both = 0
    q_viol = 0
    silent_guess = 0
    json_parse_err = 0
    llm_calls = 0
    peak_vram = 0
    mismatches: list[str] = []

    with httpx.Client(base_url=OLLAMA_URL, timeout=120.0) as client:
        # Warm-load model into RTX 4050 VRAM so cold model load time doesn't distort p50
        client.post(
            "/api/chat",
            json={
                "model": model_name,
                "stream": False,
                "format": "json",
                "options": {"temperature": 0.0, "num_predict": 16},
                "messages": [{"role": "user", "content": "Return {\"ok\":true}"}],
            },
        )
        peak_vram = max(peak_vram, query_vram_used_mb())

        t_wall0 = time.perf_counter()
        for row in cases:
            t0 = time.perf_counter()
            ci = ClientItemInput(
                name=row["client_item"],
                unit=row["client_unit"],
                quantity=1,
                current_price=row["client_price"],
            )
            off = SupplierOfferInput(
                product_name=row["supplier_product"],
                pack_description=row["supplier_pack"],
                price=row["supplier_price"],
            )
            c_ast = parse_client_unit(ci.name, ci.unit)
            s_ast = parse_supplier_unit(off.product_name, off.pack_description)
            conv = compute_price_conversion(ci, off, c_ast, s_ast)

            sem = evaluate_fast_path(ci, off, c_ast, s_ast)
            if sem is None:
                llm_calls += 1
                user_msg = json.dumps({
                    "client_item": {"name": ci.name, "unit": ci.unit},
                    "supplier_offers": [{"offer_index": 0, "product_name": off.product_name, "pack_description": off.pack_description}],
                })
                messages = (
                    [{"role": "user", "content": user_msg}]
                    if use_modelfile_system
                    else [
                        {"role": "system", "content": RAW_PROMPT},
                        {"role": "user", "content": user_msg},
                    ]
                )
                tl0 = time.perf_counter()
                r = client.post(
                    "/api/chat",
                    json={
                        "model": model_name,
                        "stream": False,
                        "format": "json",
                        "options": {"temperature": 0.0, "num_predict": 220},
                        "messages": messages,
                    },
                )
                r.raise_for_status()
                llm_dt = (time.perf_counter() - tl0) * 1000.0
                llm_lat_ms.append(llm_dt)
                data = r.json()
                ec = int(data.get("eval_count", 0))
                ed = int(data.get("eval_duration", 0))
                if ec > 0 and ed > 0:
                    tok_speeds.append(ec / (ed / 1e9))
                txt = data.get("message", {}).get("content", "")
                sem = parse_json_verdict(txt, ci.name, off.product_name)
                if sem.source == "ollama_parse_fallback":
                    json_parse_err += 1
                peak_vram = max(peak_vram, query_vram_used_mb())

            final_match, final_reason, converted_price, _diff_idr, _diff_pct, flags, clar_q, _overrides = (
                synthesize_policy_decision(ci, off, c_ast, s_ast, conv, sem)
            )
            dt_ms = (time.perf_counter() - t0) * 1000.0
            lat_ms.append(dt_ms)

            cp_int = int(round(converted_price)) if converted_price is not None else None
            q = (clar_q or "").strip()
            if q.count("?") > 1 or (final_match == "unsure" and not q):
                q_viol += 1
            if "unit_mismatch" in flags and converted_price is not None:
                silent_guess += 1

            cid = row["case_id"]
            if cid in ans_key:
                exp = ans_key[cid]
                m_ok = final_match == exp["same_product"]
                if exp["converted_price_idr"] is None:
                    p_ok = cp_int is None
                else:
                    p_ok = cp_int is not None and abs(cp_int - exp["converted_price_idr"]) <= 2
                if m_ok:
                    odd_match += 1
                if p_ok:
                    odd_price += 1
                if m_ok and p_ok:
                    odd_both += 1
                else:
                    mismatches.append(f"Case {cid}: got=({final_match}, {cp_int}) exp=({exp['same_product']}, {exp['converted_price_idr']}) | {final_reason[:90]}")

        wall_s = round(time.perf_counter() - t_wall0, 2)

    sv = sorted(lat_ms)
    p50 = round(statistics.median(sv), 2)
    p95 = round(sv[min(int(len(sv) * 0.95), len(sv) - 1)], 2)
    avg_tps = round(statistics.mean(tok_speeds), 1) if tok_speeds else 0.0
    avg_llm_ms = round(statistics.mean(llm_lat_ms), 1) if llm_lat_ms else 0.0

    return {
        "model": model_name,
        "odd_match_ok": odd_match,
        "odd_price_ok": odd_price,
        "odd_both_ok": odd_both,
        "odd_both_pct": round(100.0 * odd_both / 15.0, 1),
        "q_violations": q_viol,
        "silent_guess_violations": silent_guess,
        "json_parse_errors": json_parse_err,
        "llm_calls": llm_calls,
        "wall_clock_s": wall_s,
        "p50_ms": p50,
        "p95_ms": p95,
        "avg_llm_call_ms": avg_llm_ms,
        "avg_tokens_per_sec": avg_tps,
        "peak_vram_mb": peak_vram,
        "api_cost_usd": 0.0,
        "mismatches": mismatches,
    }


def main() -> None:
    cases = load_cases()
    ans_key = load_key()

    # Build our custom tuned Ollama Modelfile first!
    mf = OUT_DIR / "Modelfile.buyamia-judge-qwen7b"
    print("Creating custom tuned Ollama model `buyamia-judge-qwen7b`...")
    subprocess.run(["ollama", "create", "buyamia-judge-qwen7b", "-f", str(mf)], check=True)

    results = {}
    for key, m_name, use_mf in [
        ("llama32_3b_raw", "llama3.2:3b", False),
        ("qwen25_7b_raw", "qwen2.5:7b", False),
        ("buyamia_judge_qwen7b_tuned", "buyamia-judge-qwen7b", True),
    ]:
        print(f"\n[Exp 3] Evaluating Official 30 Cases on local RTX 4050 -> {m_name}...")
        res = eval_ollama_model(m_name, use_mf, cases, ans_key)
        results[key] = res
        print(
            f"  -> {m_name}: odd={res['odd_both_ok']}/15 ({res['odd_both_pct']}%) | "
            f"q_viol={res['q_violations']} | guess={res['silent_guess_violations']} | "
            f"wall={res['wall_clock_s']}s | p50={res['p50_ms']}ms | {res['avg_tokens_per_sec']} tok/s | VRAM={res['peak_vram_mb']} MB"
        )
        for mm in res["mismatches"]:
            print(f"     DIFF: {mm}")

    out_json = OUT_DIR / "exp3_ollama_local_official30.json"
    out_json.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print("\nSaved:", out_json)


if __name__ == "__main__":
    main()
