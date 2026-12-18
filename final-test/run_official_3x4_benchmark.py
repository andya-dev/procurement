"""
BUYAMIA Official 30-Case Controlled 3x4 Factorial & A/B/C Benchmark Harness
===========================================================================
Benchmarks the ACTUAL Official BUYAMIA 30-Case Sample File
(`buyamia_official_30_cases.csv` + 15 odd-numbered official answer keys)
across:
  - 3 Equalized Frameworks:
      A (:8001): Python 3.13 + FastAPI
      B (:8002): Rust 1.100  + Actix-web 4 (--release)
      C (:8003): Go 1.27     + Fiber v3
  - 4 Dynamic Cloud-Native Architectures (`X-Arch-Profile`):
      P0_NAIVE_CLOUD, P1_HYBRID_L1, P2_HYBRID_L1_L2 (Qdrant Multi-Vector + is_tenant + INT8), P3_CLOUD_CASCADE
  - 300-Request Pure Official-30-Case PG16 ACID + Redis 7 Stress (c=20, 0 LLM)
  - 4/4 Chaos Reliability Suite + 30/30 Live Shadow Parity (`POST /compare/check`)

Outputs incremental JSON telemetry to `final-test/official_benchmark_3x4.json`.
"""

from __future__ import annotations

import asyncio
import csv
import json
import statistics
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx
import psutil

ROUTER_URL = "http://127.0.0.1:8010"
DIR = Path(__file__).resolve().parent
CASES_CSV = DIR / "buyamia_official_30_cases.csv"
KEY_CSV = DIR / "buyamia_official_answer_key_15.csv"
OUT_JSON = DIR / "official_benchmark_3x4.json"

LANGUAGES = [
    ("a", "Python 3.13 (FastAPI)", 8001),
    ("b", "Rust 1.100 (Actix-web 4)", 8002),
    ("c", "Go 1.27 (Fiber v3)", 8003),
]

# 10 realistic supplier paraphrases of Buyamia's actual Official Cases (to empirically test Qdrant L2!)
OFFICIAL_PARAPHRASES = [
    {"case_id": 1, "client_item": "Vanilla essence Red Bell 55 ml", "client_unit": "bottle 55 ml", "client_price": 8910, "supplier_product": "Red Bell Essence Vanili Cair", "supplier_pack": "per liter", "supplier_price": 127273},
    {"case_id": 2, "client_item": "Shrimp cracker Finna 380 gr", "client_unit": "pack 380 gr", "client_price": 33322, "supplier_product": "Finna Kerupuk Udang Asli", "supplier_pack": "1 kg", "supplier_price": 72895},
    {"case_id": 3, "client_item": "Garlic powder Jays 80 gr", "client_unit": "bottle 80 gr", "client_price": 28215, "supplier_product": "Jays Bawang Putih Bubuk Halus", "supplier_pack": "per gram", "supplier_price": 331},
    {"case_id": 6, "client_item": "Tomato sauce ABC galon 5.7 kg", "client_unit": "kg", "client_price": 20790, "supplier_product": "ABC Saus Tomat Galon", "supplier_pack": "galon 5.7 kg", "supplier_price": 112000},
    {"case_id": 7, "client_item": "Toilet paper Livi Evo Premium", "client_unit": "roll", "client_price": 2725, "supplier_product": "Livi Evo Premium Tissue Toilet", "supplier_pack": "karton isi 150 roll", "supplier_price": 408000},
    {"case_id": 8, "client_item": "Rice vinegar Narcissus 600 ml", "client_unit": "bottle 600 ml", "client_price": 26730, "supplier_product": "Narcissus Cuka Beras 600 ml", "supplier_pack": "dus isi 12 botol", "supplier_price": 294000},
    {"case_id": 13, "client_item": "Dish sponge", "client_unit": "pcs", "client_price": 4800, "supplier_product": "Scotch-Brite Spons Cuci Piring", "supplier_pack": "pak isi 3", "supplier_price": 8493},
    {"case_id": 20, "client_item": "Flour Cakra Kembar", "client_unit": "kg", "client_price": 10019, "supplier_product": "Cakra Kembar Tepung Terigu", "supplier_pack": "sak 25 kg", "supplier_price": 245000},
    {"case_id": 22, "client_item": "Cooking oil Bimoli 18 L", "client_unit": "jerigen 18 L", "client_price": 285000, "supplier_product": "Bimoli Minyak Goreng Pouch 2 L", "supplier_pack": "pouch 2 L", "supplier_price": 38000},
    {"case_id": 29, "client_item": "Dish soap Sunlight 5 L", "client_unit": "jerigen 5 L", "client_price": 68000, "supplier_product": "Sunlight Sabun Cuci Piring Refill 755 ml", "supplier_pack": "pouch 755 ml", "supplier_price": 16900},
]


