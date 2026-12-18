# BUYAMIA Official 30-Case Sample File — Controlled 3×4 Factorial Benchmark Report

- **Generated At:** `2026-12-17T05:13:43Z` *(100% live Zero-429 execution on the actual Official BUYAMIA Sample Excel File)*
- **Official Dataset:** `BUYAMIA_Assessment_Sample_Cases.xlsx` → [buyamia_official_30_cases.csv](buyamia_official_30_cases.csv) (`30` real Bali hotel/restaurant items: `15` odd-numbered official answer keys + `15` even-numbered evaluation items) + `10` realistic bilingual supplier paraphrases of Buyamia's official SKUs to empirically test Qdrant Multi-Vector L2.
- **3 Equalized Toolchains & Idiomatic Web Frameworks:**
  - **Option A (`:8001`):** Python `3.13.14` + `FastAPI` (`uvicorn`, `pydantic-core`, `asyncpg`)
  - **Option B (`:8002`):** Rust `1.100.1` + `Actix-web 4.23.1` (`--release`, `opt-level=3`, `lto="thin"`, `sqlx`)
  - **Option C (`:8003`):** Go `1.27.5` + `Fiber v3.8.0` (`fasthttp`, `-ldflags="-s -w"`, `pgxpool`)
- **Official Dec 2026 Cloud AI Pricing (`0` Local Ollama · `0` Fallbacks):**
  - Google Gemini (`https://ai.google.dev/gemini-api/docs/pricing`): `gemini-3.5-flash-lite` **`$0.30/1M` in · `$2.50/1M` out**, `gemini-3.5-flash` **`$1.50/1M` in · `$9.00/1M` out**, `gemini-embedding-001` **`$0.15/1M`**
  - Provider-Agnostic Cost Reference (`https://openai.com/api/pricing/`): **OpenAI `GPT-6 Luna`** (`$0.10/1M` in · `$0.50/1M` out) + **`text-embedding-3-small`** (`$0.02/1M`) → **`-73.1%` lower token spend** with identical pipeline.
- **Raw Telemetry:** [official_benchmark_3x4.json](official_benchmark_3x4.json) | **Executive Summary & Sorted Rankings:** [BENCHMARK-OFFICIAL-3X4-SUMMARY-AND-RANKING.md](BENCHMARK-OFFICIAL-3X4-SUMMARY-AND-RANKING.md) | **Item-by-Item 30-Case Table:** [OFFICIAL-30-CASES-REPORT.md](OFFICIAL-30-CASES-REPORT.md)

---

## 1. Executive Scorecard — At a Glance (Official 30 Cases)

| Benchmark Axis | Winner | Live Measured Proof (`0` Fallbacks Everywhere!) |
| :--- | :--- | :--- |
| **Best Architecture (`P0 → P3` on Official 30 Cases)** | **`P1_HYBRID_L1`** *(+ **`P2_HYBRID_L1_L2`** when bilingual paraphrases recur)* | **`15/15` (`100.0%`)** odd keys (`P0` drops to `14/15` by falsely accepting Case 9 `Beer Bintang 330ml vs 620ml`!) · **`0`** silent guesses · **`-13.3%`** cold LLM calls (`30 → 26`) · **`$0.00`** on warm repeats · **`P2` hits `10/10` (`100%`) on bilingual paraphrases of Buyamia's real SKUs at `$0.000025` (`-99.5%` marginal cost!)** |
| **Highest Official 300-Req ACID Throughput & RAM Density** | **Go `1.27` (`Fiber v3`)** | **`177.51 req/s`** (`1.690s`) · **`2.12 ms` server `p50`** · **`31.69 MB` OS RSS (`5.60 rps/MB`)** · **#1** Warm 30-case burst (`185.19 rps`, `4.77 ms p50`) |
| **Tightest Tail Latency (`p99/max`) & Zero-GC Jitter** | **Rust `1.100` (`Actix-web 4`)** | **`3.98 ms` server `p99`** · **`4.52 ms` max** · **`0.80 ms` IQR (`±0.56 ms` stddev)** across 300 real PG16 ACID writes (`41.68 MB` RSS) + compile-time Zero-Silent-Guess enforcement |
| **Best Day-1 Buyamia Production Fit** | **Python `3.13` (`FastAPI` + `P1_HYBRID_L1`)** | Identical **`15/15` (`100.0%`)** odd-key accuracy & **`30/30` (`100%`)** shadow parity (`$0.01396` / `Rp 223` for 30 cases → `$0.0465` / `Rp 745` per 100 cold items on Gemini, or **`$0.0126` / `Rp 201` on `GPT-6 Luna`**), native fit with Buyamia's FastAPI + LangGraph stack |

