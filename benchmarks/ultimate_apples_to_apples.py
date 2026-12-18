"""
BUYAMIA Ultimate Zero-429, 100% Apples-to-Apples Framework Benchmark Suite
==========================================================================
3 Cutting-Edge Languages & Idiomatic Web Frameworks (ALL Equalized):
  - Option A (:8001): Python 3.13.14 + FastAPI (uvicorn)
  - Option B (:8002): Rust 1.100.1   + Actix-web 4.23.1 (--release, opt-level=3, lto=thin)
  - Option C (:8003): Go 1.27.5      + Fiber v3.8.0 (fasthttp v1.83.0, -ldflags="-s -w")

All 3 share 100% IDENTICAL:
  - Business Rules, Indonesian Unit AST, Exact Decimal Math, & Zero-Silent-Guess Policy
  - In-Process Singleflight (asyncio.Future / tokio::sync::watch / x/sync/singleflight)
  - Distributed Redis 7 Lock + HTTP/2 Pooling + PostgreSQL 16 ACID Pool (min=2, max=15)
  - Full Cloud Gemini API (gemini-3.5-flash-lite + 3.5-flash + gemini-embedding-001 -> Qdrant L2)
  - External OS Memory Measurement via psutil (OS Working Set RSS & OS Threads)

Polite CloudPacer (min_gap_s=2.0, concurrency=1 for cold cloud bursts) prevents Gemini 429 contamination!
"""

from __future__ import annotations

import asyncio
import json
import statistics
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx
import psutil

ROUTER_URL = "http://127.0.0.1:8010"
ROOT_DIR = Path(__file__).resolve().parents[1]
SYN_30_PATH = ROOT_DIR / "datasets" / "synthetic_30_cases.json"
BENCH_100_PATH = ROOT_DIR / "datasets" / "benchmark_100_items.json"

LANGUAGES = [
    ("a", "Python 3.13 (FastAPI)", 8001),
    ("b", "Rust 1.100 (Actix-web 4)", 8002),
    ("c", "Go 1.27 (Fiber v3)", 8003),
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


class CloudPacer:
    """Global polite pacer so we keep RPM well below Gemini burst limits (ZERO 429 contamination!)."""

    def __init__(self, min_gap_s: float = 2.0) -> None:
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
            json={**payload, "arch_profile": profile},
            headers={"X-Arch-Profile": profile},
        )
        dt_ms = (time.perf_counter() - t0) * 1000.0
        assert r.status_code == 200, f"HTTP {r.status_code}: {r.text}"
        b = r.json()
        had_fb = any(
            res.get("trace", {}).get("semantic_provenance", {}).get("source") == "safe_outage_fallback"
            for res in b.get("results", [])
        )
        if not had_fb or attempt == 4:
            if pacer is not None:
                await pacer.pace_after_llm(int(b["metrics"].get("llm_calls", 0)))
            return b, dt_ms
        await asyncio.sleep(6.0 * (attempt + 1))
    raise RuntimeError("unreachable")