def pct(vals: list[float], p: float) -> float:
    if not vals:
        return 0.0
    sv = sorted(vals)
    k = (len(sv) - 1) * (p / 100.0)
    f = int(k)
    c = min(f + 1, len(sv) - 1)
    return round(sv[f] + (sv[c] - sv[f]) * (k - f), 2)


def measure_os_footprint() -> dict[str, dict[str, Any]]:
    port_map = {8001: "a", 8002: "b", 8003: "c"}
    out: dict[str, dict[str, Any]] = {}
    for conn in psutil.net_connections(kind="inet"):
        if conn.status == "LISTEN" and conn.laddr.port in port_map and conn.pid:
            opt = port_map[conn.laddr.port]
            if opt not in out:
                proc = psutil.Process(conn.pid)
                out[opt] = {
                    "pid": conn.pid,
                    "os_rss_mb": round(proc.memory_info().rss / (1024 * 1024), 2),
                    "os_threads": proc.num_threads(),
                }
    return out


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


def row_to_payload(row: dict[str, Any], profile: str, org_id: str = "COMP-OFFICIAL-BENCH") -> dict[str, Any]:
    return {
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
        "client_org_id": org_id,
        "arch_profile": profile,
    }


class CloudPacer:
    def __init__(self, min_gap_s: float = 4.2) -> None:
        self.min_gap_s = min_gap_s
        self._last = 0.0
        self._lock = asyncio.Lock()

    async def pace_after_llm(self, llm_calls: int) -> None:
        if llm_calls <= 0:
            return
        async with self._lock:
            now = time.perf_counter()
            wait = self.min_gap_s * llm_calls - (now - self._last)
            if wait > 0:
                await asyncio.sleep(wait)
            self._last = time.perf_counter()


async def post_clean(
    client: httpx.AsyncClient,
    opt: str,
    profile: str,
    payload: dict[str, Any],
    pacer: CloudPacer | None = None,
) -> tuple[dict[str, Any], float]:
    for attempt in range(5):
        t0 = time.perf_counter()
        r = await client.post(
            f"/route/{opt}/v1/check",
            json=payload,
            headers={"X-Arch-Profile": profile},
        )
        dt_ms = (time.perf_counter() - t0) * 1000.0
        assert r.status_code == 200, f"HTTP {r.status_code}: {r.text[:250]}"
        b = r.json()
        had_fb = any(
            res.get("trace", {}).get("semantic_provenance", {}).get("source") == "safe_outage_fallback"
            for res in b.get("results", [])
        )
        if not had_fb or attempt == 4:
            if pacer is not None:
                await pacer.pace_after_llm(int(b["metrics"].get("llm_calls", 0)))
            return b, dt_ms
        await asyncio.sleep(8.0 * (attempt + 1))
    raise RuntimeError("unreachable")


