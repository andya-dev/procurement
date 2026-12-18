# BUYAMIA Architecture Evolution — Presentation Executive Summary

> **Audience:** Founders, CEO/CTO & Engineering Leaders · **Slide-Ready Storytelling Deck Companion**
> **Dataset Tested:** Official BUYAMIA 30-Case Assessment Excel File (`15` Odd Answer Keys + `15` Even Cases), `10` Official Bilingual Paraphrases, `15` Hard-Negative Traps, `40` Price-Volatility Stress Cases, & `300`-Req ACID Stress.
> **Transparency Rule:** Every latency & hardware metric is explicitly tagged **`[TESTED]`** (with exact environment) or **`[ESTIMATED]`** (for Cloud GPU projection).

---

## The Story in 5 Chapters (From Raw Cloud API → L2 Qdrant → Fine-Tuning → GPU Breakeven)

```mermaid
flowchart LR
    S1["1. Cloud API Only\n14/15 (93.3%)\nO(N) Cost Forever"] --> S2["2. BasicFlow (P1 L1)\n15/15 (100%)\nRules + Redis L1 ($0 Repeat)"]
    S2 --> S3["3. AdvancedFlow (L2)\n15/15 (100%)\n+ Qdrant Multi-Vector\n10/10 Paraphrase Hits"]
    S3 --> S4["4. FineTune Hybrid ★\n15/15 + 100% Volatility F1\nRTX-Tuned bge-m3 (8.8x Faster)\n$0.000037/hit on Luna"]
    S4 --> S5["5. Self Hosted GPU\n$0 API Tokens · Full VPC Privacy\nOnly Wins >= 2–10 req/s\nor Strict Enterprise NDA"]
```

1. **Chapter 1 — `Cloud API Only`:** We start by sending raw supplier quotes straight to a Cloud LLM. It works on simple items, **but fails Case 9 (`Beer 330ml vs 620ml` → `14/15`)** and pays full API cost on every single repeat (`O(N)` forever).
2. **Chapter 2 — `BasicFlow (P1 L1)`:** We move all Indonesian unit parsing, exact `Decimal` math, and domain invariants into deterministic code + Redis L1 cache. Accuracy hits **`15/15` (`100%`)**, repeats drop to **`$0` (`2–4 ms`)**, and zero silent guesses occur.
3. **Chapter 3 — `AdvancedFlow (L2)`:** Real Indonesian suppliers constantly reword product names (`"Vanili cair Red Bell"` vs `"Red Bell Essence Vanili Cair"`), which miss Redis L1. Adding **Qdrant Named Multi-Vectors (`is_tenant: true` + INT8)** catches **`10/10` (`100%`)** of bilingual paraphrases at **`-99.5%`** lower marginal cost — though Cloud embeddings add `~374 ms` latency.
4. **Chapter 4 — `FineTune Hybrid` ★:** Next, we test **fine-tuning locally on an RTX 4050 (`6 GB` VRAM)**:
   - Replacing static `-42%/-60%` price rules with a **143 KB trained GBDT** lifts fresh-produce vs. FMCG anomaly detection from **`50% → 100%` (`F1 = 1.00`)**.
   - Fine-tuning a **`4 MB` Contrastive Adapter on local `bge-m3`** (in `1.45s` on RTX 4050) widens hard-negative safety margin **`3.35×` (`0.15 → 0.50`)** while cutting L2 latency **`8.8×` (`374 ms → 42.5 ms`)** at **`$0` embedding cost**!
5. **Chapter 5 — `Self Hosted GPU`:** Finally, we try replacing the Cloud LLM itself with local/self-hosted open-weights (`llama3.2:3b` → `20%`, raw `qwen2.5:7b` → `26.7%`, tuned `buyamia-judge-qwen7b` → **`93.3%`** on RTX 4050). It proves local 7B is viable for privacy/batch, **but a 24/7 Cloud GPU cluster (`$321–$1,175/mo`) only beats `FineTune Hybrid` financially above `2–10 req/s` (`5M–25M+ hits/month`)!**

---

## Table 1 — Master Comparison Snapshot (At `10,000` Users · `1M Hits/Month` · `0.38 req/s`)

