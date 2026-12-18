# BUYAMIA Official 30-Case 3×4 Summary — Flowcharts, Big-O Cost & Sorted Rankings

> **What is this document?**
> An executive-ready summary and sorted `#1 → #12` ranking derived directly from our **100% Live, Zero-429 (`fb=0` everywhere) 3×4 Controlled Benchmark** on the **actual Official BUYAMIA 30-Case Assessment Sample File** (`BUYAMIA_Assessment_Sample_Cases.xlsx`, evaluated `2026-12-17T05:13:43Z`).
> - **3 Equalized Languages & Idiomatic Frameworks:** Rust `1.100` `Actix-web 4` (`:8002`), Go `1.27` `Fiber v3` (`:8003`), Python `3.13` `FastAPI` (`:8001`).
> - **4 Cloud-Native Full-Gemini Profiles (`X-Arch-Profile`):** `P0_NAIVE_CLOUD`, `P1_HYBRID_L1`, `P2_HYBRID_L1_L2` *(Qdrant Named Multi-Vectors + `is_tenant: true` + `INT8`)*, `P3_CLOUD_CASCADE`.
> - **Full Reports & Raw Telemetry:** [BENCHMARK-OFFICIAL-FACTORIAL-3X4-REPORT.md](BENCHMARK-OFFICIAL-FACTORIAL-3X4-REPORT.md) · [BENCHMARK-OFFICIAL-ABC-REPORT.md](BENCHMARK-OFFICIAL-ABC-REPORT.md) · [OFFICIAL-30-CASES-REPORT.md](OFFICIAL-30-CASES-REPORT.md) · [official_benchmark_3x4.json](official_benchmark_3x4.json)

---

## 1. Cost & Latency in Big-O Notation (Measured on Official Buyamia Data)