async def run_official_30_cell(
    client: httpx.AsyncClient,
    opt: str,
    profile: str,
    cases: list[dict[str, Any]],
    ans_key: dict[int, dict[str, Any]],
    pacer: CloudPacer,
    clear_first: bool = True,
    concurrency: int = 1,
) -> dict[str, Any]:
    if clear_first:
        await client.post(f"/route/{opt}/v1/cache/clear")

    sem = asyncio.Semaphore(concurrency)
    cli_ms: list[float] = []
    srv_ms: list[float] = []
    odd_match_ok = 0
    odd_price_ok = 0
    odd_both_ok = 0
    q_violations = 0
    silent_guesses = 0
    fallbacks = 0
    llm_calls = 0
    cache_hits = 0
    qdrant_l2 = 0
    escalations = 0
    p_tok = 0
    c_tok = 0
    cost_usd = 0.0
    mismatches: list[str] = []
    per_case: list[dict[str, Any]] = []

    async def one(row: dict[str, Any]) -> None:
        nonlocal odd_match_ok, odd_price_ok, odd_both_ok, q_violations, silent_guesses
        nonlocal fallbacks, llm_calls, cache_hits, qdrant_l2, escalations, p_tok, c_tok, cost_usd
        async with sem:
            b, dt = await post_clean(
                client,
                opt,
                profile,
                row_to_payload(row, profile),
                pacer=pacer if concurrency == 1 else None,
            )
            cli_ms.append(dt)
            m = b["metrics"]
            srv_ms.append(float(m.get("total_latency_ms", dt)))
            llm_calls += int(m.get("llm_calls", 0))
            cache_hits += int(m.get("cache_hits", 0))
            qdrant_l2 += int(m.get("qdrant_l2_hits", 0))
            escalations += int(m.get("cascade_escalations", 0))
            p_tok += int(m.get("prompt_tokens", 0))
            c_tok += int(m.get("completion_tokens", 0))
            cost_usd += float(m.get("estimated_cost_usd", 0.0))

            res = b["results"][0]
            src = res.get("trace", {}).get("semantic_provenance", {}).get("source", "")
            if src == "safe_outage_fallback":
                fallbacks += 1

            cp_raw = res.get("converted_price_idr")
            cp_int = int(round(float(cp_raw))) if cp_raw is not None else None
            q = (res.get("clarification_question") or "").strip()
            if q.count("?") > 1 or (res.get("match") == "unsure" and not q):
                q_violations += 1
            if "unit_mismatch" in (res.get("flags") or []) and cp_raw is not None:
                silent_guesses += 1

            cid = row["case_id"]
            if cid in ans_key:
                exp = ans_key[cid]
                m_ok = res.get("match") == exp["same_product"]
                if exp["converted_price_idr"] is None:
                    p_ok = cp_int is None
                else:
                    p_ok = cp_int is not None and abs(cp_int - exp["converted_price_idr"]) <= 2
                if m_ok:
                    odd_match_ok += 1
                if p_ok:
                    odd_price_ok += 1
                if m_ok and p_ok:
                    odd_both_ok += 1
                else:
                    mismatches.append(f"Case {cid}: got=({res.get('match')}, {cp_int}) exp=({exp['same_product']}, {exp['converted_price_idr']})")

            per_case.append(
                {
                    "case_id": cid,
                    "match": res.get("match"),
                    "converted_price_idr": cp_int,
                    "flags": sorted(res.get("flags", [])),
                    "has_q": bool(q),
                    "source": src,
                }
            )

    t_wall = time.perf_counter()
    if concurrency == 1:
        for row in cases:
            await one(row)
    else:
        await asyncio.gather(*(one(row) for row in cases))
    wall_s = round(time.perf_counter() - t_wall, 3)

    n = len(cases)
    bypass_pct = round(100.0 * max(n - llm_calls, 0) / max(n, 1), 1)
    cost_100 = round(cost_usd * (100.0 / n), 6)
    luna_30 = (p_tok / 1e6) * 0.10 + (c_tok / 1e6) * 0.50
    luna_100 = round(luna_30 * (100.0 / n), 6)

    return {
        "cases": n,
        "odd_match_ok": odd_match_ok,
        "odd_match_pct": round(100.0 * odd_match_ok / 15.0, 1),
        "odd_price_ok": odd_price_ok,
        "odd_price_pct": round(100.0 * odd_price_ok / 15.0, 1),
        "odd_both_ok": odd_both_ok,
        "odd_both_pct": round(100.0 * odd_both_ok / 15.0, 1),
        "q_violations": q_violations,
        "silent_guess_violations": silent_guesses,
        "fallbacks": fallbacks,
        "llm_calls": llm_calls,
        "bypass_pct": bypass_pct,
        "cache_hits": cache_hits,
        "qdrant_l2_hits": qdrant_l2,
        "cascade_escalations": escalations,
        "prompt_tokens": p_tok,
        "completion_tokens": c_tok,
        "cost_usd": round(cost_usd, 6),
        "cost_idr": round(cost_usd * 16000.0, 2),
        "extrapolated_100_gemini_usd": cost_100,
        "extrapolated_100_gemini_idr": round(cost_100 * 16000.0, 2),
        "extrapolated_100_luna_usd": luna_100,
        "extrapolated_100_luna_idr": round(luna_100 * 16000.0, 2),
        "wall_clock_s": wall_s,
        "throughput_rps": round(n / max(wall_s, 0.001), 2),
        "server_p50_ms": pct(srv_ms, 50),
        "server_p95_ms": pct(srv_ms, 95),
        "server_p99_ms": pct(srv_ms, 99),
        "client_p50_ms": pct(cli_ms, 50),
        "client_p95_ms": pct(cli_ms, 95),
        "mismatches": mismatches,
    }