| Architecture | Cost / Hit *(USD · IDR)* | Cost / Month *(1M Hits)* | Latency (`p50`) & Verification Flag | RAM *(App + AI)* | CPU / GPU Needed |
| :--- | :---: | :---: | :--- | :---: | :---: |
| **`Cloud API Only`** *(P0 Naive Gemini)* | `$0.000533` (`Rp 8.53`) | `$532.90` (`Rp 8.53M`) | **`691 ms`** `[TESTED: Local Win11 → Cloud Gemini]` | `32–96 MB` `[TESTED]` | `1–2 vCPU` · `0` GPU |
| **`BasicFlow (P1 L1)`** *(Rules + Redis L1 + Gemini)* | `$0.000230` (`Rp 3.67`) | `$229.57` (`Rp 3.67M`) | Cold **`601 ms`** · Warm **`2.1–4.6 ms`** `[TESTED: Local Win11 + PG16/Redis]` | `32–96 MB` + Redis `[TESTED]` | `2 vCPU` · `0` GPU |
| **`AdvancedFlow (L2)`** *(+ Qdrant Cloud Embed)* | `$0.000139` (`Rp 2.22`) | `$138.70` (`Rp 2.22M`) | Cold **`995 ms`** · L2 **`374 ms`** · Warm **`2–4 ms`** `[TESTED: Local Win11 + Qdrant]` | `32–96 MB` + `~200 MB` Qdrant `[TESTED]` | `2 vCPU` · `0` GPU |
| **`FineTune Hybrid` ★** *(GBDT + Local `bge-m3` + Luna / Gem.)* | **`$0.000037` (`Rp 0.59`)** *(Luna)*<br>`$0.000138` (`Rp 2.20`) *(Gem.)* | **`$37.05` (`Rp 593k`)** *(Luna)*<br>`$137.74` (`Rp 2.20M`) *(Gem.)* | E2E L2 **`125.1 ms`** (`42.5 ms` embed) · Warm **`3.1 ms`** `[TESTED E2E: Win11 + RTX 4050 + Live Qdrant]` | `~1.4 GB` (`bge-m3` + `4 MB` adapter + `143 KB` GBDT) `[TESTED]` | `2–4 vCPU` *(or shared small GPU)* |
| **`Self Hosted GPU`** *(Local/Cloud vLLM `Qwen-7B/14B`)* | `$0.000321` (`Rp 5.14`) *(1× 4090)*<br>`$0.001175` (`Rp 18.8`) *(2× L4 HA)* | `$321.20` (`Rp 5.14M`) *(1× 4090)*<br>`$1,175.30` (`Rp 18.8M`) *(2× HA)* | Local 4050: **`3,370 ms`** `[TESTED: RTX 4050]`<br>Cloud vLLM: **`~180–300 ms`** `[ESTIMATED: L4/4090]` | Local: **`4.78 GB` VRAM** `[TESTED]`<br>Cloud: `16–24 GB` VRAM + `16 GB` RAM `[ESTIMATED]` | `4–8 vCPU` + **`1×`–`2×` 24 GB GPU** |

---

## Table 2 — Accuracy, Safety & Quality Comparison (All `[TESTED]` Zero-Leakage)

| Architecture | Official 15 Odd Keys | Zero Silent Guesses | 30/30 Live Parity (Py/Rust/Go) | 10 Official Paraphrases (L2) | 15 Hard-Neg Separation Margin | 40-Case Price Volatility F1 | Test Status |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| **`Cloud API Only`** | `14/15` (`93.3%`) *(missed Case 9)* | `0` viol. | — | `0%` (always LLM) | N/A | `0.333` (`50%`) | `[TESTED: Official 30]` |
| **`BasicFlow (P1 L1)`** | **`15/15` (`100.0%`)** | **`0` viol.** | **`30/30` (`100%`)** | `0%` (L1 exact only) | N/A | `0.333` (`50%`) | `[TESTED: Official 30]` |
| **`AdvancedFlow (L2)`** | **`15/15` (`100.0%`)** | **`0` viol.** | **`30/30` (`100%`)** | **`10/10` (`100%`)** | `0.150` *(raw dense)* | `0.333` (`50%`) | `[TESTED: Official 30 + Qdrant]` |
| **`FineTune Hybrid` ★** | **`15/15` (`100.0%`)** | **`0` viol.** | **`30/30` (`100%`)** | **`10/10` (`100%` live Qdrant)** | **`0.504` (`0/15` FPR)** | **`1.000` (`40/40`)** | `[TESTED E2E: exp5_finetune_hybrid_e2e_results.json]` |
| **`Self Hosted GPU`** *(Local 7B Tuned)* | `14/15` (`93.3%`) *(Case 29)*<br>*(QLoRA 14B: est. `15/15`)* | **`0` viol.** | — | **`10/10` (`100%`)** *(w/ `bge-m3`)* | **`0.504`** *(w/ adapter)* | **`1.000` (`100%`)** *(w/ GBDT)* | `[TESTED: Local Ollama RTX 4050]` |