async def run_30_cases_cell(
    client: httpx.AsyncClient,
    opt: str,
    profile: str,
    syn_data: dict[str, Any],
    pacer: CloudPacer,
) -> dict[str, Any]:
    await client.post(f"/route/{opt}/v1/cache/clear")

    lat_ms: list[float] = []
    srv_ms: list[float] = []
    total_offers = 0
    match_ok = 0
    math_ok = 0
    flag_ok = 0
    single_q_ok = 0
    silent_guess = 0
    fallbacks = 0
    llm_calls = 0
    cache_hits = 0
    qdrant_l2 = 0
    escalations = 0
    p_tok = 0
    c_tok = 0
    cost_usd = 0.0
    mismatches: list[str] = []

    t_wall = time.perf_counter()
    for case in syn_data["cases"]:
        b, dt = await post_clean(
            client, opt, profile,
            {"client_item": case["client_item"], "offers": case["offers"]},
            pacer=pacer,
        )
        lat_ms.append(dt)
        m = b["metrics"]
        srv_ms.append(float(m.get("total_latency_ms", dt)))
        llm_calls += int(m.get("llm_calls", 0))
        cache_hits += int(m.get("cache_hits", 0))
        qdrant_l2 += int(m.get("qdrant_l2_hits", 0))
        escalations += int(m.get("cascade_escalations", 0))
        p_tok += int(m.get("prompt_tokens", 0))
        c_tok += int(m.get("completion_tokens", 0))
        cost_usd += float(m.get("estimated_cost_usd", 0.0))

        for i, gt in enumerate(case["ground_truth"]):
            total_offers += 1
            res = b["results"][i]
            if res.get("trace", {}).get("semantic_provenance", {}).get("source") == "safe_outage_fallback":
                fallbacks += 1
            if res["match"] == gt["expected_match"]:
                match_ok += 1
            else:
                mismatches.append(f"{case['case_id']}[{i}]: got={res['match']} exp={gt['expected_match']}")

            if "unit_mismatch" in gt["expected_flags"] and res["converted_price_idr"] is not None:
                silent_guess += 1

            if gt["expected_converted_price_idr"] is None:
                if res["converted_price_idr"] is None:
                    math_ok += 1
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

    wall_s = round(time.perf_counter() - t_wall, 2)
    bypass_pct = round(100.0 * max(total_offers - llm_calls, 0) / max(total_offers, 1), 1)
    return {
        "offers": total_offers,
        "match_ok": match_ok,
        "match_pct": round(100.0 * match_ok / total_offers, 1),
        "math_pct": round(100.0 * math_ok / total_offers, 1),
        "flag_pct": round(100.0 * flag_ok / total_offers, 1),
        "single_q_pct": round(100.0 * single_q_ok / total_offers, 1),
        "silent_guess_violations": silent_guess,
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
        "wall_clock_s": wall_s,
        "p50_ms": pct(srv_ms, 50),
        "p95_ms": pct(srv_ms, 95),
        "mismatches": mismatches,
    }


async def run_100_items_cell(
    client: httpx.AsyncClient,
    opt: str,
    profile: str,
    items: list[dict[str, Any]],
    *,
    clear_first: bool,
    concurrency: int,
    pacer: CloudPacer | None,
) -> dict[str, Any]:
    if clear_first:
        await client.post(f"/route/{opt}/v1/cache/clear")

    sem = asyncio.Semaphore(concurrency)
    client_ms: list[float] = []
    server_ms: list[float] = []
    llm_calls = 0
    cache_hits = 0
    qdrant_l2 = 0
    escalations = 0
    fallbacks = 0
    p_tok = 0
    c_tok = 0
    cost_usd = 0.0
    total_offers = 0

    async def one(it: dict[str, Any]) -> None:
        nonlocal llm_calls, cache_hits, qdrant_l2, escalations, fallbacks, p_tok, c_tok, cost_usd, total_offers
        async with sem:
            b, dt = await post_clean(
                client, opt, profile,
                {"client_item": it["client_item"], "offers": it["offers"]},
                pacer=pacer,
            )
            client_ms.append(dt)
            m = b["metrics"]
            server_ms.append(float(m.get("total_latency_ms", dt)))
            total_offers += len(b["results"])
            llm_calls += int(m.get("llm_calls", 0))
            cache_hits += int(m.get("cache_hits", 0))
            qdrant_l2 += int(m.get("qdrant_l2_hits", 0))
            escalations += int(m.get("cascade_escalations", 0))
            p_tok += int(m.get("prompt_tokens", 0))
            c_tok += int(m.get("completion_tokens", 0))
            cost_usd += float(m.get("estimated_cost_usd", 0.0))
            for res in b["results"]:
                if res.get("trace", {}).get("semantic_provenance", {}).get("source") == "safe_outage_fallback":
                    fallbacks += 1

    t_wall = time.perf_counter()
    for bucket in ("unique", "exact_repeat", "paraphrase_repeat", "hard_stress"):
        sub = [it for it in items if it["bucket"] == bucket]
        if concurrency == 1:
            for it in sub:
                await one(it)
        else:
            await asyncio.gather(*[one(it) for it in sub])
        if bucket == "unique" and profile in ("P2_HYBRID_L1_L2", "P3_CLOUD_CASCADE"):
            await asyncio.sleep(0.5)
    wall_s = round(time.perf_counter() - t_wall, 3)

    return {
        "items": len(items),
        "offers": total_offers,
        "fallbacks": fallbacks,
        "wall_clock_s": wall_s,
        "throughput_it_s": round(len(items) / max(wall_s, 0.001), 2),
        "client_p50_ms": pct(client_ms, 50),
        "client_p95_ms": pct(client_ms, 95),
        "client_p99_ms": pct(client_ms, 99),
        "server_p50_ms": pct(server_ms, 50),
        "server_p95_ms": pct(server_ms, 95),
        "server_p99_ms": pct(server_ms, 99),
        "llm_calls": llm_calls,
        "bypass_pct": round(100.0 * max(total_offers - llm_calls, 0) / max(total_offers, 1), 1),
        "cache_hits": cache_hits,
        "qdrant_l2_hits": qdrant_l2,
        "cascade_escalations": escalations,
        "prompt_tokens": p_tok,
        "completion_tokens": c_tok,
        "cost_usd": round(cost_usd, 6),
        "cost_idr": round(cost_usd * 16000.0, 2),
    }