async def run_official_300_acid_stress(
    client: httpx.AsyncClient,
    opt: str,
    cases: list[dict[str, Any]],
    concurrency: int = 20,
) -> dict[str, Any]:
    """300 real PG16 ACID + Redis 7 HTTP requests = 10x all 30 Official Buyamia Cases (warm, 0 LLM)."""
    payloads = [row_to_payload(row, "P1_HYBRID_L1") for _ in range(10) for row in cases]
    sem = asyncio.Semaphore(concurrency)
    cli_ms: list[float] = []
    srv_ms: list[float] = []
    ok_count = 0
    llm_calls = 0
    fallbacks = 0

    async def one(p: dict[str, Any]) -> None:
        nonlocal ok_count, llm_calls, fallbacks
        async with sem:
            t0 = time.perf_counter()
            r = await client.post(f"/route/{opt}/v1/check", json=p, headers={"X-Arch-Profile": "P1_HYBRID_L1"})
            dt = (time.perf_counter() - t0) * 1000.0
            cli_ms.append(dt)
            if r.status_code == 200:
                ok_count += 1
                b = r.json()
                srv_ms.append(float(b["metrics"].get("total_latency_ms", dt)))
                llm_calls += int(b["metrics"].get("llm_calls", 0))
                if any(x.get("trace", {}).get("semantic_provenance", {}).get("source") == "safe_outage_fallback" for x in b.get("results", [])):
                    fallbacks += 1

    t0 = time.perf_counter()
    await asyncio.gather(*(one(p) for p in payloads))
    wall_s = round(time.perf_counter() - t0, 3)
    foot = measure_os_footprint().get(opt, {})
    rss_mb = float(foot.get("os_rss_mb", 0.0))
    rps = round(len(payloads) / max(wall_s, 0.001), 2)
    iqr = round(pct(srv_ms, 75) - pct(srv_ms, 25), 2)
    std = round(statistics.stdev(srv_ms), 2) if len(srv_ms) > 1 else 0.0

    return {
        "requests": len(payloads),
        "succeeded": ok_count,
        "llm_calls": llm_calls,
        "fallbacks": fallbacks,
        "wall_clock_s": wall_s,
        "throughput_rps": rps,
        "server_min_ms": round(min(srv_ms), 2) if srv_ms else 0.0,
        "server_p50_ms": pct(srv_ms, 50),
        "server_p75_ms": pct(srv_ms, 75),
        "server_p90_ms": pct(srv_ms, 90),
        "server_p95_ms": pct(srv_ms, 95),
        "server_p99_ms": pct(srv_ms, 99),
        "server_max_ms": round(max(srv_ms), 2) if srv_ms else 0.0,
        "server_iqr_ms": iqr,
        "server_stddev_ms": std,
        "client_p50_ms": pct(cli_ms, 50),
        "client_p95_ms": pct(cli_ms, 95),
        "client_p99_ms": pct(cli_ms, 99),
        "os_rss_mb": rss_mb,
        "os_threads": foot.get("os_threads", 0),
        "rps_per_mb": round(rps / rss_mb, 2) if rss_mb > 0 else 0.0,
    }


