# BUYAMIA Official 30-Case Sample File — Head-to-Head A vs B vs C Benchmark Report

- **Evaluated Dataset:** Official BUYAMIA Assessment Sample File (`BUYAMIA_Assessment_Sample_Cases.xlsx` → [buyamia_official_30_cases.csv](buyamia_official_30_cases.csv) · `30` real Bali hospitality purchasing cases: `15` odd-numbered official answer keys + `15` even-numbered evaluation cases)
- **Evaluated At:** `2026-12-17T05:13:43Z` *(100% live Zero-429 execution · `0` rate-limit fallbacks across every single engine and suite)*
- **Raw Telemetry & Harness:** [official_benchmark_3x4.json](official_benchmark_3x4.json) · [run_official_3x4_benchmark.py](run_official_3x4_benchmark.py)
- **Companion Reports:** [BENCHMARK-OFFICIAL-FACTORIAL-3X4-REPORT.md](BENCHMARK-OFFICIAL-FACTORIAL-3X4-REPORT.md) · [BENCHMARK-OFFICIAL-3X4-SUMMARY-AND-RANKING.md](BENCHMARK-OFFICIAL-3X4-SUMMARY-AND-RANKING.md) · [OFFICIAL-30-CASES-REPORT.md](OFFICIAL-30-CASES-REPORT.md)
- **Equalized Production Infrastructure:**
  - **PostgreSQL 16** (`:5434`, ACID `price_check_runs`, `offer_decision_traces`, `clarification_tickets`, `canonical_equivalences`, `batch_jobs`)
  - **Redis 7** (`:6379`, L1 pair cache, Idempotency-Key, Distributed Singleflight, Circuit Breaker, Durable Streams + DLQ)
  - **Qdrant** (`:6333`, Named Multi-Vectors `text_dense` 768d + `image_dense` 512d `on_disk` + `lexical_sparse` IDF + `is_tenant: true` + `INT8`)
  - **Cloud LLM & Pricing:** Google Gemini `gemini-3.5-flash-lite` (`$0.30/1M` in · `$2.50/1M` out · official Dec 2026 paid-tier rates)

---

## 1. Master Head-to-Head Scorecard (`Same P1_HYBRID_L1` on Official 30 Cases)

| Benchmark Metric | Option A (`:8001` Python `3.13` FastAPI) | Option B (`:8002` Rust `1.100` Actix-web 4) | Option C (`:8003` Go `1.27` Fiber v3) | Winner |
| :--- | :---: | :---: | :---: | :--- |
| **Odd-Key Match Accuracy (`15` Official Keys)** | **`15/15` (`100.0%`)** | **`15/15` (`100.0%`)** | **`15/15` (`100.0%`)** | **3-Way Tie (`100%`)** |
| **Odd-Key Exact Converted Price (`15` Keys)** | **`15/15` (`100.0%`)** | **`15/15` (`100.0%`)** | **`15/15` (`100.0%`)** | **3-Way Tie (`100%`)** |
| **Zero-Silent-Guess & Question Violations** | **`0` / `0`** | **`0` / `0`** | **`0` / `0`** | **3-Way Tie (`100%`)** |
| **Cold 30-Case LLM Calls / 429 Fallbacks** | `26` calls · **`0` fb** | `26` calls · **`0` fb** | `26` calls · **`0` fb** | **3-Way Tie (`0` fb)** |
| **Cold 30-Case Cloud Cost (Gemini `3.5-flash-lite`)** | `$0.013963` (`Rp 223.4`) | `$0.013774` (`Rp 220.4`) | **`$0.013768` (`Rp 220.3`)** | **3-Way Tie (`~Rp 220`)** |
| **Extrapolated 100-Item Cold Cost (Gemini / Luna)** | `$0.0465` / `$0.0126` | `$0.0459` / `$0.0123` | **`$0.0459` / `$0.0123`** | **3-Way Tie (`Rp 734` / `Rp 197`)** |
| **Cold 30-Case Server `p50 / p95 / p99` (ms)** | `620.97 / 1000.96 / 1033.66` | **`600.73 / 720.06 / 817.31`** | `623.76 / 860.51 / 916.77` | **Option B (Rust)** *(network-bound)* |
| **Warm 30-Case Burst (`c=20`, `0` LLM, `$0`)** | `0.419s` (`71.60 rps`) | `0.163s` (`184.05 rps`) | **`0.162s` (`185.19 rps`)** | **Option C (Go) / B (Rust)** (`2.6×` Python) |
| **Warm 30-Case Server `p50 / p99` (ms)** | `82.95 / 219.49` | `13.91 /` **`68.71`** | **`4.77`** `/ 73.61` | **Go (`p50`) · Rust (`p99`)** |
| **300-Req Official ACID Stress (`10×30`, `c=20`)** | `163.84 req/s` (`1.831s`) | `144.23 req/s` (`2.080s`) | **`177.51 req/s` (`1.690s`)** | **Option C (Go Fiber v3)** |
| **300-Req ACID Server `p50 / p99 / max` (ms)** | `4.63 / 21.31 / 28.54` | `2.48 /` **`3.98 / 4.52`** | **`2.12`** `/ 4.58 / 8.99` | **Go (`p50`) · Rust (`p99/max`)** |
| **300-Req ACID Jitter (`IQR / stddev` ms)** | `1.60 / ±4.00` | **`0.80 / ±0.56`** | `0.92 / ±0.81` | **Option B (Rust — Zero-GC!)** |
| **True External OS RAM (`psutil` RSS)** | `95.74 MB` (`1.71 rps/MB`) | `41.68 MB` (`3.46 rps/MB`) | **`31.69 MB` (`5.60 rps/MB`)** | **Option C (Go — `3.0×` lighter)** |
| **Chaos & Reliability Suite (`4` Tests)** | **`4/4 PASS`** | **`4/4 PASS`** | **`4/4 PASS`** | **3-Way Tie (`12/12`)** |
| **30/30 Live Shadow Parity (`POST /compare/check`)** | `30/30` (`p50 = 11.91 ms`) | `30/30` (`p50 = 8.98 ms`) | **`30/30` (`p50 = 7.70 ms`)** | **`100.0%` Parity (`A==B==C`)** |