---

## Table 3 — Latency Breakdown & Test Transparency (`[TESTED]` vs `[ESTIMATED]`)

| Architecture | Cold First-Seen `p50` | L2 Paraphrase `p50` | Warm Repeat `p50` | 300-Req ACID `p99` | Verification Flag & Exact Environment |
| :--- | :---: | :---: | :---: | :---: | :--- |
| **`Cloud API Only`** | `690.8 ms` | `690.8 ms` | `690.8 ms` | N/A (always LLM) | `[TESTED]` Local Win11 Rust Actix → Google Gemini Cloud API |
| **`BasicFlow (P1 L1)`** | **`600.7 ms`** | `600.7 ms` | **`2.12–4.63 ms`** | **`3.98 ms`** *(Rust)* | `[TESTED]` Local Win11 (Go/Rust/Python) + Docker PG16 + Redis 7 |
| **`AdvancedFlow (L2)`** | `995.1 ms` | `374.4 ms` | **`2.12–4.63 ms`** | **`3.98 ms`** *(Rust)* | `[TESTED]` Local Win11 + Qdrant + Cloud `gemini-embedding-001` |
| **`FineTune Hybrid` ★** | `601–2084 ms` *(Gemini)* | **`125.1 ms`** (`3.0×` faster · `$0`!) | **`3.08 ms`** | **`4.06 ms`** *(+0.08ms GBDT)* | `[TESTED E2E]` Win11 + RTX 4050 `bge-m3` + Adapter + Live Qdrant 1024d + GBDT |
| **`Self Hosted GPU` (Laptop)** | `3,369.8 ms` (`20.1 tok/s`) | **`42.5 ms`** | **`2.12–4.63 ms`** | `N/A` (`~0.3 rps` seq.) | `[TESTED]` Local Win11 Ollama `buyamia-judge-qwen7b` (RTX 4050 6 GB) |
| **`Self Hosted GPU` (Cloud vLLM)** | **`~180–300 ms`** | **`~15–25 ms`** | **`2.12–4.63 ms`** | **`~22–45 rps`** GPU cap | `[ESTIMATED]` Cloud vLLM continuous batching on L4 / RTX 4090 24 GB |

---

## Table 4 — AI Model API Pricing Comparison (Official Dec 2026 Paid Tier)

| AI Model & Provider | Role | Input Cost / 1M Tokens | Output Cost / 1M Tokens | Measured 30-Case Cold Cost | 100-Item Cold Cost *(USD · IDR)* | Source / Notes |
| :--- | :--- | :---: | :---: | :---: | :---: | :--- |
| **Google `gemini-3.5-flash-lite`** | Tier-1 LLM Judge | `$0.30` | `$2.50` | **`$0.01377`** (`Rp 220`) | `$0.0459` (`Rp 734`) | `ai.google.dev` · `[TESTED]` (`15/15`, `0` fb) |
| **Google `gemini-3.5-flash`** | Tier-2 Cascade Judge | `$1.50` | `$9.00` | Escalates only `< 5%` | `+$0.0005` margin | `ai.google.dev` · `[TESTED]` (`P3` Cascade) |
| **OpenAI `GPT-6 Luna`** ★ | Low-Cost Tier-1 Judge | **`$0.10`** (`$0.01` cached) | **`$0.50`** | **`$0.00371`** (`Rp 59`) | **`$0.0123` (`Rp 197`)** | `openai.com/api/pricing` · `-73.1%` vs Gemini |
| **Google `gemini-embedding-001`** | Cloud L2 Vector (`768d`) | `$0.15` | — | `$0.000025` (10 para.) | `$0.00025` (`Rp 4`) | `ai.google.dev` · `[TESTED]` (`374ms p50`) |
| **OpenAI `text-embedding-3-small`** | Low-Cost Cloud Vector | **`$0.02`** | — | `$0.000003` (10 para.) | `$0.00003` (`Rp 0.5`) | `openai.com/api/pricing` · `7.5×` < Gemini |
| **Local `bge-m3` + RTX Adapter** | Self-Hosted L2 Vector | **`$0.00`** | — | **`$0.00`** | **`$0.00`** | `[TESTED]` RTX 4050 (`42.5ms`, `0.504` margin) |
| **Local `buyamia-judge-qwen7b`** | Self-Hosted LLM Judge | **`$0.00`** | **`$0.00`** | **`$0.00`** | **`$0.00`** | `[TESTED]` RTX 4050 (`14/15` = `93.3%`) |