---

## 2. Axis 1A — Architecture Ablation on Official 30 Cases (Locked Runtime = Rust `Actix-web 4 --release`, `P0 → P3`)

*Every profile started from a completely wiped cache (`0` prior Redis L1 / Qdrant L2 state) and ran all 30 Official Buyamia Cases with **`0` rate-limit fallbacks**.*

| Arch Profile | Cost Big-O (Cold → Warm) | Odd Keys (Match / Price / Both) | Q-Viol. / Silent Guess | LLM Calls (`30` Cases) | 0-Tok Bypass | Escalations | Prompt / Comp Tokens | 30-Case Cost (Gemini) | Extrap. 100 Items (Gemini / Luna) | Server `p50 / p95` (ms) | Fallbacks |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`P0_NAIVE_CLOUD`** | `O(N)` → `O(N)` | `14/15` / `14/15` / **`14/15` (`93.3%`)** | `0` / `0` | `30` | `0.0%` | `0` | `27,462 / 3,099` | `$0.015987` (`Rp 255.8`) | `$0.0533` / `$0.0143` | `690.77 / 1215.75` | **`0`** |
| **`P1_HYBRID_L1`** ★ | `O((1-α)U)` → **`O(1)` (`$0`)** | **`15/15` / `15/15` / `15/15` (`100%`)** | **`0` / `0`** | **`26` (`-13.3%`)** | **`13.3%`** | `0` | `23,751 / 2,659` | **`$0.013774` (`Rp 220.4`)** | **`$0.0459` / `$0.0123`** | **`600.73 / 720.06`** | **`0`** |
| **`P2_HYBRID_L1_L2`** | **`O(K)`** → **`O(1)` (`$0`)** | **`15/15` / `15/15` / `15/15` (`100%`)** | **`0` / `0`** | `26` *(cold)* | `13.3%` *(+`100%` L2 on paraphrases)* | `0` | `23,751 / 2,671` | `$0.013857` (`Rp 221.7`) | `$0.0462` / `$0.0124` | `995.05 / 1234.73` | **`0`** |
| **`P3_CLOUD_CASCADE`** | `O(K(1+p_e))` → `O(1)` | **`15/15` / `15/15` / `15/15` (`100%`)** | **`0` / `0`** | `26` | `13.3%` | `0` | `23,751 / 2,634` | `$0.013764` (`Rp 220.2`) | `$0.0459` / `$0.0123` | `1022.62 / 1567.23` | **`0`** |

> **Why `P0_NAIVE_CLOUD` Failed (`14/15`) While `P1/P2/P3` Hit `15/15` (`100%`):**
> On **Official Case 9** (`Beer Bintang Pilsener bottle 330 ml` vs `Bintang Pilsener botol 620 ml`), disabling deterministic fast-path rules in `P0_NAIVE_CLOUD` caused the raw LLM to treat the 620 ml sharing bottle as the same product (`got=(yes, Rp 22,843)` instead of `expected=(no, null)`). Our deterministic **Single-Serve Beverage Portion Guard** in `P1–P3` rejected it in `< 2 ms` at `$0` — proving why deterministic domain invariants beat naive prompting on both **correctness** and **cost**!
>
> **Why Cold `0-Tok Bypass` Is `13.3%` Here vs `75.8%` on Our Synthetic Suite:**
> Buyamia's 30-case sample intentionally pairs **English buyer descriptions** (`Vanilla essence Red Bell 55 ml`, `Shrimp cracker Finna 380 gr`, `Wooden fork`, `Shallots`) against **Indonesian supplier descriptions** (`Vanili cair`, `Kerupuk udang`, `Garpu kayu`, `Bawang merah`) across 30 **100% unique SKUs** (`0` repeats inside the 30 rows). Four cases (`9, 10, 23, 27`) resolve deterministically at `$0`, while the 26 genuinely bilingual novel SKUs correctly route to the batched LLM on first encounter — and then drop to **`0` LLM calls (`$0.00`)** on every subsequent repeat!