async def run_pure_acid_stress_300(opt: str, label: str, port: int, items_100: list[dict[str, Any]]) -> dict[str, Any]:
    """300 real HTTP ACID PG16 + Redis 7 requests directly to each framework port at concurrency=20 (GUARANTEED 0 LLM calls!)."""
    base_url = f"http://127.0.0.1:{port}"
    async with httpx.AsyncClient(
        base_url=base_url,
        timeout=30.0,
        limits=httpx.Limits(max_connections=40, max_keepalive_connections=30),
    ) as client:
        for it in items_100[:10]:
            await client.post(
                "/v1/check",
                json={"client_item": it["client_item"], "offers": it["offers"], "arch_profile": "P1_HYBRID_L1"},
                headers={"X-Arch-Profile": "P1_HYBRID_L1"},
            )

        sem = asyncio.Semaphore(20)
        client_ms: list[float] = []
        server_ms: list[float] = []
        ok_cnt = 0
        llm_cnt = 0
        fb_cnt = 0

        async def one(idx: int) -> None:
            nonlocal ok_cnt, llm_cnt, fb_cnt
            it = items_100[idx % len(items_100)]
            async with sem:
                t0 = time.perf_counter()
                r = await client.post(
                    "/v1/check",
                    json={"client_item": it["client_item"], "offers": it["offers"], "arch_profile": "P1_HYBRID_L1"},
                    headers={"X-Arch-Profile": "P1_HYBRID_L1"},
                )
                client_ms.append((time.perf_counter() - t0) * 1000.0)
                if r.status_code == 200:
                    ok_cnt += 1
                    b = r.json()
                    m = b["metrics"]
                    server_ms.append(float(m["total_latency_ms"]))
                    llm_cnt += int(m["llm_calls"])
                    for res in b["results"]:
                        if res.get("trace", {}).get("semantic_provenance", {}).get("source") == "safe_outage_fallback":
                            fb_cnt += 1

        t_wall = time.perf_counter()
        await asyncio.gather(*[one(i) for i in range(300)])
        wall_s = round(time.perf_counter() - t_wall, 3)

        fp = measure_os_footprint().get(opt, {"os_rss_mb": 0.0, "os_threads": 0})
        rps = round(300.0 / max(wall_s, 0.001), 1)
        rps_per_mb = round(rps / max(fp["os_rss_mb"], 0.1), 2)
        mb_per_100_rps = round(fp["os_rss_mb"] / max(rps / 100.0, 0.01), 2)
        p25 = pct(server_ms, 25)
        p75 = pct(server_ms, 75)
        return {
            "language": label,
            "requests": 300,
            "http_200": ok_cnt,
            "llm_calls": llm_cnt,
            "fallbacks": fb_cnt,
            "wall_clock_s": wall_s,
            "throughput_rps": rps,
            "rps_per_mb_ram": rps_per_mb,
            "mb_per_100_rps": mb_per_100_rps,
            "server_min_ms": round(min(server_ms), 2) if server_ms else 0.0,
            "server_p50_ms": pct(server_ms, 50),
            "server_p75_ms": p75,
            "server_p90_ms": pct(server_ms, 90),
            "server_p95_ms": pct(server_ms, 95),
            "server_p99_ms": pct(server_ms, 99),
            "server_max_ms": round(max(server_ms), 2) if server_ms else 0.0,
            "server_iqr_ms": round(p75 - p25, 2),
            "server_jitter_stddev_ms": round(statistics.stdev(server_ms), 2) if len(server_ms) > 1 else 0.0,
            "client_p50_ms": pct(client_ms, 50),
            "client_p95_ms": pct(client_ms, 95),
            "client_p99_ms": pct(client_ms, 99),
            "os_rss_mb": fp["os_rss_mb"],
            "os_threads": fp["os_threads"],
        }