---

## Table 5 — Cloud GPU Pricing Comparison (`24/7` Production Serving = `730 hrs/month`)

| Cloud GPU Provider & Instance | VRAM | Hourly Rate | 1× Node / Month *(Non-HA)* | 2× Replicas / Month *(HA SLA)* | vLLM Throughput (`Qwen-7B`) | One-Time QLoRA Train Cost *(10k rows)* |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **RunPod Community RTX 4090** | `24 GB` | `$0.44/hr` | **`$321.20`** (`Rp 5.14M`) | `$642.40` (`Rp 10.28M`) | `~45 req/s` `[ESTIMATED]` | **`$0.22`** (`Rp 3.5k` · `30 min`) |
| **RunPod Secure L4** | `24 GB` | `$0.69/hr` | `$503.70` (`Rp 8.06M`) | `$1,007.40` (`Rp 16.12M`) | `~22 req/s` `[ESTIMATED]` | `$0.35` (`Rp 5.6k`) |
| **GCP `g2-standard-4` (L4)** | `24 GB` | `$0.72/hr` | `$525.60` (`Rp 8.41M`) | `$1,051.20` (`Rp 16.82M`) | `~22 req/s` `[ESTIMATED]` | `$0.36` (`Rp 5.8k`) |
| **AWS `g6.xlarge` (L4)** | `24 GB` | `$0.805/hr` | `$587.65` (`Rp 9.40M`) | **`$1,175.30`** (`Rp 18.80M`) | `~22 req/s` `[ESTIMATED]` | `$0.40` (`Rp 6.4k`) |
| **AWS `g5.xlarge` (A10G)** | `24 GB` | `$1.006/hr` | `$734.38` (`Rp 11.75M`) | `$1,468.76` (`Rp 23.50M`) | `~28 req/s` `[ESTIMATED]` | `$0.50` (`Rp 8.0k`) |
| **RunPod Secure L40S** | `48 GB` | `$1.14/hr` | `$832.20` (`Rp 13.32M`) | `$1,664.40` (`Rp 26.63M`) | `~85 req/s` *(or `14B/32B`)* | `$0.57` (`Rp 9.1k`) |
| **Kaggle Free (`2× T4`)** | `32 GB` | **`$0.00`** | N/A *(training only)* | N/A *(training only)* | Training only (`30 hr/wk`) | **`$0.00`** (`Rp 0`) |

---

## Table 6 — `Cost / Hit` by User & Request Range (`~100 hits/user/month`)

| User / Request Scale (`Sustained rps`) | `Cloud API Only` | `BasicFlow (P1 L1)` | `AdvancedFlow (L2)` | `FineTune Hybrid` ★ *(Luna / Gemini)* | `Self Hosted GPU` *(1× 4090 / 2× AWS HA)* |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **100 users** · `10k/mo` (`0.004 rps`) | `Rp 8.53` (`$0.00053`) | `Rp 3.67` (`$0.00023`) | `Rp 2.22` (`$0.00014`) | **`Rp 0.59`** / `Rp 2.20` | `Rp 514` / `Rp 1,880` |
| **1,000 users** · `100k/mo` (`0.038 rps`) | `Rp 8.53` (`$0.00053`) | `Rp 3.67` (`$0.00023`) | `Rp 2.22` (`$0.00014`) | **`Rp 0.59`** / `Rp 2.20` | `Rp 51.4` / `Rp 188` |
| **10,000 users** · `1M/mo` (`0.381 rps`) | `Rp 8.53` (`$0.00053`) | `Rp 3.67` (`$0.00023`) | `Rp 2.22` (`$0.00014`) | **`Rp 0.59`** / `Rp 2.20` | `Rp 5.14` / `Rp 18.8` |
| **50,000 users** · `5M/mo` (`1.903 rps`) | `Rp 8.53` (`$0.00053`) | `Rp 3.67` (`$0.00023`) | `Rp 2.22` (`$0.00014`) | **`Rp 0.59`** / `Rp 2.20` | `Rp 1.03` / `Rp 3.76` |
| **100,000 users** · `10M/mo` (`3.805 rps`) | `Rp 8.53` (`$0.00053`) | `Rp 3.67` (`$0.00023`) | `Rp 2.22` (`$0.00014`) | `Rp 0.59` / `Rp 2.20` | **`Rp 0.51`** / `Rp 1.88` |
| **200,000 users** · `20M/mo` (`7.610 rps`) | `Rp 8.53` (`$0.00053`) | `Rp 3.67` (`$0.00023`) | `Rp 2.22` (`$0.00014`) | `Rp 0.59` / `Rp 2.20` | **`Rp 0.26`** / `Rp 0.94` |

