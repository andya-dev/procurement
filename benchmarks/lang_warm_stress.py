"""
Pure Apples-to-Apples Language Benchmark (Python :8001 vs Rust :8002 vs Go :8003)
================================================================================
Executes 200 requests (concurrency=20) hitting REAL:
  - Indonesian Unit & Compound Pack Parser + Exact Decimal Math + Policy Engine
  - Real Redis 7 L1 Cache lookup + Real PostgreSQL 16 ACID Transaction (price_check_runs + offer_decision_traces)
  - Zero external cloud network variance -> isolates PURE Python vs Rust vs Go server performance & RAM!
"""

from __future__ import annotations

import asyncio
import json
import statistics
import time
from pathlib import Path
import httpx

ROUTER_URL = "http://127.0.0.1:8010"
ROOT_DIR = Path(__file__).resolve().parents[1]

# 10 realistic deterministic/cached items repeated 20x = 200 live ACID HTTP requests per language
SAMPLE_PAYLOADS = [
    {"client_item": {"name": "Oatside Barista Blend", "unit": "1 L", "quantity": 60, "current_price": 39000},
     "offers": [{"product_name": "Oatside Barista Blend Oat Milk", "pack_description": "1L tetrapak", "price": 34320}]},
    {"client_item": {"name": "Kecap Manis Bango", "unit": "600 ml", "quantity": 12, "current_price": 28000},
     "offers": [{"product_name": "Kecap Asin Bango", "pack_description": "600 ml botol", "price": 25000}]},
    {"client_item": {"name": "Sendok Makan Stainless 18/10", "unit": "1 pcs", "quantity": 100, "current_price": 9500},
     "offers": [{"product_name": "Sendok Makan Stainless Steel 18/10", "pack_description": "2 lusin (24 pcs)", "price": 216000}]},
    {"client_item": {"name": "Susu UHT Full Cream Greenfields", "unit": "1 L", "quantity": 24, "current_price": 21000},
     "offers": [{"product_name": "Greenfields UHT Full Cream", "pack_description": "1 dus", "price": 240000}]},
    {"client_item": {"name": "Minyak Goreng Tropical", "unit": "1 L", "quantity": 20, "current_price": 18500},
     "offers": [{"product_name": "Minyak Goreng Tropical", "pack_description": "jerigen 18 kg", "price": 315000}]},
    {"client_item": {"name": "Oatside Barista Blend", "unit": "1 L", "quantity": 36, "current_price": 38000},
     "offers": [{"product_name": "Oatside Barista Blend", "pack_description": "1 L", "price": 456000}]},
    {"client_item": {"name": "Paper Cup Hot 12oz Double Wall", "unit": "1 pcs", "quantity": 1000, "current_price": 850},
     "offers": [{"product_name": "Paper Cup Hot 8oz Double Wall", "pack_description": "pack 50 pcs", "price": 32500}]},
    {"client_item": {"name": "Kecap Manis Bango", "unit": "600 ml", "quantity": 12, "current_price": 27000},
     "offers": [{"product_name": "Kecap Manis ABC", "pack_description": "pouch 520ml", "price": 21840}]},
    {"client_item": {"name": "Dada Ayam Fillet Boneless", "unit": "1 kg", "quantity": 25, "current_price": 58000},
     "offers": [{"product_name": "Ayam Broiler Karkas Utuh", "pack_description": "1 kg", "price": 36000}]},
    {"client_item": {"name": "Saus Tiram Lee Kum Kee Panda", "unit": "510 g", "quantity": 12, "current_price": 42000},
     "offers": [
         {"product_name": "LKK Panda Oyster Sauce", "pack_description": "botol 510gr", "price": 39500},
         {"product_name": "Lee Kum Kee Panda Saus Tiram", "pack_description": "jerigen 2,27 kg", "price": 165000},
         {"product_name": "Saori Saus Tiram", "pack_description": "botol 500gr", "price": 34000},
         {"product_name": "Lee Kum Kee Panda Saus Tiram", "pack_description": "1 karton", "price": 450000},
     ]},
]

