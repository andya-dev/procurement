# BUYAMIA Ultimate Controlled Benchmark — 100% Apples-to-Apples Frameworks (3 Languages × 4 Cloud-Native Architectures)

> **Official Buyamia 30-Case Sample File 3×4 Report:** This report covers our synthetic 30-case + 100-item hospitality catalog stress benchmark. For the **live Zero-429 3×4 Factorial Benchmark executed on Buyamia's actual Official 30-Case Excel File (`15/15` odd keys across all 3 engines, `P0=14/15 → P1/P2/P3=15/15`, `30/30` live shadow parity, `10/10` Qdrant Multi-Vector L2 paraphrase hits)**, see **[BENCHMARK-OFFICIAL-FACTORIAL-3X4-REPORT.md](../../final-test/BENCHMARK-OFFICIAL-FACTORIAL-3X4-REPORT.md)** and **[BENCHMARK-OFFICIAL-3X4-SUMMARY-AND-RANKING.md](../../final-test/BENCHMARK-OFFICIAL-3X4-SUMMARY-AND-RANKING.md)**.

- **Generated At:** `2026-12-16T07:35:53.754812+00:00` *(Fresh 0-State Run — `canonical_equivalences`, Redis L1, and Qdrant L2 wiped clean before execution)*
- **100% Apples-to-Apples Bleeding-Edge Toolchains & Web Frameworks:**
  - **Option A (`:8001`):** **Python `3.13.14` + `FastAPI`** (`uvicorn`, Rust-backed `pydantic-core`, C `asyncpg`)
  - **Option B (`:8002`):** **Rust `1.100.1` + `Actix-web 4.23.1`** (`cargo build --release`, `opt-level=3`, `lto="thin"`, `codegen-units=1`, `12` native Actix workers, `sqlx`)
  - **Option C (`:8003`):** **Go `1.27.5` + `Fiber v3.8.0`** (`fasthttp v1.83.0`, `-ldflags="-s -w"`, `pgx/v5/pgxpool`)
- **100% Equalized Architecture & Hygiene:**
  - **Same Cloud AI Stack (ZERO Local Ollama · Official Dec 2026 Pricing):**
    - `gemini-3.5-flash-lite` (Tier-1, **`$0.30/1M` in · `$2.50/1M` out** incl. thinking tokens) · `gemini-3.5-flash` (Tier-2 Cascade, **`$1.50/1M` in · `$9.00/1M` out**) · `gemini-embedding-001` (768-dim Cloud Embeddings → Qdrant L2, **`$0.15/1M` tokens**) — source: https://ai.google.dev/gemini-api/docs/pricing
    - *Provider-Agnostic Cost Reference:* **OpenAI `GPT-6 Luna`** (`$0.10/1M` in · `$0.50/1M` out · `$0.01/1M` cached) + **`text-embedding-3-small`** (`$0.02/1M`) — source: https://openai.com/api/pricing/ (reduces measured token spend by **`-74.6%`** without changing architecture).
  - **Production Qdrant Multi-Vector & Multi-Tenant L2 Schema:** Named Multi-Vectors (`text_dense` 768d Cosine + `image_dense` 512d `on_disk` + `lexical_sparse` IDF), Filterable HNSW (`m=16, payload_m=16`), **INT8 Scalar Quantization**, and **`is_tenant: true`** payload index (`45/45` indexed points in Suite 2B).
  - **Same Concurrency & Coalescing:** All 3 implement **In-Process Singleflight** (`Python asyncio.Future` · `Rust tokio::sync::watch` · `Go x/sync/singleflight.Group`) + **Distributed Redis 7 Lock (`SET NX PX`)** + **HTTP/2 Keep-Alive Pooling** + **PostgreSQL 16 ACID Pool (`min=2, max=15`)** + **Circuit Breaker**.
  - **Same External OS Memory Metric:** True Windows Working Set **`OS_RSS`** & **`OS_Threads`** measured identically from outside all 3 processes via `psutil`.
  - **ABSOLUTE ZERO-429 HYGIENE:** **`0` rate-limit fallbacks (`fb=0`) across 100% of EVERY SINGLE CELL** — Suite 1A (`P0–P3`), Suite 1B (`FastAPI/Actix/Fiber`), Suite 2A Cold (300 items / 417 offers), Suite 2A Warm, Suite 2B (`P2` Cold+Warm), AND Suite 3 (`900` Pure ACID requests)!