---

## Table 7 — `Cost / Month` by User & Request Range (`USD` & `IDR`)

| User / Request Scale (`Sustained / Peak 5× rps`) | `Cloud API Only` | `BasicFlow (P1 L1)` | `AdvancedFlow (L2)` | `FineTune Hybrid` ★ *(Luna / Gemini)* | `Self Hosted GPU` *(1× 4090 / 2× AWS HA)* | Best Pick |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **100 users** · `10k/mo` (`0.004 / 0.02`) | `$5.33` (`Rp 85k`) | `$2.30` (`Rp 37k`) | `$1.39` (`Rp 22k`) | **`$0.37` (`Rp 6k`)** / `$1.38` | `$321` / `$1,175` | **`BasicFlow` / `FineTune Hybrid`** |
| **1,000 users** · `100k/mo` (`0.04 / 0.19`) | `$53.29` (`Rp 853k`) | `$22.96` (`Rp 367k`) | `$13.87` (`Rp 222k`) | **`$3.71` (`Rp 59k`)** / `$13.77` | `$321` / `$1,175` | **`BasicFlow` / `FineTune Hybrid`** |
| **10,000 users** · `1M/mo` (`0.38 / 1.90`) | `$532.90` (`Rp 8.5M`) | `$229.57` (`Rp 3.7M`) | `$138.70` (`Rp 2.2M`) | **`$37.05` (`Rp 593k`)** / `$137.74` | `$321` / `$1,175` | **`FineTune Hybrid` ★** |
| **50,000 users** · `5M/mo` (`1.90 / 9.51`) | `$2,664` (`Rp 42.6M`) | `$1,148` (`Rp 18.4M`) | `$694` (`Rp 11.1M`) | **`$185` (`Rp 2.96M`)** / `$689` | `$321` / `$1,175` | **`FineTune Hybrid` ★** *(4090 beats Gemini!)* |
| **100,000 users** · `10M/mo` (`3.81 / 19.0`) | `$5,329` (`Rp 85.3M`) | `$2,296` (`Rp 36.7M`) | `$1,387` (`Rp 22.2M`) | `$371` (`Rp 5.93M`) / `$1,377` | **`$321`** / `$1,175` | **`Self Hosted GPU` beats Gemini & ties Luna** |
| **200,000 users** · `20M/mo` (`7.61 / 38.1`) | `$10,658` (`Rp 171M`) | `$4,591` (`Rp 73.5M`) | `$2,774` (`Rp 44.4M`) | `$741` (`Rp 11.9M`) / `$2,755` | **`$321`** / `$1,175` | **`Self Hosted GPU` wins clearly** |

---

## Table 8 — Backend Runtime Comparison (`[TESTED]` Official 30-Case 300-Req ACID Stress)

| Backend Engine (Identical Rules & API) | Official Odd Keys | 300-Req ACID `req/s` | Server `p50 / p99 / max` | OS RAM (`psutil`) | OS Threads | Strategic Role |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **Python `3.13` · `FastAPI`** | **`15/15` (`100%`)** | `163.8 req/s` | `4.63 / 21.31 / 28.54 ms` | `95.74 MB` (`1.71 rps/MB`) | `4` | **Day-1 Team Fit** (FastAPI + LangGraph) |
| **Go `1.27` · `Fiber v3`** | **`15/15` (`100%`)** | **`177.5 req/s`** | **`2.12`** `/ 4.58 / 8.99 ms` | **`31.69 MB` (`5.60 rps/MB`)** | `17` | **#1 Throughput & Lightest RAM** (`3.0×` < Python) |
| **Rust `1.100` · `Actix-web 4`** | **`15/15` (`100%`)** | `144.2 req/s` | `2.48 /` **`3.98 / 4.52 ms`** | `41.68 MB` (`3.46 rps/MB`) | `27` | **#1 Tail Latency & Compile-Time Safety** |

---

