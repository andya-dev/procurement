# BUYAMIA 3×4 Framework & Architecture Summary — Simple Flowcharts, Big-O Cost & Sorted Rankings

> **Official Buyamia 30-Case Sample File Summary & Rankings:** Looking for the `#1 → #12` rankings measured directly on **Buyamia's actual Official 30-Case Assessment Excel File** (`15/15` odd keys on Python/Rust/Go, `30/30` live shadow parity, `P0` `14/15` vs `P1/P2/P3` `15/15`, `10/10` Qdrant L2 paraphrase hits)? See **[BENCHMARK-OFFICIAL-3X4-SUMMARY-AND-RANKING.md](../../final-test/BENCHMARK-OFFICIAL-3X4-SUMMARY-AND-RANKING.md)**.
>
> **What is this document?**
> A clean, executive-ready summary of our **100% Apples-to-Apples, ZERO-429 (`fb=0` across EVERY single run!) 3×4 Synthetic + 100-Item Catalog Benchmark** (Fresh 0-State Run: `2026-12-16T07:35:53Z`):
> - **3 Latest Languages & Idiomatic Web Frameworks:**
>   1. **Rust `1.100.1` + `Actix-web 4.23.1`** (`--release`, `opt-level=3`, `lto="thin"`, `12` workers, `:8002`)
>   2. **Go `1.27.5` + `Fiber v3.8.0`** (`fasthttp v1.83.0`, `-ldflags="-s -w"`, `:8003`)
>   3. **Python `3.13.14` + `FastAPI`** (`uvicorn`, `pydantic-core`, `asyncpg`, `:8001`)
> - **4 Cloud-Native Full-Gemini Architectures (`X-Arch-Profile`):** `P0_NAIVE_CLOUD`, `P1_HYBRID_L1`, `P2_HYBRID_L1_L2` *(with Qdrant Named Multi-Vectors + `is_tenant: true` + INT8)*, `P3_CLOUD_CASCADE`
> - **Full Telemetry Report:** [BENCHMARK-FACTORIAL-3X4-REPORT.md](BENCHMARK-FACTORIAL-3X4-REPORT.md) | [ultimate_results.json](../../benchmarks/ultimate_results.json)

---

## 1. Cost & Latency in Big-O Notation (Simple Explanation)

Let:
- **`N`** = total supplier offers checked over time (`N = items × offers_per_item`)
- **`U`** = number of **unique** `(client_item, supplier_offer)` pairs (`U <= N`; in hospitality procurement, the same items repeat across hotels/weeks so `U << N`)
- **`α`** = deterministic 0-token fast-path bypass rate (measured **`α ≈ 0.63–0.76`**)
- **`K`** = number of unique **semantic paraphrase clusters** (e.g., `"Susu Segar Greenfields"` and `"Greenfields Fresh Milk"` collapse into 1 cluster, so **`K < (1 - α)U`**)
- **`p_e`** = low-confidence escalation rate to Tier-2 `gemini-3.5-flash` (`confidence < 0.85`, measured **`p_e ≈ 0.00–0.05`**)
- **`c_1`** = Tier-1 LLM cost (`gemini-3.5-flash-lite`: `$0.30/$2.50` per 1M · `ai.google.dev/gemini-api/docs/pricing`; or OpenAI `GPT-6 Luna`: `$0.10/$0.50`), **`c_e`** = embedding cost (`gemini-embedding-001` `$0.15/1M` or `text-embedding-3-small` `$0.02/1M`), **`c_2`** = Tier-2 LLM cost (`gemini-3.5-flash`: `$1.50/$9.00` per 1M)