- **Raw Telemetry:** [ultimate_results.json](../../benchmarks/ultimate_results.json)
- **Simple Visual Guide, Flowcharts & Big-O Sorted Rankings:** [BENCHMARK-3X4-SUMMARY-AND-RANKING.md](BENCHMARK-3X4-SUMMARY-AND-RANKING.md)

---

## 1. Executive Scorecard — At a Glance

| Benchmark Axis | Winner | Headline Measured Proof (`0` 429 Fallbacks Everywhere!) |
| :--- | :--- | :--- |
| **Best Architecture (Accuracy × Cost × Latency)** | **`P1_HYBRID_L1`** *(+ **`P2_HYBRID_L1_L2`** at multi-property / White-Label scale)* | **`33/33 (100.0%)`** accuracy · **`0`** silent guesses · **`-73.3%`** LLM calls (`30 → 8`) · **`-74.3%`** cost vs Naive `P0` · **`~1,255×`** faster `p50` (`2609.6ms → 2.08ms`) · `P2` (Qdrant Multi-Vector + `is_tenant` + INT8) cuts 100-item Cold cost an extra **`-17.5%`** (`$0.02427 → $0.02001`) via **`10`** bilingual paraphrase hits |
| **Highest Pure ACID Throughput (`300 reqs`, `c=20`, `0` LLM)** | **Rust `1.100` (`Actix-web 4`)** | **`264.3 req/s`** (`1.135s`) — **`+14.0%`** faster than Go Fiber v3 (`231.8 req/s`) and **`1.69×`** faster than Python FastAPI (`156.7 req/s`); also **#1** lowest Warm 100-item `p99` (`22.07 ms`) with compile-time Zero-Silent-Guess safety |
| **Lowest Tail Latency, Jitter & Best Memory Density (`rps/MB`)** | **Go `1.27` (`Fiber v3`)** · *close runner-up* **Rust `1.100` (`Actix-web 4`)** | Go Fiber: **`31.96 MB` RSS** (`7.25 rps/MB`, `p50=2.24ms`, `p99=7.19ms`, `max=7.60ms`, **#1** Warm 100-item `212.31 it/s`) · Rust Actix-web: **`39.32 MB` RSS** (`6.72 rps/MB`, `p50=2.39ms`, `p99=7.76ms`) — both **`~14×` lower server median latency** & **`2.4–3.0×` less RAM** than Python (`95.52 MB`, `p99=143.16ms`) |
| **Best Day-1 Buyamia Production Fit** | **Python `3.13` (`FastAPI` + `P1_HYBRID_L1`)** | Identical **`33/33 (100.0%)`** accuracy & Cold Cloud cost (`$0.02440/100` items ≈ `Rp 390` on Gemini `3.5-flash-lite`, or **`$0.00622` / `Rp 100` on `GPT-6 Luna`**), 1:1 native fit for Buyamia's FastAPI + LangGraph team, with **Rust Actix-web 4 & Go Fiber v3 drop-in services already built & parity-verified** behind Router `:8010` |

---

## 2. Axis 1 — Architecture Ablation Study (Framework Locked = Rust `1.100` `Actix-web 4 --release`, Varying `X-Arch-Profile` `P0 → P3`)

*30 Hard Hospitality Cases (33 Supplier Offers) — **`0` fallbacks** across all 4 profiles!*

| Arch Profile | Cost Big-O (Cold / Warm) | Match Accuracy | Math / Flags / Single-Q | Zero-Guess | LLM Calls | 0-Tok Bypass | Qdrant L2 | Prompt / Comp Tokens (Avg/Call) | Cost (USD / IDR) | Cost / 1k Offers | Server `p50 / p95` | 429 Fallbacks |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`P0_NAIVE_CLOUD`** | `O(N)` / `O(N)` | `31/33` (`93.9%`) | `97.0% / 100.0% / 93.9%` | `0 viol.` | `30` | `9.1%` | `0` | `19,084 / 3,371` (`636 / 112`) | `$0.014153` (`Rp 226.4`) | `$0.4289` (`Rp 6,862`) | `2609.63 / 4070.09 ms` | **`0`** |
| **`P1_HYBRID_L1`** | `O((1-α)U)` / `O(1)` | **`33/33` (`100.0%`)** | **`100.0% / 100.0% / 100.0%`** | **`0 viol.`** | **`8` (`-73.3%`)** | **`75.8%`** | `0` | `5,072 / 845` (`634 / 106`) | **`$0.003634` (`-74.3%`)** | **`$0.1101` (`Rp 1,762`)** | **`2.08 / 4386.89 ms`** | **`0`** |
| **`P2_HYBRID_L1_L2`** | `O(K)` / `O(1)` | **`33/33` (`100.0%`)** | **`100.0% / 100.0% / 100.0%`** | **`0 viol.`** | **`7` (`-76.7%`)** | **`78.8%`** | **`1`** | `4,410 / 713` (`630 / 102`) | **`$0.003127` (`-77.9%`)** | **`$0.0948` (`Rp 1,516`)** | **`1.83 / 5661.81 ms`** | **`0`** |
| **`P3_CLOUD_CASCADE`** | `O(K(1+p_e))` / `O(1)` | **`33/33` (`100.0%`)** | **`100.0% / 100.0% / 100.0%`** | **`0 viol.`** | `7` (`-76.7%`) | `78.8%` | `1` | `4,410 / 743` (`630 / 106`) | `$0.003202` (`Rp 51.2`) | `$0.0970` (`Rp 1,552`) | **`1.52 / 5505.78 ms`** | **`0`** |

### Cross-Framework Parity Verification on `P1_HYBRID_L1` (30 Hard Cases — `FastAPI` vs `Actix-web 4` vs `Fiber v3`)

| Language & Framework (`Same P1_HYBRID_L1`) | Match Accuracy | Math / Flags / Single-Q | Zero-Guess | LLM Calls | Prompt / Comp Tokens | Cloud Cost (USD / IDR) | Server `p50 / p95` | 429 Fallbacks |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Python `3.13` · `FastAPI` (`:8001`)** | **`33/33` (`100.0%`)** | `100.0% / 100.0% / 100.0%` | `0 viol.` | `8` | `5,104 / 845` | `$0.003644` (`Rp 58.3`) | `2.47 / 3253.96 ms` | **`0`** |
| **Rust `1.100` · `Actix-web 4` (`:8002`)** | **`33/33` (`100.0%`)** | `100.0% / 100.0% / 100.0%` | `0 viol.` | `8` | `5,072 / 845` | `$0.003634` (`Rp 58.1`) | `2.08 / 4386.89 ms` | **`0`** |
| **Go `1.27` · `Fiber v3` (`:8003`)** | **`33/33` (`100.0%`)** | `100.0% / 100.0% / 100.0%` | `0 viol.` | `8` | `5,040 / 844` | **`$0.003623` (`Rp 58.0`)** | **`1.62 / 4586.50 ms`** | **`0`** |

---

## 3. Axis 2 — 100 Hospitality Items (139 Offers) Cold vs Pure Warm (`0` Fallbacks on ALL Cold & Warm Runs!)

*Dataset mix: 55 unique hospitality SKUs + 20 exact branch repeats + 15 bilingual Indonesian/English paraphrases + 10 adversarial stress cases (`139` offers total).*

| Framework & Profile | Cold Wall (Paced `2s`) | Cold LLM · 0-Tok Bypass | Cold Qdrant L2 | Cold Cost (USD / IDR) | Cold 429s | Warm Wall (`c=20`, `0` LLM) | Warm Throughput | Warm Server `p50 / p95 / p99` (ms) | Warm Cost & 429s |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Python `FastAPI` · `P1`** | `194.76s` | `52` (`62.6%`) | `0` | `$0.024399` (`Rp 390.4`) | **`0`** | `1.279s` | `78.19 it/s` | `37.11 / 180.85 / 220.97` | **`$0.00` (`0` fb)** |
| **Rust `Actix-web 4` · `P1`** | `208.14s` | `52` (`62.6%`) | `0` | `$0.024271` (`Rp 388.3`) | **`0`** | `0.475s` | `210.53 it/s` | `2.77 / 15.96 /` **`22.07`** | **`$0.00` (`0` fb)** |
| **Go `Fiber v3` · `P1`** | `217.96s` | `52` (`62.6%`) | `0` | `$0.024264` (`Rp 388.2`) | **`0`** | **`0.471s`** | **`212.31 it/s`** | **`2.11 / 4.88`** `/ 26.12` | **`$0.00` (`0` fb)** |
| **Rust `Actix-web 4` · `P2`** *(Multi-Vec)* | **`171.58s`** | **`42` (`69.8%`, `-19.2%`)** | **`10` hits** | **`$0.020012` (`Rp 320.2`, `-17.5%`)** | **`0`** | `1.059s` | `94.43 it/s` | `2.82 / 6.04 /` **`9.89`** | **`$0.00` (`0` fb)** |

> **Zero-429 & Multi-Vector Proof:** Every Cold 100-item run executed **exactly `52` live Gemini calls (`P1`) or `42` live Gemini calls + `10` Qdrant Multi-Vector L2 hits (`P2`)** with **`0` fallbacks (`0` 429s)** across all 3 frameworks; Qdrant `lfl_b_l2_cloud` persisted and indexed `45/45` points with `text_dense`, `lexical_sparse`, `int8`, `tenant_id (is_tenant: true)`, and `match`.

---

## 4. Axis 3 — PURE Apples-to-Apples Framework Stress Benchmark (`300` Real PG 16 ACID + Redis 7 Requests, `c=20`, `0` Cloud Calls!)

*100% Equalized Frameworks (`FastAPI` vs `Actix-web 4 --release` vs `Fiber v3`), identical In-Process Singleflight, HTTP/2 Pooling, PG 16 ACID Writes (`price_check_runs` + `offer_decision_traces` + `clarification_tickets`), Redis 7 L1 Cache, & External OS `psutil` RSS.*

| Metric (`300` Real ACID HTTP Requests · `concurrency=20`) | Python `3.13` (`FastAPI :8001`) | Rust `1.100` (`Actix-web 4 :8002`) | Go `1.27` (`Fiber v3 :8003`) |
| :--- | :---: | :---: | :---: |
| **Success Rate / LLM Calls / Fallbacks** | `300/300` (`100%`) · `0` LLM · `0` fb | **`300/300` (`100%`) · `0` LLM · `0` fb** | **`300/300` (`100%`) · `0` LLM · `0` fb** |
| **Total Wall-Clock Time (`300` ACID Reqs)** | `1.914s` | **`1.135s`** *(Fastest!)* | `1.294s` |
| **Sustained ACID Throughput (`req/s`)** | `156.7 req/s` (`1.00×`) | **`264.3 req/s` (`1.69×` Python!)** | `231.8 req/s` (`1.48×` Python) |
| **Server Latency `min / p50 / p75`** | `10.84 / 32.73 / 50.47 ms` | `0.90 / 2.39 / 3.28 ms` | **`0.51 / 2.24 / 3.24 ms`** |
| **Server Latency `p90 / p95 / p99`** | `59.48 / 89.56 / 143.16 ms` | **`4.00 / 4.48`** `/ 7.76 ms` | `4.07 / 4.94 /` **`7.19 ms`** |
| **Server `max` / `IQR (p75-p25)` / Jitter (`stddev`)** | `156.30 ms` / `23.70 ms` / `±24.58 ms` | `13.31 ms` / **`1.50 ms`** / `±1.30 ms` | **`7.60 ms`** / `1.62 ms` / **`±1.26 ms`** |
| **Client End-to-End `p50 / p95 / p99`** | `116.39 / 234.20 / 280.20 ms` | **`59.60 / 162.06 / 238.77 ms`** | `64.83 / 193.88 / 344.15 ms` |
| **True External OS RAM (`psutil` Working Set RSS)** | `95.52 MB` | `39.32 MB` | **`31.96 MB`** *(Lightest!)* |
| **Memory Efficiency (`req/s per MB RAM`)** | `1.64 rps/MB` | `6.72 rps/MB` | **`7.25 rps/MB`** *(4.4× Python!)* |
| **Container RAM Cost per `100 req/s`** | `60.96 MB` | `14.88 MB` | **`13.79 MB`** |
| **OS Threads Active** | `5` | `27` | `18` |

---

## 5. Axis 4 — Chaos, Reliability & Shadow Parity Verification

| Reliability Invariant | Python `FastAPI` | Rust `Actix-web 4` | Go `Fiber v3` |
| :--- | :---: | :---: | :---: |
| **1. `Idempotency-Key` Exact Run Replay (Zero Double-Billing)** | `PASS` | `PASS` | `PASS` |
| **2. 10× Concurrent Burst Coalescing (In-Process Singleflight)** | `PASS` | `PASS` | `PASS` |
| **3. Zero-Silent-Guess: Ambiguous Pack (`1 dus` → `unsure`, `null`, 1 Q)** | `PASS` | `PASS` | `PASS` |
| **4. Zero-Silent-Guess: Cross-Dimension (`kg` vs `liter` → `unsure`, `null`)** | `PASS` | `PASS` | `PASS` |
| **Suite Score** | **`4/4 PASS`** | **`4/4 PASS`** | **`4/4 PASS`** |

- **Shadow Broadcast Compare (`POST /compare/check` on Multi-Offer `CASE-30`):**
  - **`all_agree = True`** (`100%` exact verdict, flags & Decimal math parity across FastAPI == Actix-web 4 == Fiber v3!)
  - Shadow Latency: **`Go Fiber v3 = 16.90 ms`** · **`Rust Actix-web 4 = 18.40 ms`** · **`Python FastAPI = 25.45 ms`**

---

## 6. Production Cloud Economics Projection (Official Dec 2026 Paid-Tier Pricing · 100 Items = 139 Offers)

| Monthly Buyamia Volume | `P0_NAIVE_CLOUD` Est. (`$0.0945`/100) | `P1_HYBRID_L1` Gemini `3.5-flash-lite` (`$0.02427`/100) | `P2_HYBRID_L1_L2` Gemini + Qdrant (`$0.02001`/100) | `P2` + OpenAI `GPT-6 Luna` + `emb-3-small` (`$0.00506`/100) | Warm Repeat (`$0`) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **10,000 items / month** | `$9.45` (`Rp 151k`) | `$2.43` (`Rp 38.8k`) | `$2.00` (`Rp 32.0k`) | **`$0.51` (`Rp 8.1k`)** | `$0.00` (`Rp 0`) |
| **100,000 items / month** | `$94.53` (`Rp 1.51M`) | `$24.27` (`Rp 388k`) | `$20.01` (`Rp 320k`) | **`$5.06` (`Rp 81.0k`)** | `$0.00` (`Rp 0`) |
| **1,000,000 items / month** | `$945.26` (`Rp 15.12M`) | `$242.71` (`Rp 3.88M`) | `$200.12` (`Rp 3.20M`) | **`$50.62` (`Rp 810k`)** | `$0.00` (`Rp 0`) |