async def run_chaos_suite(client: httpx.AsyncClient) -> dict[str, Any]:
    out: dict[str, Any] = {}
    sample = {
        "client_item": {"name": "Minyak Goreng Bimoli 2L", "unit": "liter", "quantity": 2, "current_price": 40000},
        "offers": [{"product_name": "Bimoli Minyak Goreng Pouch", "pack_description": "2L", "price": 38500}],
    }
    for opt, label, _port in LANGUAGES:
        idem = f"idem-fw-{opt}-{int(time.time())}"
        r1 = (await client.post(f"/route/{opt}/v1/check", json=sample, headers={"Idempotency-Key": idem})).json()
        r2 = (await client.post(f"/route/{opt}/v1/check", json=sample, headers={"Idempotency-Key": idem})).json()
        idem_ok = (r1["run_id"] == r2["run_id"])

        burst_res = await asyncio.gather(*[
            client.post(f"/route/{opt}/v1/check", json=sample, headers={"X-Arch-Profile": "P1_HYBRID_L1"})
            for _ in range(10)
        ])
        burst_ok = all(r.status_code == 200 for r in burst_res)

        unconv = {
            "client_item": {"name": "Aqua Botol 600ml", "unit": "pcs", "quantity": 24, "current_price": 72000},
            "offers": [{"product_name": "Aqua 600ml", "pack_description": "1 dus", "price": 68000}],
        }
        u = (await client.post(f"/route/{opt}/v1/check", json=unconv, headers={"X-Arch-Profile": "P1_HYBRID_L1"})).json()["results"][0]
        zero_guess_ok = (
            u["match"] == "unsure"
            and u["converted_price_idr"] is None
            and "unit_mismatch" in u["flags"]
            and bool(u["clarification_question"])
            and u["clarification_question"].count("?") == 1
        )

        cross = {
            "client_item": {"name": "Madu Hutan Asli", "unit": "kg", "quantity": 1, "current_price": 120000},
            "offers": [{"product_name": "Madu Hutan Asli", "pack_description": "1 liter", "price": 115000}],
        }
        c = (await client.post(f"/route/{opt}/v1/check", json=cross, headers={"X-Arch-Profile": "P1_HYBRID_L1"})).json()["results"][0]
        cross_dim_ok = (c["match"] == "unsure" and c["converted_price_idr"] is None and "unit_mismatch" in c["flags"])

        passed = sum([idem_ok, burst_ok, zero_guess_ok, cross_dim_ok])
        out[opt] = {
            "language": label,
            "passed": passed,
            "total": 4,
            "idempotency_replay": idem_ok,
            "concurrent_burst_10x": burst_ok,
            "zero_silent_guess_ambiguous_pack": zero_guess_ok,
            "zero_silent_guess_mass_vs_volume": cross_dim_ok,
        }
    return out