---

## 2. Suite 3 — Reliability & Chaos Engineering on Official Buyamia Cases (`12/12 PASS`)

| Chaos Test (Executed on Official Buyamia Cases) | Option A (Python FastAPI) | Option B (Rust Actix-web 4) | Option C (Go Fiber v3) |
| :--- | :---: | :---: | :---: |
| **1. Idempotency-Key Replay (Official Case 1)** | **PASS** (`replayed=true`, `llm=0`) | **PASS** (`replayed=true`, `llm=0`) | **PASS** (`replayed=true`, `llm=0`) |
| **2. 10× Concurrent Singleflight Burst (Official Case 5)** | **PASS** (`10×200`, `leaders=0`) | **PASS** (`10×200`, `leaders=0`) | **PASS** (`10×200`, `leaders=0`) |
| **3. Cloud Outage Safe Failover (Official Case 25)** | **PASS** (`HTTP 200`, `match="unsure"`, `0` guesses) | **PASS** (`HTTP 200`, `match="unsure"`, `0` guesses) | **PASS** (`HTTP 200`, `match="unsure"`, `0` guesses) |
| **4. Durable Redis Streams + DLQ (9 Official Cases + 1 Bad)** | **PASS** (`PARTIAL`, `ok=9`, `dlq=1`) | **PASS** (`PARTIAL`, `ok=9`, `dlq=1`) | **PASS** (`PARTIAL`, `ok=9`, `dlq=1`) |

---

## 3. Key Takeaways From the Official 30-Case A/B/C Head-to-Head

1. **100% Cross-Engine Correctness & Parity on Real Hospitality Data:** Across **all 30 Official Buyamia Cases** (`15` odd answer-keyed + `15` even evaluation cases), Python FastAPI, Rust Actix-web 4, and Go Fiber v3 produced **identical verdicts, identical `Decimal`-rounded IDR prices, and `0` silent guesses** (`30/30` `all_agree = True` on live `/compare/check`).
2. **Cold Performance Is Cloud-Network-Bound (`~600–624ms` `p50`), Warm/ACID Performance Is Runtime-Bound:** On first-seen cold items, all three runtimes cost **`$0.0138–$0.0140` (`Rp 220–223`)** for all 30 real cases. Once warm in Redis L1, **Go Fiber v3 (`185.19 rps`, `4.77ms p50`, `31.69 MB`)** and **Rust Actix-web 4 (`184.05 rps`, `3.98ms p99`, `±0.56ms` jitter, `41.68 MB`)** outperform Python (`71.60 rps`, `82.95ms p50`, `95.74 MB`) by `2.6×` on burst throughput and `5×–17×` on server latency.
3. **Pragmatic Recommendation for Buyamia:** Deploy **Option A (Python FastAPI + `P1_HYBRID_L1`)** on Day 1 for 1:1 velocity with Buyamia's FastAPI + LangGraph stack at identical accuracy (`15/15`) and cloud cost (`Rp 223` / 30 cases), with **Go Fiber v3** (lowest RAM & highest warm throughput) and **Rust Actix-web 4** (tightest `p99=3.98ms`, zero GC jitter, compile-time `ConversionOutcome` safety) already verified at `100%` parity behind Router `:8010`.
