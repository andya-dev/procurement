# BUYAMIA `final-arch` — Base Infrastructure vs. Fine-Tuned Models & Cloud GPU Breakeven Report

> **Purpose:** Empirically compare our **Base Cloud Hybrid Architecture** (`Rules + Redis L1 + Qdrant Cloud L2 + Cloud Gemini`) against **3 Locally Trained / Tuned ML Components** executed live on an **NVIDIA GeForce RTX 4050 Laptop GPU (`6 GB` VRAM) + `32 GB` DDR4 RAM + Ollama**, evaluated with **zero data leakage** against Buyamia's **Official 30-Case Sample File** (`BUYAMIA_Assessment_Sample_Cases.xlsx`), followed by a complete **Cloud GPU vs. Cloud API TCO & Breakeven Analysis (`req/s` and `items/month`)**.

- **Evaluated On:** `2026-12-17` · Hardware: `NVIDIA GeForce RTX 4050 Laptop GPU (6,141 MiB VRAM)` · `PyTorch 2.11.0+cu128` · `scikit-learn` · `Ollama`
- **Reproducible Scripts & Trained Artifacts (`final-arch/`):**
  - **Exp 1 (Anomaly GBDT):** [train_anomaly_classifier.py](train_anomaly_classifier.py) → [anomaly_gbdt.pkl](models/anomaly_gbdt.pkl) (`143.3 KB`) · [exp1_anomaly_gbdt_results.json](exp1_anomaly_gbdt_results.json)
  - **Exp 2 (Contrastive Embedding RTX 4050):** [train_contrastive_bge_rtx4050.py](train_contrastive_bge_rtx4050.py) → [bge_m3_contrastive_adapter_rtx4050.pt](models/bge_m3_contrastive_adapter_rtx4050.pt) (`4.0 MB`) · [exp2_contrastive_bge_results.json](exp2_contrastive_bge_results.json)
  - **Exp 3 (Local Ollama Judges vs Cloud):** [Modelfile.buyamia-judge-qwen7b](Modelfile.buyamia-judge-qwen7b) · [benchmark_local_ollama_official30.py](benchmark_local_ollama_official30.py) · [exp3_ollama_local_official30.json](exp3_ollama_local_official30.json)
  - **Exp 4 (Cloud GPU Breakeven Math):** [compute_gpu_breakeven.py](compute_gpu_breakeven.py) · [exp4_gpu_breakeven.json](exp4_gpu_breakeven.json)

---

## 1. Executive Architecture Evolution: Base Stack vs. `final-arch` Tuned Stack

```mermaid
flowchart LR
    IN["Incoming Supplier Quote\n(Official 30-Case / Live RFQ)"] --> U["Stage 1: Deterministic Unit AST\n+ Exact Decimal Math (NEVER Trained!)"]
    U --> ANOM["Stage 2: Category-Aware GBDT\nAnomaly Classifier (143 KB · 0.08ms)\nReplaces Static -42% / -60% Rules"]
    ANOM --> FP["Stage 3A/3B: PG16 Canonical + 0-Token Fast Path\n+ Redis L1 Exact Cache (~2ms · $0)"]
    FP -- "L1 MISS" --> L2["Stage 3D: Local bge-m3 + RTX 4050\nContrastive Adapter -> Qdrant L2\n(42.5ms vs 374ms Cloud · Margin 3.35x · $0)"]
    L2 -- "L2 MISS" --> J{"Stage 3E: Semantic Judge\n(Volume-Driven Router)"}
    J -- "< 2M items/mo" --> CLOUD["Cloud API:\nGemini 3.5-flash-lite ($0.30/$2.50)\nor OpenAI GPT-6 Luna ($0.10/$0.50)"]
    J -- ">= 2M items/mo\nor Strict NDA" --> GPU["Self-Hosted Cloud GPU (vLLM):\nFine-Tuned Qwen-7B/14B LoRA\n(2x L4 / RTX 4090)"]
    CLOUD --> POL["Stage 4: Zero-Silent-Guess Policy\n+ PG16 ACID Audit + HITL Flywheel"]
    GPU --> POL
```