DIRECT_URLS = [
    ("a", "Python (FastAPI :8001)", "http://127.0.0.1:8001"),
    ("b", "Rust (Axum :8002)", "http://127.0.0.1:8002"),
    ("c", "Go (net/http :8003)", "http://127.0.0.1:8003"),
]


def pct(vals: list[float], p: float) -> float:
    sv = sorted(vals)
    k = (len(sv) - 1) * (p / 100.0)
    f = int(k)
    c = min(f + 1, len(sv) - 1)
    return round(sv[f] + (sv[c] - sv[f]) * (k - f), 2)


async def bench_direct(opt: str, label: str, base_url: str, n_reqs: int = 200, concurrency: int = 20) -> dict:
    async with httpx.AsyncClient(base_url=base_url, timeout=30.0, limits=httpx.Limits(max_connections=40)) as client:
        # Warmup 5 reqs
        for p in SAMPLE_PAYLOADS[:5]:
            await client.post("/v1/check", json={**p, "arch_profile": "P1_HYBRID_L1"}, headers={"X-Arch-Profile": "P1_HYBRID_L1"})

        sem = asyncio.Semaphore(concurrency)
        lat_ms: list[float] = []
        server_ms: list[float] = []
        ok_cnt = 0

        async def one(idx: int) -> None:
            nonlocal ok_cnt
            payload = SAMPLE_PAYLOADS[idx % len(SAMPLE_PAYLOADS)]
            async with sem:
                t0 = time.perf_counter()
                r = await client.post("/v1/check", json={**payload, "arch_profile": "P1_HYBRID_L1"}, headers={"X-Arch-Profile": "P1_HYBRID_L1"})
                lat_ms.append((time.perf_counter() - t0) * 1000.0)
                if r.status_code == 200:
                    ok_cnt += 1
                    server_ms.append(float(r.json()["metrics"]["total_latency_ms"]))

        t_wall = time.perf_counter()
        await asyncio.gather(*[one(i) for i in range(n_reqs)])
        wall_s = round(time.perf_counter() - t_wall, 3)

        h = (await client.get("/v1/health")).json()
        res = {
            "language": label,
            "requests": n_reqs,
            "http_200": ok_cnt,
            "wall_clock_s": wall_s,
            "throughput_rps": round(n_reqs / max(wall_s, 0.001), 1),
            "client_p50_ms": pct(lat_ms, 50),
            "client_p95_ms": pct(lat_ms, 95),
            "client_p99_ms": pct(lat_ms, 99),
            "server_p50_ms": pct(server_ms, 50),
            "server_p95_ms": pct(server_ms, 95),
            "server_p99_ms": pct(server_ms, 99),
            "rss_memory_mb": h.get("rss_memory_mb", 0.0),
        }
        print(
            f"[{label:22s}] {n_reqs} ACID reqs in {wall_s:.3f}s ({res['throughput_rps']:6.1f} req/s) | "
            f"server p50={res['server_p50_ms']:5.2f}ms p95={res['server_p95_ms']:5.2f}ms p99={res['server_p99_ms']:5.2f}ms | "
            f"RSS={res['rss_memory_mb']} MB",
            flush=True,
        )
        return res


async def main() -> None:
    print("=== PURE APPLES-TO-APPLES LANGUAGE STRESS BENCHMARK (200 REAL ACID PG+REDIS REQS, CONCURRENCY=20) ===")
    out = {}
    for opt, label, url in DIRECT_URLS:
        out[opt] = await bench_direct(opt, label, url, n_reqs=200, concurrency=20)
    (ROOT_DIR / "benchmark" / "lang_stress_results.json").write_text(json.dumps(out, indent=2), encoding="utf-8")


if __name__ == "__main__":
    asyncio.run(main())