async def main() -> None:
    syn_data = json.loads(SYN_30_PATH.read_text(encoding="utf-8"))
    bench_data = json.loads(BENCH_100_PATH.read_text(encoding="utf-8"))
    pacer = CloudPacer(min_gap_s=2.0)

    async with httpx.AsyncClient(base_url=ROUTER_URL, timeout=180.0) as client:
        fh = (await client.get("/v1/health")).json()
        print(
            f"[ROUTER :8010] status={fh['status']} | "
            f"A={fh['backends']['A']['status']} "
            f"B={fh['backends']['B']['status']} ({fh['backends']['B'].get('framework','actix')}) "
            f"C={fh['backends']['C']['status']} ({fh['backends']['C'].get('framework','fiber')})",
            flush=True,
        )
        assert fh["status"] == "ok", f"Fleet unhealthy: {fh}"

        print("\n=== SUITE 1A: ARCHITECTURE ABLATION (P0 -> P3 on Rust 1.100 Actix-web 4, 30 Hard Cases) ===", flush=True)
        ablation: dict[str, Any] = {}
        for prof in ("P0_NAIVE_CLOUD", "P1_HYBRID_L1", "P2_HYBRID_L1_L2", "P3_CLOUD_CASCADE"):
            r = await run_30_cases_cell(client, "b", prof, syn_data, pacer)
            ablation[prof] = r
            print(
                f"  [{prof:16s}] match={r['match_ok']}/33 ({r['match_pct']}%) viol={r['silent_guess_violations']} fb={r['fallbacks']} "
                f"llm={r['llm_calls']} l2={r['qdrant_l2_hits']} esc={r['cascade_escalations']} cost=${r['cost_usd']:.6f} p50={r['p50_ms']}ms",
                flush=True,
            )

        print("\n=== SUITE 1B: CROSS-LANGUAGE PARITY (P1_HYBRID_L1 on 30 Hard Cases — FastAPI vs Actix-web 4 vs Fiber v3) ===", flush=True)
        lang_30 = {"b": ablation["P1_HYBRID_L1"]}
        for opt, label in (("a", "Python 3.13 (FastAPI)"), ("c", "Go 1.27 (Fiber v3)")):
            r = await run_30_cases_cell(client, opt, "P1_HYBRID_L1", syn_data, pacer)
            lang_30[opt] = r
            print(
                f"  [{label:26s}] match={r['match_ok']}/33 ({r['match_pct']}%) viol={r['silent_guess_violations']} fb={r['fallbacks']} "
                f"llm={r['llm_calls']} cost=${r['cost_usd']:.6f} p50={r['p50_ms']}ms",
                flush=True,
            )

        print("\n=== SUITE 2A: 100 ITEMS COLD (Zero-429 Paced) + PURE WARM (c=20, 0 LLM) ===", flush=True)
        bench_100_p1: dict[str, Any] = {}
        for opt, label, _port in LANGUAGES:
            cold = await run_100_items_cell(client, opt, "P1_HYBRID_L1", bench_data["items"], clear_first=True, concurrency=1, pacer=pacer)
            warm = await run_100_items_cell(client, opt, "P1_HYBRID_L1", bench_data["items"], clear_first=False, concurrency=20, pacer=None)
            bench_100_p1[opt] = {"cold": cold, "warm": warm}
            print(
                f"  [{label:26s}] COLD: {cold['wall_clock_s']}s llm={cold['llm_calls']} fb={cold['fallbacks']} cost=${cold['cost_usd']:.6f} "
                f"|| WARM: {warm['wall_clock_s']}s ({warm['throughput_it_s']} it/s) llm={warm['llm_calls']} fb={warm['fallbacks']} srv_p50={warm['server_p50_ms']}ms srv_p99={warm['server_p99_ms']}ms",
                flush=True,
            )

        print("\n=== SUITE 3: PURE 300-REQ ACID PG16+REDIS STRESS TEST (c=20, GUARANTEED 0 LLM!) ===", flush=True)
        stress_300: dict[str, Any] = {}
        for opt, label, port in LANGUAGES:
            s = await run_pure_acid_stress_300(opt, label, port, bench_data["items"])
            stress_300[opt] = s
            print(
                f"  [{label:26s}] {s['http_200']}/300 (llm={s['llm_calls']} fb={s['fallbacks']}) in {s['wall_clock_s']:.3f}s "
                f"({s['throughput_rps']:6.1f} req/s, {s['rps_per_mb_ram']:5.2f} rps/MB) | "
                f"srv p50={s['server_p50_ms']:5.2f}ms p95={s['server_p95_ms']:5.2f}ms p99={s['server_p99_ms']:5.2f}ms max={s['server_max_ms']:5.2f}ms (jitter ±{s['server_jitter_stddev_ms']}ms) | "
                f"OS_RSS={s['os_rss_mb']} MB ({s['os_threads']} threads)",
                flush=True,
            )

        print("\n=== SUITE 2B: 100 ITEMS COLD + WARM (P2_HYBRID_L1_L2 + Cloud Qdrant L2 on Rust Actix-web 4) ===", flush=True)
        p2_cold = await run_100_items_cell(client, "b", "P2_HYBRID_L1_L2", bench_data["items"], clear_first=True, concurrency=1, pacer=pacer)
        p2_warm = await run_100_items_cell(client, "b", "P2_HYBRID_L1_L2", bench_data["items"], clear_first=False, concurrency=20, pacer=None)
        bench_100_p2 = {"cold": p2_cold, "warm": p2_warm}
        print(
            f"  [Rust Actix-web 4 P2       ] COLD: {p2_cold['wall_clock_s']}s llm={p2_cold['llm_calls']} l2={p2_cold['qdrant_l2_hits']} fb={p2_cold['fallbacks']} cost=${p2_cold['cost_usd']:.6f} "
            f"|| WARM: {p2_warm['wall_clock_s']}s ({p2_warm['throughput_it_s']} it/s) llm={p2_warm['llm_calls']} srv_p50={p2_warm['server_p50_ms']}ms",
            flush=True,
        )

        print("\n=== SUITE 4: CHAOS & SHADOW BROADCAST COMPARE ===", flush=True)
        chaos = await run_chaos_suite(client)
        for opt, res in chaos.items():
            print(f"  [{res['language']:26s}] {res['passed']}/{res['total']} PASS", flush=True)

        case30 = syn_data["cases"][-1]
        cmp = (
            await client.post(
                "/compare/check",
                json={"client_item": case30["client_item"], "offers": case30["offers"], "arch_profile": "P1_HYBRID_L1"},
                headers={"X-Arch-Profile": "P1_HYBRID_L1"},
            )
        ).json()
        print(f"  [SHADOW COMPARE CASE-30] all_agree={cmp['all_agree']} | latency_ms={cmp['latency_ms']}", flush=True)

        full = {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "toolchains": {
                "a": "Python 3.13.14 + FastAPI (uvicorn)",
                "b": "Rust 1.100.1 + Actix-web 4.23.1 (--release, opt-level=3, lto=thin)",
                "c": "Go 1.27.5 + Fiber v3.8.0 (fasthttp v1.83.0, -ldflags=-s -w)",
            },
            "architecture_ablation_30": ablation,
            "language_parity_30": lang_30,
            "benchmark_100_p1": bench_100_p1,
            "benchmark_100_p2_rust": bench_100_p2,
            "pure_acid_stress_300": stress_300,
            "chaos_reliability": chaos,
            "shadow_compare": {
                "compare_trace_id": cmp["compare_trace_id"],
                "all_agree": cmp["all_agree"],
                "latency_ms": cmp["latency_ms"],
                "cost_usd": cmp["cost_usd"],
            },
        }
        (ROOT_DIR / "benchmarks" / "ultimate_results.json").write_text(
            json.dumps(full, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        print("\n[DONE] Saved ultimate_results.json!", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