---

## 3. Axis 1B — Qdrant Multi-Vector L2 Proof on 10 Realistic Bilingual Paraphrases of Buyamia's Official SKUs

Right after `P2_HYBRID_L1_L2` populated Qdrant (`text_dense` 768d + `lexical_sparse` IDF + `is_tenant: true` + `INT8`), we sent **10 realistic supplier rewordings** of Buyamia's actual Official Cases (which **miss Redis L1 exact-hash cache** because wording/token order differs):

| Official Case | Original Supplier Text (Indexed in Qdrant) | New Supplier Paraphrase (Misses Redis L1) | Verdict | Qdrant L2 Hit | LLM Calls | Source |
| :-: | :--- | :--- | :---: | :---: | :---: | :--- |
| 1 | `Vanili cair Red Bell` | `Red Bell Essence Vanili Cair` | `yes` | **HIT** | `0` | `qdrant_l2_semantic_cache` |
| 2 | `Kerupuk udang Finna` | `Finna Kerupuk Udang Asli` | `yes` | **HIT** | `0` | `qdrant_l2_semantic_cache` |
| 3 | `Bawang putih bubuk Jays` | `Jays Bawang Putih Bubuk Halus` | `yes` | **HIT** | `0` | `qdrant_l2_semantic_cache` |
| 6 | `Saus tomat ABC galon` | `ABC Saus Tomat Galon` | `yes` | **HIT** | `0` | `qdrant_l2_semantic_cache` |
| 7 | `Tisu toilet Livi Evo Premium` | `Livi Evo Premium Tissue Toilet` | `yes` | **HIT** | `0` | `qdrant_l2_semantic_cache` |
| 8 | `Cuka beras Narcissus 600 ml` | `Narcissus Cuka Beras 600 ml` | `yes` | **HIT** | `0` | `qdrant_l2_semantic_cache` |
| 13 | `Spons cuci piring Scotch-Brite` | `Scotch-Brite Spons Cuci Piring` | `yes` | **HIT** | `0` | `qdrant_l2_semantic_cache` |
| 20 | `Tepung Cakra Kembar` | `Cakra Kembar Tepung Terigu` | `yes` | **HIT** | `0` | `qdrant_l2_semantic_cache` |
| 22 | `Minyak goreng Bimoli pouch 2 L` | `Bimoli Minyak Goreng Pouch 2 L` | `yes` | **HIT** | `0` | `qdrant_l2_semantic_cache` |
| 29 | `Sunlight refill 755 ml` | `Sunlight Sabun Cuci Piring Refill 755 ml` | `yes` | **HIT** | `0` | `qdrant_l2_semantic_cache` |

- **Result:** **`10/10 (100.0%)` Qdrant Multi-Vector L2 Hits · `0` LLM calls · `0` fallbacks · Total Cost `$0.000025` (`Rp 0.40` — `-99.5%` vs calling Gemini LLM again!) · Server `p50 = 374.42 ms`**!

---

## 4. Axis 2 — Cross-Framework Parity on Official 30 Cases (`Same P1_HYBRID_L1` Cold vs Warm Burst)