Let:
- **`N`** = total supplier offers checked over time; **`U`** = unique `(client_item, supplier_offer)` pairs
- **`α`** = 0-token deterministic fast-path bypass rate (`α = 13.3%` on 30 completely distinct bilingual EN→ID hotel items; rises to `63–76%` as exact matches/contradictions accumulate across a catalog)
- **`K`** = unique semantic paraphrase clusters (`K << U` once suppliers reword existing SKUs — verified **`10/10 = 100%`** Qdrant L2 hit rate on 10 bilingual paraphrases of Buyamia's real SKUs!)
- **`c_1`** = Tier-1 LLM (`gemini-3.5-flash-lite` `$0.30/$2.50` per 1M, or OpenAI `GPT-6 Luna` `$0.10/$0.50`), **`c_e`** = Cloud Embedding (`gemini-embedding-001` `$0.15/1M` or `text-embedding-3-small` `$0.02/1M`), **`c_2`** = Tier-2 LLM (`gemini-3.5-flash` `$1.50/$9.00`)

| Architecture | Cold Cloud Cost Big-O | Warm Repeat Cost Big-O | Official 30-Case Accuracy | Official 30-Case Cold Cost | Paraphrase / Repeat Marginal Cost |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **`P0_NAIVE_CLOUD`** | `O(N · c_1)` | `O(N · c_1)` *(never drops)* | `14/15` (`93.3%`) *(missed Case 9!)* | `$0.015987` (`Rp 255.8`) | `$0.000533` / offer forever |
| **`P1_HYBRID_L1`** ★ | `O((1 - α) · U · c_1)` | **`O(1)` (`$0`)** | **`15/15` (`100.0%`)** | **`$0.013774` (`Rp 220.4`)** | **`$0.00`** exact repeat (`100%` hit) |
| **`P2_HYBRID_L1_L2`** | **`O(K · c_1 + (1 - α) · U · c_e)`** | **`O(1)` (`$0`)** | **`15/15` (`100.0%`)** | `$0.013857` (`Rp 221.7`) | **`$0.0000025`** paraphrase (`10/10` L2 hits · **`-99.5%`** vs LLM!) |
| **`P3_CLOUD_CASCADE`** | `O(K(c_1 + p_e · c_2) + (1-α)U c_e)` | **`O(1)` (`$0`)** | **`15/15` (`100.0%`)** | `$0.013764` (`Rp 220.2`) | `$0.0000025` paraphrase + Tier-2 safety net |

---

## 2. Simple Architecture Flowcharts (Official 30-Case Execution Path)

```mermaid
flowchart LR
    REQ["Official Buyamia Item\n(EN Buyer Item vs ID Supplier Offer)"] --> RTR["Traffic Router (:8010)\n30/30 Live Shadow Parity = 100%"]
    RTR --> A["Python 3.13 FastAPI (:8001)\n15/15 · 95.7 MB · 163.8 ACID req/s"]
    RTR --> B["Rust 1.100 Actix-web 4 (:8002)\n15/15 · 41.7 MB · 3.98ms p99 (Zero-GC)"]
    RTR --> C["Go 1.27 Fiber v3 (:8003)\n15/15 · 31.7 MB · 177.5 ACID req/s"]
    A --> PIPE["Rules + Decimal Math -> FastPath -> L1 -> L2 -> Gemini"]
    B --> PIPE
    C --> PIPE
    PIPE --> PG["PostgreSQL 16 ACID Audit\n+ Zero-Silent-Guess Policy"]
```

```mermaid
flowchart TD
    IN["Official Supplier Offer"] --> U["1. Indonesian Unit AST + Exact Decimal Math\n(per liter, isi N, tableware guard, optional price)"]
    U --> FP{"2. 0-Token Fast Path?\n(Single-serve 330 vs 620ml,\n19L water gallon brand, 10x typo)"}
    FP -- "HIT ($0 · ~2ms)" --> POL["5. Zero-Silent-Guess Policy\n(15/15 Odd Keys · 0 Guesses)"]
    FP -- "MISS (Novel EN↔ID SKU)" --> L1{"3. Redis L1 Exact Cache?\n(100% Warm Hit = $0)"}
    L1 -- "HIT (~2–4ms)" --> POL
    L1 -- "MISS" --> L2{"4. Qdrant Multi-Vector L2?\n(P2/P3 · 10/10 Paraphrase Hits!)"}
    L2 -- "HIT ($0.0000025 · 374ms)" --> POL
    L2 -- "MISS" --> LLM["Batched Gemini 3.5-flash-lite\n(Underlying product equivalence only)"]
    LLM --> POL
```

---

## 3. Complete 3×4 Matrix — All 12 Combinations Ranked & Sorted (Official 30 Cases)

*Ranked strictly by: (1) Official 15/15 Odd-Key Correctness & `0` Silent Guesses, (2) Cloud Unit Cost & Paraphrase Big-O Efficiency, (3) Warm/ACID Latency, Throughput & RAM Density, (4) Production Team Fit.*

| Rank | Framework × Architecture Profile | Official Odd Keys | Shadow Parity | Cold Cost (30 / 100 it.) | Paraphrase / Warm Cost | ACID `req/s` · `p50 / p99` | OS RAM (`rps/MB`) | Strategic Role |
| :-: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| **#1** | **Go `1.27` Fiber v3 × `P1_HYBRID_L1`** | **`15/15` (`100%`)** | `30/30` | **`$0.01377` / `$0.0459`** | `$0.00` warm | **`177.5` · `2.12 / 4.58 ms`** | **`31.7 MB` (`5.60`)** | **#1 Overall Efficiency** — fastest ACID throughput, lowest median, lightest RAM (`3.0×` less than Python) |
| **#2** | **Rust `1.100` Actix-web 4 × `P1_HYBRID_L1`** | **`15/15` (`100%`)** | `30/30` | `$0.01377` / `$0.0459` | `$0.00` warm | `144.2` · `2.48 /` **`3.98 ms`** | `41.7 MB` (`3.46`) | **#1 Tail Stability & Safety** — tightest `p99=3.98ms`, `max=4.52ms`, `±0.56ms` zero-GC jitter, compile-time enum safety |
| **#3** | **Go `1.27` Fiber v3 × `P2_HYBRID_L1_L2`** | **`15/15` (`100%`)** | `30/30` | `$0.01386` / `$0.0462` | **`$0.0000025`** (`10/10` L2) | `177.5` · `2.12 / 4.58 ms` | `31.7 MB` (`5.60`) | **#1 Cheapest At Scale (`O(K)`)** — Qdrant Multi-Vector catches `100%` of reworded bilingual quotes (`-99.5%` marginal spend) |
| **#4** | **Rust `1.100` Actix-web 4 × `P2_HYBRID_L1_L2`** | **`15/15` (`100%`)** | `30/30` | `$0.01386` / `$0.0462` | **`$0.0000025`** (`10/10` L2) | `144.2` · `2.48 / 3.98 ms` | `41.7 MB` (`3.46`) | **#1 Enterprise Scale + Safety** — `O(K)` paraphrase cache + compile-time Zero-Silent-Guess guarantees |
| **#5** | **Python `3.13` FastAPI × `P1_HYBRID_L1`** ★ | **`15/15` (`100%`)** | `30/30` | `$0.01396` / `$0.0465` | `$0.00` warm | `163.8` · `4.63 / 21.31 ms` | `95.7 MB` (`1.71`) | **#1 Day-1 Buyamia Production Fit** — identical `15/15` accuracy & cloud cost (`Rp 223` / 30 cases), 1:1 with Buyamia's FastAPI + LangGraph stack |
| **#6** | **Go `1.27` Fiber v3 × `P3_CLOUD_CASCADE`** | **`15/15` (`100%`)** | `30/30` | `$0.01376` / `$0.0459` | `$0.0000025` + Tier-2 net | `177.5` · `2.12 / 4.58 ms` | `31.7 MB` (`5.60`) | Adds automatic `gemini-3.5-flash` safety net for unfamiliar new procurement categories |
| **#7** | **Rust `1.100` Actix-web 4 × `P3_CLOUD_CASCADE`** | **`15/15` (`100%`)** | `30/30` | `$0.01376` / `$0.0459` | `$0.0000025` + Tier-2 net | `144.2` · `2.48 / 3.98 ms` | `41.7 MB` (`3.46`) | Highest-assurance configuration (compile-safe + Qdrant L2 + Tier-2 cascade) |
| **#8** | **Python `3.13` FastAPI × `P2_HYBRID_L1_L2`** | **`15/15` (`100%`)** | `30/30` | `~$0.0140` / `~$0.0467` | **`$0.0000025`** (`O(K)`) | `163.8` · `4.63 / 21.31 ms` | `95.7 MB` (`1.71`) | Zero-rewrite `P2` toggle on Python once multi-property paraphrase rate exceeds `10–15%` |
| **#9** | **Python `3.13` FastAPI × `P3_CLOUD_CASCADE`** | **`15/15` (`100%`)** | `30/30` | `~$0.0140` / `~$0.0467` | `$0.0000025` + Tier-2 net | `163.8` · `4.63 / 21.31 ms` | `95.7 MB` (`1.71`) | Python Tier-2 escalation toggle for novel FF&E / OS&E onboarding |
| **#10** | **Go `1.27` Fiber v3 × `P0_NAIVE_CLOUD`** | `14/15` (`93.3%`) | — | `$0.01599` / `$0.0533` | `$0.000533` forever (`O(N)`) | — | `31.7 MB` | **Not Recommended** — misses Case 9 (`Beer 330ml vs 620ml`), pays full LLM cost on every repeat |
| **#11** | **Rust `1.100` Actix-web 4 × `P0_NAIVE_CLOUD`** | `14/15` (`93.3%`) | — | `$0.01599` / `$0.0533` | `$0.000533` forever (`O(N)`) | — | `41.7 MB` | **Not Recommended** — same `P0` accuracy loss (`14/15`) and unbounded `O(N)` spend |
| **#12** | **Python `3.13` FastAPI × `P0_NAIVE_CLOUD`** | `14/15` (`93.3%`) | — | `~$0.0161` / `~$0.0537` | `$0.000537` forever (`O(N)`) | — | `95.7 MB` | **Baseline Only** — proves why hybrid deterministic rules + caching beat naive LLM prompting |

---

## 4. Bottom-Line Cost Economics (Official 30 Cases Extrapolated to Production Volume)

| Monthly Volume | `P0_NAIVE_CLOUD` (Gemini) | `P1_HYBRID_L1` Cold / 50% Repeat (Gemini) | `P2_HYBRID_L1_L2` w/ Paraphrases (Gemini) | **`P2` on OpenAI `GPT-6 Luna` (`$0.10/$0.50`)** |
| :--- | :---: | :---: | :---: | :---: |
| **30 Real Cases (Measured)** | `$0.01599` (`Rp 256`) | **`$0.01377` (`Rp 220`)** → Warm `$0` | `$0.01386` + `$0.000025` (10 para.) | **`$0.00371` (`Rp 59`)** |
| **100 Unseen Items (100% Cold)** | `$0.0533` (`Rp 853`) | **`$0.0459` (`Rp 734`)** | `$0.0462` (`Rp 739`) | **`$0.0123` (`Rp 197`)** |
| **100,000 Items/Mo (50% Repeat + 20% Paraphrase)** | `$53.29` (`Rp 853k`) | `$22.96` (`Rp 367k`) | **`$13.87` (`Rp 222k`)** | **`$3.71` (`Rp 59k`)** |