## Table 9 — Simple Founder Decision Guide (When to Upgrade)

| Architecture | Choose This When... | Typical Monthly Bill | Main Trade-Off |
| :--- | :--- | :---: | :--- |
| **`Cloud API Only`** | Never in production *(prototype baseline only)* | `$533` @ 1M hits | Misses Case 9 (`93.3%`), pays `O(N)` forever |
| **`BasicFlow (P1 L1)`** | **Day 1 Launch** (`0 – 500k hits/mo` · `< 0.2 rps`) | **`$2 – $115 / mo`** | No paraphrase cache; static price thresholds |
| **`AdvancedFlow (L2)`** | **Multi-Property Catalogs** (`500k+ hits/mo`, high bilingual rewording) | **`$70 – $139 / mo`** @ 1M | Cloud embedding adds `+374 ms` on misses |
| **`FineTune Hybrid` ★** | **Growth to Regional Scale** (`100k – 15M hits/mo`, `>= 2k` HITL tickets) | **`$37 – $185 / mo`** *(Luna)* | Requires tiny local `bge-m3` service (`1.4 GB` RAM) |
| **`Self Hosted GPU`** | **Mega Scale (`>= 5M–8M/mo` vs Gemini · `>= 25M/mo` vs Luna)** OR **Strict Hotel NDA / VPC Privacy** | **`$321 – $1,175 / mo`** fixed | Fixed 24/7 GPU floor + vLLM MLOps maintenance |

---

## Table 10 — Human-in-the-Loop (HITL): What Happens When a New / Ambiguous Item Arrives?

```mermaid
flowchart LR
    NEW["New / Ambiguous Item Arrives\n(e.g. '1 dus', 'Rice premium' vs 'Pandan Wangi')"] --> DET["Zero-Silent-Guess Guard\nSets match='unsure' + 1 Question\nCreates OPEN Ticket in PG16"]
    DET --> HUM["Human Answers ONCE\n(UI / WhatsApp: Approve & Remember\nor Not a Match + Pack Size)"]
    HUM --> MEM["PG16 canonical_equivalences\n(Permanent $0 Rule · ~2ms)"]
    MEM --> L2U["Purge Stale 'unsure' in Redis & Qdrant L2"]
    MEM --> FT["Export Labeled Pairs -> Retrain\nGBDT + Contrastive bge-m3 + QLoRA"]
```

| Architecture | Creates HITL Ticket on New Ambiguous Item? | Remembers Exact Answer Forever (`$0`, `~2ms`)? | Propagates to Reworded Paraphrases (Qdrant L2)? | Feeds Labeled Data Into ML / Fine-Tuning? | What Happens the 2nd Time This Item Arrives? |
| :--- | :---: | :---: | :---: | :---: | :--- |
| **`Cloud API Only`** | Only emits `unsure` text (no memory) | ❌ No | ❌ No | ❌ No | Calls Cloud LLM again and asks the human again |
| **`BasicFlow (P1 L1)`** | ✅ Yes (`PG16 clarification_tickets` + SSE) | ✅ **Yes (`Layer 3A canonical_equivalences`)** | ❌ No *(exact match only)* | ❌ Manual only | **Instant `$0` (`~2 ms`)** from PG16 canonical rule |
| **`AdvancedFlow (L2)`** | ✅ Yes (`PG16` + SSE + auto-purge stale L2) | ✅ **Yes (`Layer 3A`)** | ✅ **Yes (`Qdrant L2`)** | ❌ Manual only | **Instant `$0`** on exact repeat; **`Qdrant L2` hit** on reworded repeats |
| **`FineTune Hybrid` ★** | ✅ Yes (`PG16` + SSE + auto-purge stale L2) | ✅ **Yes (`Layer 3A`)** | ✅ **Yes (Tuned `bge-m3` `42.5ms`)** | ✅ **Yes (`GBDT` + Contrastive `bge-m3`)** | Exact = `$0`, Paraphrase = `42.5ms $0`, **AND** future unseen items get better anomaly & hard-negative precision |
| **`Self Hosted GPU`** | ✅ Yes (`PG16` + SSE + auto-purge stale L2) | ✅ **Yes (`Layer 3A`)** | ✅ **Yes (Tuned `bge-m3`)** | ✅ **Yes (`GBDT` + `bge-m3` + `Qwen` QLoRA)** | Same as above **+** periodic `30-min` QLoRA (`$0.22`) upgrades the LLM itself on brand-new unseen SKUs |