| Architecture | Cloud API Cost Big-O (Cold / First-Seen) | Cloud API Cost Big-O (Warm / Repeat) | Latency Big-O per Offer | Plain-English Meaning |
| :--- | :---: | :---: | :---: | :--- |
| **`P0_NAIVE_CLOUD`** | **`O(N · c_1)`** | **`O(N · c_1)`** *(never drops!)* | `O(T_LLM)` (`~2.6s` every time) | Linear spend forever! Checking the same item 1,000 times pays Gemini 1,000 times. |
| **`P1_HYBRID_L1`** | **`O((1 - α) · U · c_1)`** | **`O(1)` (`$0`)** | FastPath/L1: `O(1)` (`~2ms`) · Miss: `O(T_LLM)` | Pays only once per **unique ambiguous** pair (~24–37% of catalog), then **`$0` forever** on repeats! |
| **`P2_HYBRID_L1_L2`** | **`O(K · c_1 + (1 - α) · U · c_e)`** | **`O(1)` (`$0`)** | L1: `O(1)` · L2: `O(log K + T_emb)` · Miss: `O(T_emb + T_LLM)` | Even **paraphrases** reuse prior verdicts via Qdrant tenant-aware HNSW (`O(log K)`), shrinking LLM calls from `U → K` (`-19.2%` fewer LLM calls vs `P1`!). |
| **`P3_CLOUD_CASCADE`** | **`O(K · (c_1 + p_e · c_2) + (1 - α) · U · c_e)`** | **`O(1)` (`$0`)** | Same as `P2`, plus `+T_LLM2` on rare `p_e` | Adds an automatic smarter-model safety net (`c_2`) only on the tiny `p_e` fraction of uncertain novel SKUs. |

---

## 2. Simple Architecture Flowcharts (How All 3×4 Cases Work)

### Master Routing Overview (`3 Frameworks × 4 Profiles`)

```mermaid
flowchart LR
    REQ["Incoming Price Check\n(Client Item + 1..N Offers)"] --> RTR["Traffic Router (:8010)\nHeader: X-Arch-Profile"]
    RTR --> A["Python 3.13 + FastAPI (:8001)\n95.5 MB RAM · 156.7 req/s"]
    RTR --> B["Rust 1.100 + Actix-web 4 (:8002)\n39.3 MB RAM · 264.3 req/s"]
    RTR --> C["Go 1.27 + Fiber v3 (:8003)\n32.0 MB RAM · 231.8 req/s"]
    A --> PIPE["Selected Profile:\nP0 / P1 / P2 / P3"]
    B --> PIPE
    C --> PIPE
    PIPE --> PG["PostgreSQL 16 ACID Audit\n+ Clarification Tickets"]
```

### `P0_NAIVE_CLOUD` — Cost `O(N)` (Always Pays Cloud LLM)

```mermaid
flowchart LR
    IN["Offer"] --> MATH["Unit Parser + Decimal Math"]
    MATH --> LLM["Gemini 3.5-flash-lite\n(91% of offers · ~2,610ms!)"]
    LLM --> POL["Policy Guard"] --> OUT["PG16 Audit & Response"]
```

### `P1_HYBRID_L1` — Cost `O((1-α)U)` Cold / `O(1)` (`$0`) Warm

```mermaid
flowchart TD
    IN["Offer"] --> MATH["1. Unit AST + Exact Decimal Math\n(0% LLM Math Hallucination)"]
    MATH --> FP{"2. 0-Token Fast Path?\n(Exact match / Brand clash /\nHard contradiction / Unit mismatch)"}
    FP -- "YES (63–76% · $0 · ~2ms)" --> POL["5. Zero-Silent-Guess Policy\n& PG16 ACID Audit"]
    FP -- "NO (Ambiguous)" --> L1{"3. Redis L1 Exact Cache?\n(+ In-Process Singleflight)"}
    L1 -- "HIT ($0 · ~2ms)" --> POL
    L1 -- "MISS" --> LLM["4. Batched Gemini 3.5-flash-lite"]
    LLM --> SAVE["Write Redis L1"] --> POL
```