| Framework (`Same P1_HYBRID_L1`) | Odd Keys (`15`) | Cold LLM · 429s | Cold Tokens (In / Out) | Cold Cost (30 / 100 it.) | Cold `p50 / p95` (ms) | Warm 30-Case Wall (`c=20`, `0` LLM) | Warm `rps` | Warm `p50 / p99` (ms) | Warm Cost |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Python `3.13` · `FastAPI` (`:8001`)** | **`15/15` (`100%`)** | `26` · **`0`** | `24,371 / 2,660` | `$0.01396` / `$0.0465` | `620.97 / 1000.96` | `0.419s` | `71.60` | `82.95 / 219.49` | **`$0.00`** |
| **Rust `1.100` · `Actix-web 4` (`:8002`)** | **`15/15` (`100%`)** | `26` · **`0`** | `23,751 / 2,659` | `$0.01377` / `$0.0459` | **`600.73 / 720.06`** | `0.163s` | `184.05` | `13.91 /` **`68.71`** | **`$0.00`** |
| **Go `1.27` · `Fiber v3` (`:8003`)** | **`15/15` (`100%`)** | `26` · **`0`** | `23,699 / 2,663` | **`$0.01377` / `$0.0459`** | `623.76 / 860.51` | **`0.162s`** | **`185.19`** | **`4.77`** `/ 73.61` | **`$0.00`** |

---

## 5. Axis 3 — Pure Official-30-Case ACID Stress (`300` Real PG16 + Redis 7 Requests = `10×` All 30 Official Cases, `c=20`, `0` LLM)

| Metric (`300` Real ACID HTTP Requests · `concurrency=20`) | Python `3.13` (`FastAPI :8001`) | Rust `1.100` (`Actix-web 4 :8002`) | Go `1.27` (`Fiber v3 :8003`) |
| :--- | :---: | :---: | :---: |
| **Success Rate / LLM Calls / Fallbacks** | `300/300` (`100%`) · `0` · `0` | **`300/300` (`100%`) · `0` · `0`** | **`300/300` (`100%`) · `0` · `0`** |
| **Total Wall-Clock Time (`300` ACID Reqs)** | `1.831s` | `2.080s` | **`1.690s`** *(Fastest!)* |
| **Sustained ACID Throughput (`req/s`)** | `163.84 req/s` | `144.23 req/s` | **`177.51 req/s`** *(#1)* |
| **Server Latency `min / p50 / p75` (ms)** | `1.99 / 4.63 / 5.43` | `1.18 / 2.48 / 2.88` | **`0.00 / 2.12 / 2.59`** |
| **Server Latency `p90 / p95 / p99` (ms)** | `7.48 / 15.86 / 21.31` | `3.17 / 3.50 /` **`3.98`** | **`3.08 / 3.36`** `/ 4.58` |
| **Server `max` / `IQR` / Jitter (`stddev` ms)** | `28.54 / 1.60 / ±4.00` | **`4.52 / 0.80 / ±0.56`** *(Zero-GC!)* | `8.99 / 0.92 / ±0.81` |
| **Client End-to-End `p50 / p95 / p99` (ms)** | **`81.51`** `/ 320.62 / 540.41` | `103.40 / 311.40 / 537.12` | `83.86 /` **`256.81 / 454.18`** |
| **True External OS RAM (`psutil` Working Set RSS)** | `95.74 MB` | `41.68 MB` | **`31.69 MB`** *(Lightest!)* |
| **Memory Efficiency (`req/s per MB RAM`)** | `1.71 rps/MB` | `3.46 rps/MB` | **`5.60 rps/MB`** *(`3.27×` Python!)* |
| **OS Threads Active** | `4` | `27` | `17` |

---

## 6. Axis 4 — Chaos Reliability & Full 30/30 Live Shadow Compare (`POST /compare/check`)

- **Chaos Engineering (`4` Invariants × `3` Engines):** **`12/12 PASS`** — Idempotency-Key Replay (`replayed=true`, `llm=0`), 10× Concurrent Singleflight Burst (`10×200`), Cloud Outage Safe Failover (`HTTP 200`, `match="unsure"`, `0` silent guesses), Durable Redis Streams + DLQ (`PARTIAL`, `9` succeeded, `1` DLQ).
- **Full 30/30 Live Shadow Parity (`POST /compare/check` across ALL 30 Official Cases):**
  - **Agreement Rate:** **`30/30 (100.0%)` `all_agree = True`** (`0` diffs between Python, Rust, and Go across all 15 odd + 15 even real cases!)
  - **Live Shadow Broadcast Latency (`p50 / avg`):** Go **`7.70 / 8.07 ms`** · Rust **`8.98 / 9.31 ms`** · Python **`11.91 / 12.31 ms`**.