async def run_chaos_suite(client: httpx.AsyncClient, opt: str, cases: list[dict[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    # 1. Idempotency replay on Official Case 1
    ikey = f"idem-off-{opt}-{uuid.uuid4().hex[:8]}"
    p1 = row_to_payload(cases[0], "P1_HYBRID_L1")
    r1 = await client.post(f"/route/{opt}/v1/check", json=p1, headers={"Idempotency-Key": ikey})
    r2 = await client.post(f"/route/{opt}/v1/check", json=p1, headers={"Idempotency-Key": ikey})
    b2 = r2.json() if r2.status_code == 200 else {}
    out["idempotency"] = {
        "pass": r1.status_code == 200 and r2.status_code == 200 and b2.get("metrics", {}).get("idempotency_replayed") is True and b2.get("metrics", {}).get("llm_calls") == 0,
        "replayed": b2.get("metrics", {}).get("idempotency_replayed"),
    }

    # 2. 10x Concurrent Singleflight Burst on Official Case 5
    p5 = row_to_payload(cases[4], "P1_HYBRID_L1")
    resps = await asyncio.gather(*(client.post(f"/route/{opt}/v1/check", json=p5) for _ in range(10)))
    all_200 = all(r.status_code == 200 for r in resps)
    leaders = sum(int(r.json().get("metrics", {}).get("llm_calls", 0)) for r in resps if r.status_code == 200)
    out["singleflight_10x"] = {"pass": all_200 and leaders <= 1, "all_200": all_200, "leaders": leaders}

    # 3. Cloud Outage Safe Failover (Official Case 25 with unique uncached suffix)
    p25 = {
        "client_item": {"name": f"Rice premium 25 kg outagecheck {uuid.uuid4().hex[:4]}", "unit": "sack 25 kg", "quantity": 1, "current_price": 345000},
        "offers": [{"product_name": "Beras pandan wangi 5 kg", "pack_description": "karung 5 kg", "price": 78000}],
        "arch_profile": "P1_HYBRID_L1",
        "simulate_llm_outage": True,
    }
    ro = await client.post(f"/route/{opt}/v1/check", json=p25)
    bo = ro.json() if ro.status_code == 200 else {}
    res0 = (bo.get("results") or [{}])[0]
    out["outage_failover"] = {
        "pass": ro.status_code == 200 and res0.get("match") == "unsure" and bool(res0.get("clarification_question")),
        "status": ro.status_code,
        "match": res0.get("match"),
    }

    # 4. Durable Redis Streams Batch Job + DLQ (9 real Official Cases + 1 Malformed)
    job_items = [{"item_id": f"OFF-{c['case_id']:02d}", "client_item": row_to_payload(c, "P1_HYBRID_L1")["client_item"], "offers": row_to_payload(c, "P1_HYBRID_L1")["offers"]} for c in cases[:9]]
    job_items.append({"item_id": "OFF-BAD-10", "client_item": {"name": "", "unit": "", "quantity": -1, "current_price": -5}, "offers": []})
    rj = await client.post(f"/route/{opt}/v1/jobs/batch", json={"items": job_items, "client_org_id": "COMP-OFFICIAL-BENCH"})
    jid = rj.json().get("job_id") if rj.status_code == 200 else None
    job_state: dict[str, Any] = {}
    if jid:
        for _ in range(30):
            await asyncio.sleep(0.3)
            poll = await client.get(f"/route/{opt}/v1/jobs/{jid}")
            if poll.status_code == 200:
                job_state = poll.json()
                if job_state.get("status") in ("COMPLETED", "PARTIAL", "FAILED"):
                    break
    out["durable_streams_dlq"] = {
        "pass": job_state.get("status") == "PARTIAL" and job_state.get("succeeded_items") == 9 and job_state.get("failed_items") == 1,
        "status": job_state.get("status"),
        "succeeded": job_state.get("succeeded_items"),
        "failed": job_state.get("failed_items"),
    }
    out["passed"] = sum(1 for k in ("idempotency", "singleflight_10x", "outage_failover", "durable_streams_dlq") if out[k]["pass"])
    out["total"] = 4
    return out


async def run_shadow_30_parity(client: httpx.AsyncClient, cases: list[dict[str, Any]]) -> dict[str, Any]:
    agree_count = 0
    lat_a: list[float] = []
    lat_b: list[float] = []
    lat_c: list[float] = []
    diffs: list[str] = []
    for row in cases:
        r = await client.post("/compare/check", json=row_to_payload(row, "P1_HYBRID_L1"))
        assert r.status_code == 200
        b = r.json()
        if b.get("all_agree"):
            agree_count += 1
        else:
            diffs.append(f"Case {row['case_id']}: {b.get('offer_comparison')}")
        lm = b.get("latency_ms", {})
        lat_a.append(float(lm.get("A", 0.0)))
        lat_b.append(float(lm.get("B", 0.0)))
        lat_c.append(float(lm.get("C", 0.0)))
    return {
        "total_cases": len(cases),
        "agree_count": agree_count,
        "parity_pct": round(100.0 * agree_count / len(cases), 1),
        "p50_ms": {"A": pct(lat_a, 50), "B": pct(lat_b, 50), "C": pct(lat_c, 50)},
        "avg_ms": {"A": round(statistics.mean(lat_a), 2), "B": round(statistics.mean(lat_b), 2), "C": round(statistics.mean(lat_c), 2)},
        "diffs": diffs,
    }


def save_state(state: dict[str, Any]) -> None:
    OUT_JSON.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")


async def main() -> None:
    cases = load_cases()
    ans_key = load_answer_key()
    pacer = CloudPacer(min_gap_s=4.2)

    state: dict[str, Any] = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "dataset": "BUYAMIA_Assessment_Sample_Cases.xlsx (30 Official Cases · 15 Odd Keys + 15 Even Eval)",
        "suite_1a_frameworks_p1_cold": {},
        "suite_1a_frameworks_p1_warm": {},
        "suite_2_acid_300_stress": {},
        "suite_3_chaos": {},
        "suite_3_shadow_30_parity": {},
        "suite_1b_arch_ablation_rust": {},
        "suite_1b_p2_paraphrase_10": {},
    }

    async with httpx.AsyncClient(base_url=ROUTER_URL, timeout=90.0) as client:
        h = (await client.get("/v1/health")).json()
        print("FLEET HEALTH:", {k: v.get("status") for k, v in h.get("backends", {}).items()})

        # --- STAGE 1: A vs B vs C on Official 30 Cases (P1_HYBRID_L1 Cold + Warm) ---
        for opt, label, _port in LANGUAGES:
            print(f"\n[Stage 1A] Running Official 30 Cases COLD P1_HYBRID_L1 on {label}...")
            cold = await run_official_30_cell(client, opt, "P1_HYBRID_L1", cases, ans_key, pacer, clear_first=True, concurrency=1)
            state["suite_1a_frameworks_p1_cold"][opt] = cold
            print(f"  -> {opt.upper()} COLD: odd={cold['odd_both_ok']}/15 | llm={cold['llm_calls']} | fb={cold['fallbacks']} | cost=${cold['cost_usd']:.6f} | srv_p50={cold['server_p50_ms']}ms")
            save_state(state)

            print(f"[Stage 1A] Running Official 30 Cases WARM P1_HYBRID_L1 (c=20) on {label}...")
            warm = await run_official_30_cell(client, opt, "P1_HYBRID_L1", cases, ans_key, pacer, clear_first=False, concurrency=20)
            state["suite_1a_frameworks_p1_warm"][opt] = warm
            print(f"  -> {opt.upper()} WARM: wall={warm['wall_clock_s']}s ({warm['throughput_rps']} rps) | llm={warm['llm_calls']} | srv_p50={warm['server_p50_ms']}ms | srv_p99={warm['server_p99_ms']}ms")
            save_state(state)

        # --- STAGE 2: 300-Req Pure Official-30-Case ACID Stress (c=20, 0 LLM) ---
        for opt, label, _port in LANGUAGES:
            print(f"\n[Stage 2] Running 300-Req Official-30-Case Pure ACID Stress (c=20) on {label}...")
            st = await run_official_300_acid_stress(client, opt, cases, concurrency=20)
            state["suite_2_acid_300_stress"][opt] = st
            print(f"  -> {opt.upper()} ACID 300: {st['throughput_rps']} req/s ({st['wall_clock_s']}s) | p50={st['server_p50_ms']}ms | p99={st['server_p99_ms']}ms | RAM={st['os_rss_mb']}MB ({st['rps_per_mb']} rps/MB)")
            save_state(state)

        # --- STAGE 3: Chaos 4/4 + Full 30/30 Live Shadow Parity ---
        for opt, label, _port in LANGUAGES:
            print(f"\n[Stage 3] Running Chaos 4/4 on {label}...")
            ch = await run_chaos_suite(client, opt, cases)
            state["suite_3_chaos"][opt] = ch
            print(f"  -> {opt.upper()} CHAOS: {ch['passed']}/{ch['total']}")
            save_state(state)

        print("\n[Stage 3] Running FULL 30/30 Official Live Shadow Compare (/compare/check)...")
        sh = await run_shadow_30_parity(client, cases)
        state["suite_3_shadow_30_parity"] = sh
        print(f"  -> SHADOW 30/30 PARITY: {sh['agree_count']}/{sh['total_cases']} ({sh['parity_pct']}%) | p50_ms={sh['p50_ms']}")
        save_state(state)

        # --- STAGE 4: Architecture Ablation (P0, P1 reused, P2 + 10-Paraphrase L2, P3 on Rust Actix-web 4) ---
        state["suite_1b_arch_ablation_rust"]["P1_HYBRID_L1"] = state["suite_1a_frameworks_p1_cold"]["b"]

        for prof in ("P0_NAIVE_CLOUD", "P2_HYBRID_L1_L2", "P3_CLOUD_CASCADE"):
            print(f"\n[Stage 4] Running Official 30 Cases {prof} on Rust Actix-web 4 (:8002)...")
            res = await run_official_30_cell(client, "b", prof, cases, ans_key, pacer, clear_first=True, concurrency=1)
            state["suite_1b_arch_ablation_rust"][prof] = res
            print(f"  -> RUST {prof}: odd={res['odd_both_ok']}/15 | llm={res['llm_calls']} | esc={res['cascade_escalations']} | fb={res['fallbacks']} | cost=${res['cost_usd']:.6f} | srv_p50={res['server_p50_ms']}ms")
            save_state(state)

            if prof == "P2_HYBRID_L1_L2":
                # Give async Qdrant background upserts 2s to finish indexing
                await asyncio.sleep(2.5)
                print("[Stage 4] Testing 10 Official Bilingual Paraphrases against Qdrant Multi-Vector L2...")
                para_l2_hits = 0
                para_llm = 0
                para_cost = 0.0
                para_fb = 0
                para_srv: list[float] = []
                para_details: list[dict[str, Any]] = []
                for prow in OFFICIAL_PARAPHRASES:
                    b, dt = await post_clean(client, "b", "P2_HYBRID_L1_L2", row_to_payload(prow, "P2_HYBRID_L1_L2"), pacer=pacer)
                    m = b["metrics"]
                    r0 = b["results"][0]
                    src = r0.get("trace", {}).get("semantic_provenance", {}).get("source", "")
                    para_l2_hits += int(m.get("qdrant_l2_hits", 0))
                    para_llm += int(m.get("llm_calls", 0))
                    para_cost += float(m.get("estimated_cost_usd", 0.0))
                    if src == "safe_outage_fallback":
                        para_fb += 1
                    para_srv.append(float(m.get("total_latency_ms", dt)))
                    para_details.append({"case_id": prow["case_id"], "supplier_paraphrase": prow["supplier_product"], "match": r0.get("match"), "qdrant_l2": int(m.get("qdrant_l2_hits", 0)), "llm_calls": int(m.get("llm_calls", 0)), "source": src})
                state["suite_1b_p2_paraphrase_10"] = {
                    "total_paraphrases": len(OFFICIAL_PARAPHRASES),
                    "qdrant_l2_hits": para_l2_hits,
                    "l2_hit_rate_pct": round(100.0 * para_l2_hits / len(OFFICIAL_PARAPHRASES), 1),
                    "llm_calls": para_llm,
                    "fallbacks": para_fb,
                    "cost_usd": round(para_cost, 6),
                    "server_p50_ms": pct(para_srv, 50),
                    "details": para_details,
                }
                print(f"  -> QDRANT L2 PARAPHRASE (10 official SKUs): l2_hits={para_l2_hits}/10 ({state['suite_1b_p2_paraphrase_10']['l2_hit_rate_pct']}%) | llm={para_llm} | cost=${para_cost:.6f}")
                save_state(state)

    print("\n=== OFFICIAL 30-CASE 3x4 BENCHMARK COMPLETE ===")
    print("Saved:", OUT_JSON)


if __name__ == "__main__":
    asyncio.run(main())