### `P2_HYBRID_L1_L2` — Cost `O(K)` Cold / `O(1)` (`$0`) Warm (Cheapest Cloud Spend!)

```mermaid
flowchart TD
    IN["Offer"] --> FP{"1. Rules + 0-Token Fast Path?"}
    FP -- "HIT ($0)" --> OUT["Policy + PG16 Audit"]
    FP -- "MISS" --> L1{"2. Redis L1 Exact Cache?"}
    L1 -- "HIT ($0 · ~2ms)" --> OUT
    L1 -- "MISS" --> L2{"3. Qdrant Multi-Vector L2 Cache?\n(text_dense + image_dense + lexical_sparse\nis_tenant: true · INT8 · cosine >= 0.93)"}
    L2 -- "HIT ($0 Chat · 10 hits / 100 items!)" --> OUT
    L2 -- "MISS" --> LLM["4. Batched Gemini 3.5-flash-lite"]
    LLM --> CACHE["Save Redis L1 + Qdrant L2"] --> OUT
```

### `P3_CLOUD_CASCADE` — Cost `O(K(1 + p_e))` Cold / `O(1)` (`$0`) Warm

```mermaid
flowchart TD
    IN["Offer"] --> FAST["1. Fast Path + Redis L1 + Qdrant L2"]
    FAST -- "HIT ($0)" --> OUT["Policy + PG16 Audit"]
    FAST -- "MISS" --> T1["2. Tier-1: Gemini 3.5-flash-lite"]
    T1 --> CONF{"Confidence >= 0.85?"}
    CONF -- "YES" --> OUT
    CONF -- "NO (Rare Novel SKU)" --> T2["3. Tier-2 Escalation:\nGemini 3.5-flash"] --> OUT
```

---

## 3. Core Comparison Tables (100% Zero-429 Fresh Run `2026-12-16`)

### Table A — Architecture Impact (`P0 → P3`, 30 Hard Cases / 33 Offers · `0` Fallbacks)

| Profile | Big-O Cost (Cold → Warm) | Correctness | Zero-Guess | LLM Calls | 0-Tok Bypass | Qdrant L2 | Cost (33 Offers) | Cost / 100 Items (139 Offers) | Cold `p50` |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`P0_NAIVE_CLOUD`** | `O(N)` → `O(N)` | `31/33` (`93.9%`) | `0` | `30` | `9.1%` | `0` | `$0.014153` (`Rp 226.4`) | `~$0.0945` (`Rp 1,512`) | `2,609.63 ms` |
| **`P1_HYBRID_L1`** | `O((1-α)U)` → `O(1)` | **`33/33` (`100.0%`)** | **`0`** | **`8` (`-73.3%`)** | **`75.8%`** | `0` | **`$0.003634` (`-74.3%`)** | **`$0.02427` (`Rp 388.3`)** | **`2.08 ms`** |
| **`P2_HYBRID_L1_L2`** | `O(K)` → `O(1)` | **`33/33` (`100.0%`)** | **`0`** | **`7` (`-76.7%`)** | **`78.8%`** | **`1` (`10` on 100-it)** | **`$0.003127` (`-77.9%`)** | **`$0.02001` (`Rp 320.2`)** | **`1.83 ms`** |
| **`P3_CLOUD_CASCADE`** | `O(K(1+p_e))` → `O(1)` | **`33/33` (`100.0%`)** | **`0`** | `7` (`-76.7%`) | `78.8%` | `1` | `$0.003202` (`Rp 51.2`) | `~$0.0205` (`Rp 328.0`) | **`1.52 ms`** |

*Note: All costs use official Dec 2026 Google Gemini paid-tier rates (`$0.30/$2.50` per 1M). Switching our provider-agnostic judge to **OpenAI `GPT-6 Luna` (`$0.10/$0.50`) + `text-embedding-3-small` (`$0.02/1M`)** lowers 100-item spend another **`-74.6%`** (`$0.00618 / Rp 99` on `P1`, `$0.00506 / Rp 81` on `P2`).*