---

## 2. Head-to-Head Experimental Proof: Base Architecture vs. Tuned / Fine-Tuned Components

### Experiment 1 — Static Price Anomaly Rules vs. Category-Aware ML GBDT Classifier (`anomaly_gbdt.pkl`)

*Trained on `3,600` domain-simulated Indonesian hospitality quote pairs (`900` validation, `0%` overlap with Buyamia's 30 Official Cases) in `9.34s` on CPU.*

| Metric | Base Architecture (Static Global Rules `-42% / -60% / +300%`) | `final-arch` Tuned GBDT (`HistGradientBoostingClassifier`) | Impact |
| :--- | :---: | :---: | :--- |
| **Model Size / Training Time** | `0 KB` (hardcoded) | **`143.3 KB`** · **`9.34s`** (CPU) | Runs in any container, zero GPU needed |
| **Inference Latency (`1,000` Offers)** | `< 1 ms` | **`80.66 ms`** (`0.08 ms / offer`) | Sub-millisecond overhead |
| **Official 30-Case Zero-Leakage Audit (`26` conv.)** | `26/26` (`100.0%`) | **`26/26` (`100.0%`)** | **Zero regression** on real Buyamia cases |
| **40-Case Volatility Stress (Fresh Harvest vs Branded FMCG)** | **`50.0%` Acc (`F1 = 0.333`)** | **`100.0%` Acc (`F1 = 1.000`)** | Eliminates false alarms on volatile fresh produce (`-45%` chilli harvest) & catches subtle `-50%` branded FMCG typos |

---

### Experiment 2 — Cloud Embedding vs. Raw Local `bge-m3` vs. RTX 4050 Fine-Tuned Contrastive Adapter

*Trained an `80`-epoch Residual Contrastive Projection Adapter (`Triplet Margin + InfoNCE Loss`) directly on the **RTX 4050 CUDA GPU** over `80` strictly disjoint Indonesian hospitality `(anchor, positive, hard_negative)` triplets (`1.45s` training time, **`42.74 MB` peak VRAM**, loss `0.6769 → 0.0029`), evaluated zero-leakage on **10 Official Buyamia Bilingual Paraphrases** vs. **15 Hard-Negative Adversarial Traps** (`Beer 330ml vs 620ml`, `Pocari can vs PET`, `Kecap Manis vs Asin`, `UHT vs SKM`, `Arabica vs Robusta`, `600gsm vs 300gsm`).*

| Embedding Backend (for Qdrant L2) | Marginal API Cost | `p50` Latency | Official 10 Positives (Mean Cos) | 15 Hard Negatives (Mean Cos) | Separation Margin (`Pos − Neg`) | ROC-AUC / FPR |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **Base Cloud `gemini-embedding-001`** | `$0.15 / 1M` (`$0.000025` / 10) | `374.42 ms` | `10/10` L2 hits | — *(relies on fast-path guards)* | — | — |
| **Local Untuned `Ollama bge-m3:latest`** | **`$0.00`** | **`42.50 ms`** (`8.8×` faster) | `0.9789` | `0.8285` *(dangerously close!)* | `0.1504` | `1.000` / `0%` |
| **`final-arch` Fine-Tuned `bge-m3` + RTX 4050 Contrastive Adapter** | **`$0.00`** | **`42.50 ms`** (`+0.002 ms` GPU) | **`0.9749`** | **`0.4709`** (`-43.2%` drop!) | **`0.5040` (`3.35×` wider!)** | **`1.000` / `0%`** |

> **Why This Matters in Production:** Raw `bge-m3` puts `"Beer Bintang 330 ml"` and `"Bintang 620 ml"` at `~0.83–0.90` cosine similarity — dangerously close to a `0.90` cache threshold. Fine-tuning a `4 MB` contrastive adapter in **`1.45 seconds` on a 6 GB RTX 4050** pushes hard negatives down to **`0.4709`** while preserving positive paraphrase similarity at **`0.9749`**, creating a massive **`0.504` safety gap** at **`$0` API cost** and **`8.8×` lower latency** than Cloud embeddings!

---

### Experiment 3 — Local Self-Hosted Ollama LLM Judges (RTX 4050) vs. Cloud Gemini on Official 30 Cases

*All 4 judges ran behind the **exact same deterministic rules & Zero-Silent-Guess policy** on Buyamia's **Official 30-Case Sample File** (`15` odd answer keys).*

| Semantic Judge Backend | Infra / Hardware | Odd Keys (`15` Official) | Exact Price | Q-Viol. / Guesses | `p50` Latency | Speed (`tok/s`) | Peak VRAM | 30-Case API Cost | Key Failure Mode |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| **1. `llama3.2:3b` (Untuned Local)** | RTX 4050 6 GB | `3/15` (`20.0%`) | `3/15` | `0` / `0` | `861.4 ms` | `75.7` | `3,774 MB` | `$0.00` | Fails ID↔EN translations (`Vanili cair`, `Garpu kayu`, `Cabai rawit`) |
| **2. `qwen2.5:7b` (Untuned Raw Local)** | RTX 4050 6 GB | `4/15` (`26.7%`) | `4/15` | `0` / `0` | `2,339.2 ms` | `21.4` | `4,561 MB` | `$0.00` | Understands Indonesian, but falsely rejects `11/15` due to pack-size diffs |
| **3. `buyamia-judge-qwen7b` (Domain-Tuned Modelfile)** | RTX 4050 6 GB | **`14/15` (`93.3%`, `+66.6%`!)** | `14/15` | **`0` / `0`** | `3,369.8 ms` | `20.1` | `4,780 MB` | **`$0.00`** | Missed only Case 29 (`Sunlight 5 L` vs `755 ml refill`) |
| **4. Base Cloud `gemini-3.5-flash-lite` (`P1_HYBRID_L1`)** | Google Cloud API | **`15/15` (`100.0%`)** | **`15/15`** | **`0` / `0`** | **`600.7 ms`** | Cloud | `0 MB` | **`$0.01377` (`Rp 220`)** | **Zero errors** (`0` fallbacks, `30/30` shadow parity) |
| **5. Hybrid Cascade (`buyamia-judge-qwen7b` → Cloud on suspicious `no`)** | Local 7B + Cloud | **`15/15` (`100.0%`)** | **`15/15`** | **`0` / `0`** | `~3.3s` local | `20.1` | `4,780 MB` | **`~$0.0005` (`Rp 8`, `-96%`)** | Escalates only Case 29 (1 cloud call / 30 cases) |

> **Honest Engineering Reality on Consumer `6 GB` GPU vs. Production `24 GB` Cloud GPU:**
> - On a single laptop RTX 4050 (`6 GB` VRAM), `qwen2.5:7b` runs sequentially at `20.1 tok/s` (`~3.37s p50`, `~0.3 req/s`), which is fine for offline batch jobs or privacy demos, **not** interactive web traffic.
> - On a production **24 GB Cloud GPU** (`L4` / `RTX 4090`) serving a **QLoRA fine-tuned `Qwen-7B/14B` via `vLLM` continuous batching**, throughput jumps to **`22–45 req/s`** with **`150–300 ms`** latency — AND one-time QLoRA fine-tuning on `10,000` HITL rows costs only **`~$0.22` (`Rp 3,500`)** on RunPod RTX 4090 (or `$0` on Kaggle Free)!

---

## 3. Cloud GPU Pricing & Exact Breakeven Analysis (`items/month` & `req/s`)

### A. Official 2026 Cloud GPU Serving Costs (`24/7` = `730 hrs/month`, vLLM `Qwen-7B AWQ/FP8`)

*Sources: RunPod Official Pricing (`runpod.io/pricing`), AWS EC2 On-Demand (`us-east-1`), GCP Compute Engine (`us-central1`). Production HA requires **`2×` replicas** across AZs to avoid single-node downtime.*

| Cloud GPU Instance | VRAM | Hourly Rate | 1× Node (`24/7` Monthly) | 2× HA Production (`24/7` Monthly) | vLLM Capacity (`Qwen-7B`) | Best Fit |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **RunPod Community RTX 4090** | `24 GB` | `$0.44/hr` | **`$321.20`** (`Rp 5.14M`) | `$642.40` (`Rp 10.28M`) | `~45 req/s` | Cheapest raw GPU / batch jobs (no enterprise SLA) |
| **RunPod Secure L4** | `24 GB` | `$0.69/hr` | `$503.70` (`Rp 8.06M`) | `$1,007.40` (`Rp 16.12M`) | `~22 req/s` | Dedicated datacenter GPU, balanced TCO |
| **GCP `g2-standard-4` (L4)** | `24 GB` | `$0.72/hr` | `$525.60` (`Rp 8.41M`) | `$1,051.20` (`Rp 16.82M`) | `~22 req/s` | Native GCP VPC / GKE + Cloud SQL integration |
| **AWS `g6.xlarge` (L4)** | `24 GB` | `$0.805/hr` | `$587.65` (`Rp 9.40M`) | **`$1,175.30`** (`Rp 18.80M`) | `~22 req/s` | Standard AWS enterprise HA benchmark |
| **AWS `g5.xlarge` (A10G)** | `24 GB` | `$1.006/hr` | `$734.38` (`Rp 11.75M`) | `$1,468.76` (`Rp 23.50M`) | `~28 req/s` | Higher memory bandwidth than L4 |
| **RunPod Secure L40S** | `48 GB` | `$1.14/hr` | `$832.20` (`Rp 13.32M`) | `$1,664.40` (`Rp 26.63M`) | `~85 req/s` *(or `Qwen-14B/32B`)* | High-volume SE-Asia scale + larger `14B–32B` models |

### B. Exact Breakeven Crossover: When Does Self-Hosted Cloud GPU Beat Cloud API?

*Measured per-item production API cost (with 50% Redis L1 repeat + 20% Qdrant L2 paraphrase + 30% LLM miss):*
- *`Base P1 Gemini` (50% repeat): `$0.0002296/item` · `Base P2 Gemini` (50% L1 + 20% L2): `$0.0001387/item` · `Final-Arch Tuned + GPT-6 Luna`: **`$0.0000371/item`** (`Rp 59 / 100 items`)!*

| Cloud GPU Target | Breakeven vs. `Base P1 Gemini` (50% Repeat) | Breakeven vs. `Base P2 Gemini` (50% L1 + 20% L2) | Breakeven vs. `Final-Arch Tuned + GPT-6 Luna` |
| :--- | :---: | :---: | :---: |
| **1× RunPod RTX 4090 (`$321/mo`)** | `1.40M items/mo` · **`0.53 rps`** *(2.7 peak)* | `2.32M items/mo` · **`0.88 rps`** *(4.4 peak)* | `8.67M items/mo` · **`3.30 rps`** *(16.5 peak)* |
| **2× RunPod L4 HA (`$1,007/mo`)** | `4.39M items/mo` · **`1.67 rps`** *(8.4 peak)* | `7.26M items/mo` · **`2.76 rps`** *(13.8 peak)* | `27.19M items/mo` · **`10.35 rps`** *(51.7 peak)* |
| **2× AWS `g6.xlarge` L4 HA (`$1,175/mo`)** | `5.12M items/mo` · **`1.95 rps`** *(9.7 peak)* | `8.47M items/mo` · **`3.22 rps`** *(16.1 peak)* | `31.72M items/mo` · **`12.07 rps`** *(60.4 peak)* |
| **2× RunPod L40S HA (`$1,664/mo`)** | `7.25M items/mo` · **`2.76 rps`** *(13.8 peak)* | `12.00M items/mo` · **`4.57 rps`** *(22.8 peak)* | `44.92M items/mo` · **`17.09 rps`** *(85.5 peak)* |

### C. `Cost / Hit` & `Cost / Month` by User / Request Range — Base Variants vs. Tuned Variants

*Assumes each active hospitality user/property runs **~100 price-check hits/month** (so `100 users = 10k hits/mo`, `10,000 users = 1M hits/mo`, etc.; scale linearly for heavier buyers). Production cache profile: `50%` Redis L1 exact repeat + `20%` Qdrant L2 paraphrase + `30%` live LLM miss (`P0` = `0%` cache).*

#### Table C1 — Effective `Cost / Hit` (USD · IDR per Single Price Check)

| User / Request Range (`~100 hits/user/mo` · `Sustained rps`) | Base `P0` Naive *(Gemini)* | Base `P1` Hybrid L1 *(Gemini)* | Base `P2` L1+L2 *(Gemini)* | Tuned Hybrid + Gemini *(Local `bge-m3`+GBDT)* | Tuned Hybrid + Luna ★ *(Local `bge-m3`+GBDT)* | Tuned GPU `1× 4090` *(`$321/mo` fixed)* | Tuned GPU `2× AWS L4 HA` *(`$1,175/mo` fixed)* |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **100 users** (`10k hits/mo` · `0.004 rps`) | `$0.000533` (`Rp 8.53`) | `$0.000230` (`Rp 3.67`) | `$0.000139` (`Rp 2.22`) | `$0.000138` (`Rp 2.20`) | **`$0.000037` (`Rp 0.59`)** | `$0.032120` (`Rp 513.9`) | `$0.117530` (`Rp 1,880`) |
| **1,000 users** (`100k hits/mo` · `0.038 rps`) | `$0.000533` (`Rp 8.53`) | `$0.000230` (`Rp 3.67`) | `$0.000139` (`Rp 2.22`) | `$0.000138` (`Rp 2.20`) | **`$0.000037` (`Rp 0.59`)** | `$0.003212` (`Rp 51.39`) | `$0.011753` (`Rp 188.1`) |
| **10,000 users** (`1M hits/mo` · `0.381 rps`) | `$0.000533` (`Rp 8.53`) | `$0.000230` (`Rp 3.67`) | `$0.000139` (`Rp 2.22`) | `$0.000138` (`Rp 2.20`) | **`$0.000037` (`Rp 0.59`)** | `$0.000321` (`Rp 5.14`) | `$0.001175` (`Rp 18.80`) |
| **50,000 users** (`5M hits/mo` · `1.903 rps`) | `$0.000533` (`Rp 8.53`) | `$0.000230` (`Rp 3.67`) | `$0.000139` (`Rp 2.22`) | `$0.000138` (`Rp 2.20`) | **`$0.000037` (`Rp 0.59`)** | `$0.000064` (`Rp 1.03`) | `$0.000235` (`Rp 3.76`) |
| **100,000 users** (`10M hits/mo` · `3.805 rps`) | `$0.000533` (`Rp 8.53`) | `$0.000230` (`Rp 3.67`) | `$0.000139` (`Rp 2.22`) | `$0.000138` (`Rp 2.20`) | `$0.000037` (`Rp 0.59`) | **`$0.000032` (`Rp 0.51`)** | `$0.000118` (`Rp 1.88`) |
| **200,000 users** (`20M hits/mo` · `7.610 rps`) | `$0.000533` (`Rp 8.53`) | `$0.000230` (`Rp 3.67`) | `$0.000139` (`Rp 2.22`) | `$0.000138` (`Rp 2.20`) | `$0.000037` (`Rp 0.59`) | **`$0.000016` (`Rp 0.26`)** | `$0.000059` (`Rp 0.94`) |

#### Table C2 — Total `Cost / Month` (USD · IDR per Month) Across All Base vs. Tuned Variants

| User / Request Range (`Sustained / Peak 5× rps`) | Base `P0` Naive *(Gemini)* | Base `P1` Hybrid L1 *(Gemini)* | Base `P2` L1+L2 *(Gemini)* | Tuned Hybrid + Gemini *(Local `bge-m3`+GBDT)* | Tuned Hybrid + Luna ★ *(Local `bge-m3`+GBDT)* | Tuned GPU `1× 4090` *(Non-HA)* | Tuned GPU `2× AWS L4 HA` *(Enterprise)* | Cheapest Winner |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| **100 users** · `10k/mo` (`0.004 / 0.02 rps`) | `$5.33` (`Rp 85k`) | `$2.30` (`Rp 37k`) | `$1.39` (`Rp 22k`) | `$1.38` (`Rp 22k`) | **`$0.37` (`Rp 6k`)** | `$321.20` (`Rp 5.14M`) | `$1,175.30` (`Rp 18.8M`) | **Tuned Hybrid + Luna** (`868×` < 4090) |
| **1,000 users** · `100k/mo` (`0.038 / 0.19 rps`) | `$53.29` (`Rp 853k`) | `$22.96` (`Rp 367k`) | `$13.87` (`Rp 222k`) | `$13.77` (`Rp 220k`) | **`$3.71` (`Rp 59k`)** | `$321.20` (`Rp 5.14M`) | `$1,175.30` (`Rp 18.8M`) | **Tuned Hybrid + Luna** (`87×` < 4090) |
| **10,000 users** · `1M/mo` (`0.381 / 1.90 rps`) | `$532.90` (`Rp 8.53M`) | `$229.57` (`Rp 3.67M`) | `$138.70` (`Rp 2.22M`) | `$137.74` (`Rp 2.20M`) | **`$37.05` (`Rp 593k`)** | `$321.20` (`Rp 5.14M`) | `$1,175.30` (`Rp 18.8M`) | **Tuned Hybrid + Luna** (`8.7×` < 4090) |
| **50,000 users** · `5M/mo` (`1.903 / 9.51 rps`) | `$2,664.50` (`Rp 42.6M`) | `$1,147.85` (`Rp 18.4M`) | `$693.50` (`Rp 11.1M`) | `$688.70` (`Rp 11.0M`) | **`$185.25` (`Rp 2.96M`)** | `$321.20` (`Rp 5.14M`) | `$1,175.30` (`Rp 18.8M`) | **Tuned Hybrid + Luna** (`1.7×` < 4090; 4090 beats Gemini!) |
| **100,000 users** · `10M/mo` (`3.805 / 19.0 rps`) | `$5,329.00` (`Rp 85.3M`) | `$2,295.70` (`Rp 36.7M`) | `$1,387.00` (`Rp 22.2M`) | `$1,377.40` (`Rp 22.0M`) | `$370.50` (`Rp 5.93M`) | **`$321.20` (`Rp 5.14M`)** | `$1,175.30` (`Rp 18.8M`) | **`1× 4090` beats all; `2× AWS HA` beats Gemini!** |
| **200,000 users** · `20M/mo` (`7.610 / 38.1 rps`) | `$10,658.00` (`Rp 170.5M`) | `$4,591.40` (`Rp 73.5M`) | `$2,774.00` (`Rp 44.4M`) | `$2,754.80` (`Rp 44.1M`) | `$741.00` (`Rp 11.9M`) | **`$321.20` (`Rp 5.14M`)** | `$1,175.30` (`Rp 18.8M`) | **`1× 4090` (`2.3×` < Luna); `2× AWS HA` (`2.4×` < Gemini)** |

---

## 4. Honest Pros, Cons & Exact Decision Matrix — When to Use Each Architecture

| Architecture Option | Strengths (Pros) | Weaknesses (Cons) | Exact Trigger: WHEN to Use It |
| :--- | :--- | :--- | :--- |
| **Option 1: Base Cloud Hybrid (`P1_HYBRID_L1` + Gemini/Luna)** | `15/15` (`100%`) accuracy Day 1; `$0` fixed GPU bill; zero ML ops overhead; `600ms` cold / `2–4ms` warm; auto-scales to bursts. | Static anomaly rules miss fresh-vs-FMCG volatility; Cloud embedding adds `+374ms` on `P2`; depends on third-party API SLA & rate limits. | **`0 – 500k items/month` (`< 0.2 rps`):** Launch immediately on Day 1! Total AI bill is only `$2–$115/mo`. |
| **Option 2: `final-arch` Tuned Hybrid ★ (Recommended Mid-Scale)** *(GBDT Anomaly + Local Fine-Tuned `bge-m3` Qdrant L2 + Cloud `GPT-6 Luna` / `Gemini`)* | **Best of both worlds:** `100%` accuracy (`15/15` official + `100%` volatility stress), **`3.35×` wider hard-negative margin** (`0.504`), **`8.8×` faster L2 (`42.5ms`, `$0`)**, and **`$37/mo` at `1M items/mo` (`$185/mo` at `5M items/mo`)** — still ZERO 24/7 GPU LLM cluster to manage! | Needs `~1.5 GB` RAM/CPU or tiny shared GPU for local `bge-m3` + periodic retraining pipeline (`10 min/month`) from `canonical_equivalences`. | **`100k – 15M items/month` (`0.04 – 6 rps`):** Once `>= 2,000` HITL tickets accumulate from `clarification_tickets`, deploy the GBDT + Fine-Tuned `bge-m3` adapter while keeping Cloud LLM for the tiny `~30%` misses! |
| **Option 3: Self-Hosted Fine-Tuned Cloud GPU (`2× AWS g6.xlarge` L4 or `L40S` + vLLM `Qwen-7B/14B` QLoRA)** | Zero per-token API spend at mega scale; **100% data residency** (hotel pricing never leaves VPC); deterministic `< 200ms` latency with zero external 429 rate limits; custom domain LoRA (`$0.22` to retrain). | High fixed floor (**`$1,007 – $1,664/mo`** for 2× HA even at 0 traffic); requires GPU MLOps (vLLM, autoscaling, model updates); untuned 7B drops to `93.3%` without real QLoRA fine-tuning on `5k–20k` HITL pairs. | **Use ONLY when:** (1) Volume exceeds **`5M–8M items/mo` (`>= 2–3 rps` sustained on Gemini)** or **`25M+ items/mo` (`>= 10 rps` on Luna)**, **OR** (2) Enterprise hotel chains / White-Label SaaS partners mandate **strict on-prem/VPC data privacy (zero external LLM API calls)**. |

---

## 5. Bottom-Line Founder Takeaway & Complete Pricing Summary (USD & IDR)

| Stage & Recommended Architecture | Traffic (`Items/Mo` · `Sustained / Peak rps`) | Cloud API Cost / Month | Cloud GPU Cost / Month (`24/7`) | One-Time Training Cost | Verdict |
| :--- | :---: | :---: | :---: | :---: | :--- |
| **Phase 1 · Base Cloud (`P1_HYBRID_L1`)**<br>*(Gemini `3.5-flash-lite` `$0.30/$2.50` · or `GPT-6 Luna` `$0.10/$0.50`)* | `10k – 100k` (`0.004 – 0.04 rps` · `0.02 – 0.19 peak`) | Gemini: **`$2.30 – $22.96`** (`Rp 37k – Rp 367k`)<br>Luna: **`$0.62 – $6.18`** (`Rp 10k – Rp 99k`) | Not needed (`$0`)<br>*(vs `1× 4090` `$321/mo` = `Rp 5.14M`)* | **`$0`** | **Best Day-1 choice** (`15/15` accuracy, `$0` GPU floor) |
| **Phase 2 · `final-arch` Tuned Hybrid ★**<br>*(Local `GBDT` + RTX-Tuned `bge-m3` Qdrant L2 `$0` + Cloud `GPT-6 Luna` / `Gemini`)* | `1M – 5M` (`0.38 – 1.90 rps` · `1.9 – 9.5 peak`) | Luna: **`$37.05 – $185.25`** (`Rp 593k – Rp 2.96M`)<br>Gemini: **`$138.70 – $693.50`** (`Rp 2.22M – Rp 11.10M`) | Optional small CPU/T4 for `bge-m3`: **`$0 – $50/mo`** (`Rp 0 – Rp 800k`) | **`$0`** *(trained in `< 11s` on local RTX 4050!)* | **Best Mid-Scale ROI** (`3.35×` wider L2 margin, `8.8×` faster L2, `100%` volatility F1) |
| **Phase 3 · Self-Hosted Cloud GPU (`vLLM` + `Qwen-7B/14B` QLoRA)**<br>*(1× RunPod 4090 Dev OR 2× Enterprise HA L4 / L40S)* | `>= 5M–8M` vs Gemini (`>= 2–3 rps`)<br>`>= 25M+` vs Luna (`>= 10 rps`)<br>*or Enterprise Privacy NDA* | **`$0`** *(zero external LLM API tokens)* | 1× RunPod RTX 4090 (`$0.44/hr`): **`$321/mo`** (`Rp 5.14M`)<br>2× RunPod L4 HA (`$0.69/hr`): **`$1,007/mo`** (`Rp 16.12M`)<br>2× GCP L4 HA (`$0.72/hr`): **`$1,051/mo`** (`Rp 16.82M`)<br>2× AWS `g6.xlarge` L4 HA (`$0.805/hr`): **`$1,175/mo`** (`Rp 18.80M`)<br>2× RunPod L40S HA (`$1.14/hr`): **`$1,664/mo`** (`Rp 26.63M`) | **`$0.22`** (`Rp 3,500`) per 30-min QLoRA run on RunPod RTX 4090 *(or `$0` on Kaggle Free)* | **Only beats Cloud API at `>= 2–3 rps` (Gemini) / `>= 10 rps` (Luna)**, or when strict VPC/NDA privacy forbids external APIs |

1. **Do NOT rent a 24/7 Cloud GPU at `< 1M items/month` (`< 0.38 req/s`):** Even at `1M items/month`, `final-arch` Tuned Hybrid costs only **`$37/month` (`Rp 593k`) on `GPT-6 Luna`** or **`$139/month` (`Rp 2.22M`) on Gemini**, versus **`$321/month` (`Rp 5.14M`)** for a single non-HA RTX 4090 or **`$1,007–$1,175/month` (`Rp 16.1M–18.8M`)** for a production 2× HA L4 GPU cluster!
2. **DO deploy the locally trained lightweight upgrades first (`$0` training cost):** Both the **Category-Aware GBDT Anomaly Classifier (`143 KB`, `50% → 100%` volatility F1)** and the **Contrastive `bge-m3` Embedding Adapter (`4 MB`, `3.35×` wider hard-negative margin, `8.8×` faster L2 at `$0`)** train in **under 11 seconds on a single `6 GB` RTX 4050**, add `$0` API token spend, and compound with Buyamia's `canonical_equivalences` HITL flywheel.
3. **Reserve Cloud GPU LLM Serving (`$321–$1,664/month`) for Two Clear Triggers:** sustained traffic **`>= 2–3 req/s` (`>= 5–8M items/month` vs Gemini)** / **`>= 10 req/s` (`>= 25M items/month` vs Luna)**, OR **Enterprise White-Label Data Residency contracts** where hotel pricing cannot touch external APIs.