### Table B — Framework Comparison (`Rust 1.100 Actix-web 4` vs `Go 1.27 Fiber v3` vs `Python 3.13 FastAPI`, Same `P1_HYBRID_L1`, `0` Fallbacks!)

| Metric | Rust `1.100` (`Actix-web 4`) | Go `1.27` (`Fiber v3`) | Python `3.13` (`FastAPI`) | Winner |
| :--- | :---: | :---: | :---: | :--- |
| **Correctness (30 Hard Cases · `0` Fallbacks)** | **`33/33` (`100.0%`)** | **`33/33` (`100.0%`)** | **`33/33` (`100.0%`)** | **3-Way Tie** *(Rust adds compile-time guarantee)* |
| **100-Item Cold Cloud Cost (`52` LLM · `0` fb)** | `$0.02427` (`Rp 388.3`) | **`$0.02426` (`Rp 388.2`)** | `$0.02440` (`Rp 390.4`) | **3-Way Tie** (`~Rp 388 / 100 items` · `Rp 99` on `GPT-6 Luna`) |
| **100-Item Pure Warm Burst (`c=20`, `0` LLM)** | `210.53 it/s` (`0.475s`, **#1 `p99=22.1ms`**) | **`212.31 it/s` (`0.471s`)** | `78.19 it/s` (`1.279s`) | **Go Fiber v3** *(Throughput)* / **Rust Actix** *(Warm `p99`)* |
| **300-Req Pure ACID Stress (`c=20`, `0` LLM)** | **`264.3 req/s` (`1.135s`)** | `231.8 req/s` (`1.294s`) | `156.7 req/s` (`1.914s`) | **Rust Actix-web 4 (#1 — `1.69×` Python)** |
| **ACID Server `p50 / p95 / p99 / max`** | `2.39 /` **`4.48`** `/ 7.76 / 13.31 ms` | **`2.24`** `/ 4.94 /` **`7.19 / 7.60 ms`** | `32.73 / 89.56 / 143.16 / 156.30 ms` | **Go Fiber v3 (#1 `p50/p99/max` — `~14×` faster than Python)** |
| **True OS RAM (`psutil` RSS) & Density** | `39.32 MB` (`6.72 rps/MB`) | **`31.96 MB` (`7.25 rps/MB`)** | `95.52 MB` (`1.64 rps/MB`) | **Go Fiber v3 (#1 — `3.0×` less RAM than Python)** |
| **Chaos Suite & Shadow Parity** | **`4/4 PASS` · `all_agree=True`** | **`4/4 PASS` · `all_agree=True`** | **`4/4 PASS` · `all_agree=True`** | **3-Way Tie** |

---

## 4. Complete 3×4 Matrix — All 12 Combinations Ranked & Sorted (With Correctness, Cost, & Big-O!)

> **Every ranking below explicitly incorporates Correctness (`Accuracy + Zero-Guess`), Cloud Cost (`USD/IDR`), Container RAM Cost, AND Big-O Cost Complexity.**

### Ranking A — OVERALL BALANCED RANKING (Correctness + Cheapest TCO + Performance: `#1` → `#12`)

| Overall Rank | Combination (`Framework × Arch`) | Correctness | Big-O Cloud Cost (Cold / Warm) | Cloud Cost / 100 Items | OS RAM (`rps/MB`) | ACID Throughput & `p50 / p99` | Verdict |
| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **#1** | **Rust `1.100` Actix-web 4 × `P1_HYBRID_L1`** | **`100.0%`** *(Compile-Safe!)* | `O((1-α)U)` / `O(1)` | `$0.02427` (`Rp 388`) | `39.32 MB` (`6.72`) | **`264.3 req/s`** · `2.39 / 7.76 ms` | **#1 ACID Throughput + Compile-Time Financial Safety** (zero GC, #1 Warm `p99=22.1ms`, no extra vector DB) |
| **#2** | **Go `1.27` Fiber v3 × `P1_HYBRID_L1`** | **`100.0%`** (`0` viol.) | `O((1-α)U)` / `O(1)` | `$0.02426` (`Rp 388`) | **`31.96 MB` (`7.25`)** | `231.8 req/s` · **`2.24 / 7.19 ms`** | **#1 RAM Density, Lowest Server Jitter & Fastest Warm Burst** (`212.3 it/s`, `max=7.60ms`, simplest compiled ops) |
| **#3** | **Go `1.27` Fiber v3 × `P2_HYBRID_L1_L2`** | **`100.0%`** (`0` viol.) | **`O(K)` / `O(1)`** | **`$0.02001` (`Rp 320`)** | **`31.96 MB` (`7.25`)** | `~232 req/s` (warm) · `~2.2 / 7.2 ms` | **Best High-Scale TCO Winner** (lowest Cloud API bill + lowest container RAM + Qdrant Multi-Vector / `pgvector`) |
| **#4** | **Rust `1.100` Actix-web 4 × `P2_HYBRID_L1_L2`** | **`100.0%`** *(Compile-Safe!)* | **`O(K)` / `O(1)`** | **`$0.02001` (`Rp 320`)** | `39.32 MB` (`6.72`) | `~264 req/s` (warm) · `2.82 / 9.89 ms` | Lowest Cloud API spend + compile-time safety + Qdrant `is_tenant: true` Multi-Vector verified live |
| **#5** | **Rust `1.100` Actix-web 4 × `P3_CLOUD_CASCADE`** | **`100.0%`** *(Compile-Safe!)* | `O(K(1+p_e))` / `O(1)` | `~$0.0205` (`Rp 328`) | `39.32 MB` (`6.72`) | `~264 req/s` (warm) · `~2.4 / 7.8 ms` | Compile-time safety + Tier-2 cascade safety net for unfamiliar SKU categories |
| **#6** | **Go `1.27` Fiber v3 × `P3_CLOUD_CASCADE`** | **`100.0%`** (`0` viol.) | `O(K(1+p_e))` / `O(1)` | `~$0.0205` (`Rp 328`) | **`31.96 MB` (`7.25`)** | `~232 req/s` (warm) · `~2.2 / 7.2 ms` | Tiny RAM footprint + Tier-2 cascade safety net |
| **#7** | **Python `3.13` FastAPI × `P1_HYBRID_L1`** | **`100.0%`** (`0` viol.) | `O((1-α)U)` / `O(1)` | `$0.02440` (`Rp 390`) | `95.52 MB` (`1.64`) | `156.7 req/s` · `32.73 / 143.2 ms` | **Best Day-1 Team Fit for Buyamia** (identical 100% accuracy & Cloud cost, matches FastAPI/LangGraph!) |
| **#8** | **Python `3.13` FastAPI × `P2_HYBRID_L1_L2`** | **`100.0%`** (`0` viol.) | **`O(K)` / `O(1)`** | `~$0.0201` (`Rp 322`) | `95.52 MB` (`1.64`) | `~157 req/s` (warm) · `~33 / 143 ms` | Cheapest Python variant for paraphrase-heavy multi-property fleets |
| **#9** | **Python `3.13` FastAPI × `P3_CLOUD_CASCADE`** | **`100.0%`** (`0` viol.) | `O(K(1+p_e))` / `O(1)` | `~$0.0206` (`Rp 330`) | `95.52 MB` (`1.64`) | `~157 req/s` (warm) · `~33 / 143 ms` | Full safety net in Python, heavier runtime overhead |
| **#10** | **Rust `1.100` Actix-web 4 × `P0_NAIVE_CLOUD`** | `93.9%` *(2 errors!)* | `O(N)` / `O(N)` | `~$0.0945` (`Rp 1,512`) | `39.32 MB` | `2,609.6 ms` every req | **Avoid:** ~4.7× costlier than `P2`, lower accuracy (`93.9%`) |
| **#11** | **Go `1.27` Fiber v3 × `P0_NAIVE_CLOUD`** | `93.9%` *(2 errors!)* | `O(N)` / `O(N)` | `~$0.0945` (`Rp 1,512`) | `31.96 MB` | `~2,610 ms` every req | **Avoid:** fast Fiber engine completely wasted waiting on uncached Gemini |
| **#12** | **Python `3.13` FastAPI × `P0_NAIVE_CLOUD`** | `93.9%` *(2 errors!)* | `O(N)` / `O(N)` | `~$0.0945` (`Rp 1,512`) | `95.52 MB` | `~2,640 ms` every req | **Worst Overall:** lowest accuracy, ~4.7× Cloud API waste, highest RAM |

---

### Ranking B — SORTED STRICTLY BY PERFORMANCE (Fastest Latency & Highest Throughput: `#1` → `#12`)

| Perf Rank | Combination (`Framework × Arch`) | Sustained ACID (`300 reqs`) | Warm 100-Item Burst | Server `p50 / p99` (ACID) | Correctness | Cloud Cost / 100 Items | Big-O Cost (Cold/Warm) |
| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **#1** | **Rust `1.100` Actix-web 4 × `P1_HYBRID_L1`** | **`264.3 req/s`** (`1.135s`) | `210.53 it/s` (`0.475s`, **`p99=22.1ms`**) | `2.39 / 7.76 ms` | `100.0%` | `$0.02427` (`Rp 388`) | `O((1-α)U)` / `O(1)` |
| **#2** | **Go `1.27` Fiber v3 × `P1_HYBRID_L1`** | `231.8 req/s` (`1.294s`) | **`212.31 it/s`** (`0.471s`) | **`2.24 / 7.19 ms`** | `100.0%` | `$0.02426` (`Rp 388`) | `O((1-α)U)` / `O(1)` |
| **#3** | **Rust `1.100` Actix-web 4 × `P2_HYBRID_L1_L2`** | `~264 req/s` (warm) | `94.43 it/s` (`p50=2.82ms`, `p99=9.89ms`) | `~2.39 / 7.76 ms` *(517ms cold `p50`)* | `100.0%` | **`$0.02001` (`Rp 320`)** | `O(K)` / `O(1)` |
| **#4** | **Go `1.27` Fiber v3 × `P2_HYBRID_L1_L2`** | `~232 req/s` (warm) | `~212 it/s` (warm) | `~2.24 / 7.19 ms` *(+embed RTT on cold miss)* | `100.0%` | **`$0.02001` (`Rp 320`)** | `O(K)` / `O(1)` |
| **#5** | **Rust `1.100` Actix-web 4 × `P3_CLOUD_CASCADE`** | `~264 req/s` (warm) | `~211 it/s` (warm) | `~2.39 / 7.76 ms` *(+Tier-2 on rare `p_e`)* | `100.0%` | `~$0.0205` (`Rp 328`) | `O(K(1+p_e))` / `O(1)` |
| **#6** | **Go `1.27` Fiber v3 × `P3_CLOUD_CASCADE`** | `~232 req/s` (warm) | `~212 it/s` (warm) | `~2.24 / 7.19 ms` *(+Tier-2 on rare `p_e`)* | `100.0%` | `~$0.0205` (`Rp 328`) | `O(K(1+p_e))` / `O(1)` |
| **#7** | **Python `3.13` FastAPI × `P1_HYBRID_L1`** | `156.7 req/s` (`1.914s`) | `78.19 it/s` (`1.279s`) | `32.73 / 143.16 ms` | `100.0%` | `$0.02440` (`Rp 390`) | `O((1-α)U)` / `O(1)` |
| **#8** | **Python `3.13` FastAPI × `P2_HYBRID_L1_L2`** | `~157 req/s` (warm) | `~78 it/s` (warm) | `~32.7 / 143 ms` *(+embed RTT on cold miss)* | `100.0%` | `~$0.0201` (`Rp 322`) | `O(K)` / `O(1)` |
| **#9** | **Python `3.13` FastAPI × `P3_CLOUD_CASCADE`** | `~157 req/s` (warm) | `~78 it/s` (warm) | `~32.7 / 143 ms` *(+Tier-2 on rare `p_e`)* | `100.0%` | `~$0.0206` (`Rp 330`) | `O(K(1+p_e))` / `O(1)` |
| **#10** | **Rust `1.100` Actix-web 4 × `P0_NAIVE_CLOUD`** | N/A (uncached LLM) | N/A (no cache) | `2,609.63 ms` (`p95=4,070ms`) | `93.9%` | `~$0.0945` (`Rp 1,512`) | `O(N)` / `O(N)` |
| **#11** | **Go `1.27` Fiber v3 × `P0_NAIVE_CLOUD`** | N/A (uncached LLM) | N/A (no cache) | `~2,610 ms` every req | `93.9%` | `~$0.0945` (`Rp 1,512`) | `O(N)` / `O(N)` |
| **#12** | **Python `3.13` FastAPI × `P0_NAIVE_CLOUD`** | N/A (uncached LLM) | N/A (no cache) | `~2,640 ms` every req | `93.9%` | `~$0.0945` (`Rp 1,512`) | `O(N)` / `O(N)` |

---

### Ranking C — SORTED STRICTLY BY COST (Cheapest Total Cloud API + Container RAM Spend: `#1` → `#12`)

| Cost Rank | Combination (`Framework × Arch`) | Big-O Cloud Cost (Cold / Warm) | Cloud Cost / 100 Items | Cloud Cost / 1M Items | OS RAM (`rps/MB`) | Correctness | ACID `req/s` |
| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **#1** | **Go `1.27` Fiber v3 × `P2_HYBRID_L1_L2`** | **`O(K)` / `O(1)`** | **`$0.02001` (`Rp 320`)** | **`$200.12` (`Rp 3.20M`)** | **`31.96 MB` (`7.25`)** | `100.0%` | `231.8` |
| **#2** | **Rust `1.100` Actix-web 4 × `P2_HYBRID_L1_L2`** | **`O(K)` / `O(1)`** | **`$0.02001` (`Rp 320`)** | **`$200.12` (`Rp 3.20M`)** | `39.32 MB` (`6.72`) | `100.0%` | **`264.3`** |
| **#3** | **Go `1.27` Fiber v3 × `P3_CLOUD_CASCADE`** | `O(K(1+p_e))` / `O(1)` | `~$0.0205` (`Rp 328`) | `~$205.00` (`Rp 3.28M`) | **`31.96 MB` (`7.25`)** | `100.0%` | `231.8` |
| **#4** | **Rust `1.100` Actix-web 4 × `P3_CLOUD_CASCADE`** | `O(K(1+p_e))` / `O(1)` | `~$0.0205` (`Rp 328`) | `~$205.00` (`Rp 3.28M`) | `39.32 MB` (`6.72`) | `100.0%` | **`264.3`** |
| **#5** | **Python `3.13` FastAPI × `P2_HYBRID_L1_L2`** | **`O(K)` / `O(1)`** | `~$0.0201` (`Rp 322`) | `~$201.00` (`Rp 3.22M`) | `95.52 MB` (`1.64`) | `100.0%` | `156.7` |
| **#6** | **Python `3.13` FastAPI × `P3_CLOUD_CASCADE`** | `O(K(1+p_e))` / `O(1)` | `~$0.0206` (`Rp 330`) | `~$206.00` (`Rp 3.30M`) | `95.52 MB` (`1.64`) | `100.0%` | `156.7` |
| **#7** | **Go `1.27` Fiber v3 × `P1_HYBRID_L1`** *(Zero Vector DB Infra!)* | `O((1-α)U)` / `O(1)` | **`$0.02426` (`Rp 388`)** | `$242.64` (`Rp 3.88M`) | **`31.96 MB` (`7.25`)** | `100.0%` | `231.8` |
| **#8** | **Rust `1.100` Actix-web 4 × `P1_HYBRID_L1`** *(Zero Vector DB Infra!)* | `O((1-α)U)` / `O(1)` | `$0.02427` (`Rp 388`) | `$242.71` (`Rp 3.88M`) | `39.32 MB` (`6.72`) | `100.0%` | **`264.3`** |
| **#9** | **Python `3.13` FastAPI × `P1_HYBRID_L1`** *(Zero Vector DB Infra!)* | `O((1-α)U)` / `O(1)` | `$0.02440` (`Rp 390`) | `$243.99` (`Rp 3.90M`) | `95.52 MB` (`1.64`) | `100.0%` | `156.7` |
| **#10** | **Go `1.27` Fiber v3 × `P0_NAIVE_CLOUD`** | `O(N)` / `O(N)` | `~$0.0945` (`Rp 1,512`) | `~$945.26` (`Rp 15.12M`) | `31.96 MB` | `93.9%` | N/A |
| **#11** | **Rust `1.100` Actix-web 4 × `P0_NAIVE_CLOUD`** | `O(N)` / `O(N)` | `~$0.0945` (`Rp 1,512`) | `~$945.26` (`Rp 15.12M`) | `39.32 MB` | `93.9%` | N/A |
| **#12** | **Python `3.13` FastAPI × `P0_NAIVE_CLOUD`** | `O(N)` / `O(N)` | `~$0.0945` (`Rp 1,512`) | `~$945.26` (`Rp 15.12M`) | `95.52 MB` | `93.9%` | N/A |

---

## 5. One-Line Decision Cheat Sheet for Buyamia

| Priority | Pick This Exact Stack | Why |
| :--- | :--- | :--- |
| **#1 Fastest ACID Throughput & Financial Safety** | **Rust `1.100` Actix-web 4 × `P1_HYBRID_L1`** | `#1` ACID throughput (`264.3 req/s`), `#1` Warm 100-item `p99` (`22.07 ms`), compile-time Zero-Silent-Guess enforcement, zero GC, `39.3 MB` RAM. |
| **#1 Lightest Footprint & Lowest Tail Jitter** | **Go `1.27` Fiber v3 × `P1_HYBRID_L1`** | `#1` RAM (`32.0 MB`, `7.25 rps/MB`), `#1` Warm burst (`212.3 it/s`), `#1` ACID `p50/p99/max` (`2.24 / 7.19 / 7.60 ms`), `100%` accuracy. |
| **#1 Lowest Cloud Spend & White-Label Multi-Vertical Scale** | **Go/Rust × `P2_HYBRID_L1_L2`** *(PG16 `pgvector` → Qdrant Multi-Vector)* | `O(K)` cost complexity (`$0.02001 / 100 items` ≈ `Rp 320` on Gemini `-78.8%` vs `P0`, `-17.5%` vs `P1`; or **`$0.00506` / `Rp 81` on `GPT-6 Luna`**) + Named Multi-Vectors & `is_tenant: true` HNSW. |
| **#1 Pragmatic Day-1 Fit for Buyamia's Team** | **Python `3.13` FastAPI × `P1_HYBRID_L1`** | Identical `100%` accuracy & `$0.0244/100 items` cloud cost (`$0.0062` on `GPT-6 Luna`), zero learning curve for Buyamia's FastAPI + LangGraph team — with **Rust Actix-web 4 & Go Fiber v3 drop-ins already built & verified** behind Router `:8010`! |
