# Like-for-Like Price Comparison — Engineering Write-Up

**Candidate:** Naufal Andya Faiz · **Role:** Senior AI Engineer, BUYAMIA · **Date:** December 2026

---

## 1. System Design: Where Rules End and Where Models Begin

In hospitality purchasing, a confident wrong answer costs real money—guessing that `"1 dus"` holds 12 bottles when it holds 24, or treating a 620 ml sharing beer as equivalent to a 330 ml single-serve bottle, breaks buyer trust. Our API (`POST /v1/check`) enforces one strict boundary between **deterministic rules** and **AI models**:

- **Deterministic Code (Rules) Owns All Math, Units, and Safety (`0%` Hallucination):**
  1. **Indonesian Pack & Unit Parser:** Parses Indonesian shorthand and compound packs (`per liter`, `per gram`, `per ons` = 100 g, `lusin` = 12, `rim` = 500, `tray 30`, `karton isi 150 roll`, `dus isi 12 botol`, `krat isi 12`, `jerigen 6 L`, `galon 5.7 kg / 19 L`), keeps glassware volume (`Drinking glass 350 ml`, `dozen`) separate from item count, and avoids double-counting (`box 50 × 3 gr`).
  2. **Exact Rupiah Math (`Decimal`):** Converts every valid offer into the client's unit with zero rounding drift, computes Rupiah and `%` differences, and cleanly handles missing baselines (Case #18 *Creamer Max*, no current price).
  3. **Safety Guardrails & Zero-Silent-Guess Veto:** Rejects non-substitutable single-serve beverage formats (Case #9 *330 ml vs. 620 ml*, Case #10 *can vs. PET*), flags `10×` supplier typos (Case #27 *Cabai rawit -90%*) and client pack-price errors (Case #19 *Coffee capsule -99.1%*), and overrides even an LLM `"yes"` to `unsure + null price + 1 clear question` whenever units cannot convert cleanly (Case #21 *Eggs tray 30 vs. kg* or bare `"1 dus"`).
- **Models Own Only Product Meaning & Bilingual Matching:**
  1. **Exact Memory (`L1` · Redis + PostgreSQL):** Reuses exact past checks and staff-confirmed answers in `2–4 ms` at `$0` (~50% of repeat traffic).
  2. **Smart Rewording Search (`L2` · Local Qdrant):** Catches reworded Indonesian ↔ English quotes (`"Vanili cair Red Bell"` ↔ `"Red Bell Essence"`) locally via `bge-m3` + a tiny **4 MB fine-tuned layer** (trained in `1.5 s`, runs in `125 ms` at `$0`, ~20% of traffic). This layer cuts look-alike mistakes (*Chicken Breast vs. Thigh*, *Sweet vs. Salty Soy*, *Beer 330 ml vs. 620 ml*) from **46.7% → 0.0%** (`15/15` blocked) while keeping **10/10 (`100%`)** real matches. It also powers category-free catalog matching (`Honey` ↔ `Madu murni`).
  3. **Cloud LLM Judge (Brand-New Items Only — ~30%):** Answers strictly *"Is this the same underlying product?"* in structured JSON—never arithmetic—and saves every verified answer into L1 + L2.

---

## 2. LLM Comparison: What We Tested, What We Use Now & Best Choice

We compared **five LLMs** (cloud APIs and local Ollama models on our laptop RTX 4050 `6 GB`) behind the exact same rules and guardrails on **Buyamia's official 30-case file** (`15` answer keys):

| LLM Evaluated | Role / Status | Answer Keys (`15`) | `p50` Speed | Cost (`30` / `100` Cold) | Accuracy, Cost & Speed Trade-Off |
| :--- | :--- | :---: | :---: | :---: | :--- |
| **`gemini-3.5-flash-lite`** | **Used Now (Verified)** | **`15/15` (`100%`)** | **`601 ms`** | **`$0.014` / `$0.031–$0.046`** | Proven `100%` EN↔ID accuracy, reliable JSON, sub-second speed, zero GPU ops (`$0.30/$2.50` / 1M). |
| **`OpenAI GPT-6 Luna`** | **Best Cost Option** | `15/15` *(est.)*\* | `~0.8–1.0 s`\* | **`$0.004` / `$0.009–$0.013`** | **~3.7× cheaper** (`$0.10/$0.50` / 1M); `~130–155 tok/s` (`reasoning=none`). Wired (1 config switch) for production. |
| **`gemini-3.5-flash`** | Backup only | `15/15` (`100%`)\*\* | `~1.2 s` | `~$0.06` / `~$0.20` | `4–5×` costlier (`$1.50/$9.00`); `0` escalations needed once rules own math. |
| **`qwen2.5:7b`** *(Local)* | Local Ollama (6 GB) | `4/15` (`26.7%`) | `2,339 ms` | `$0.00` API | Understood Indonesian, but rejected `11/15` valid matches over pack diffs (prompt tuning reached `14/15` at `3.4 s`—too slow for live UX). |
| **`llama3.2:3b`** *(Local)* | Local Ollama (6 GB) | `3/15` (`20.0%`) | `861 ms` | `$0.00` API | Fast locally, but failed basic Indonesian ↔ English terms (*Vanili cair*, *Garpu kayu*, *Cabai rawit*). |

*\*Estimated parity behind the same deterministic rules/guardrails (not live-run due to OpenAI payment/free-tier limits during evaluation); latency derived from Artificial Analysis benchmarks (`~130–155 tok/s` at `reasoning=none` for our ~90-token JSON output) and official Dec 2026 pricing. \*\*Backup model triggers only when the default model is unsure (`0` times needed).*

- **What We Use Today (Live & Verified):** **`gemini-3.5-flash-lite` + Rules + Redis L1 + Local `bge-m3` Qdrant L2** — proven `15/15` (`100%`) live with zero fallbacks. Local `bge-m3` runs in `42.5 ms` (`125 ms` end-to-end) at `$0` vs. `374 ms` for Cloud embeddings, keeping ~70% of live traffic off paid LLM calls.
- **Best Production Choice:** Keep the exact same hybrid architecture (Python FastAPI + Rules + L1 + Local L2) and run a paid-tier A/B test to switch the LLM flag to **`OpenAI GPT-6 Luna`**—cutting blended API cost **~3.7×** (`$0.0138 → $0.0037` / 100 items) if it matches Gemini's `100%` accuracy; otherwise `gemini-3.5-flash-lite` remains the rock-solid default.

---

## 3. Current System Results on Buyamia's 30-Case Sample File

Live evaluation of our **current system** on all **30 official cases** (`15` answer keys + `15` blind even cases audited manually), compared against running the exact same LLM *without* our rules—with zero per-row hardcoding:

| Setup (Current Codebase on Official 30 Cases) | Answer Keys (`15`) | Price Exact | All Correct | Blind Cases (`15`) | Silent Guesses | 30-Case Cost |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **Current System (Rules + Cache + Gemini Flash-Lite) ★** | **`15/15` (`100%`)** | **`15/15` (`100%`)** | **`15/15` (`100%`)** | **`15/15` Audited** | **`0`** | **`$0.0140` (`Rp 224`)** |
| *Comparison: Raw Gemini Flash-Lite (Without Our Rules)* | `14/15` (`93.3%`) | `14/15` (`93.3%`) | `14/15` (`93.3%`) | *Missed Case #9* | `0` | `$0.0160` (`Rp 256`) |

- **Exact Unit & Pack Conversions:** Matched `55 ml` vs. `per liter` (Case #1, `Rp 7,000`, `-21.4%`), `80 gr` vs. `per gram` (#3), `150 roll` carton (#7), `per ons` (#26), and `dozen` glassware (#28).
- **Hard Rejections & Typo Catches:** Rejected single-serve beer `330 ml vs. 620 ml` (#9, where the raw LLM failed) and `can vs. PET` (#10); flagged `10×` typos on *Cabai rawit* (#27) and *Pen* (#4) with a clear confirmation question.
- **Zero Silent Guesses:** Returned `unsure` + 1 clear question on *Eggs tray 30 vs. kg* (#21, `null` price), *19 L gallon brand deposit* (#23), *Coffee capsule* `-99.1%` (#19), and *Rice variety* (#25).
- **Reliability & Stack:** **`12/12` outage tests pass** (if Redis, Qdrant, or the LLM fail, brand-new items degrade cleanly to `unsure` with zero crashes). **Python FastAPI** is our Day-1 runtime (`164 req/s` warm); we also verified `30/30` identical results on optional Go and Rust engines.

---

## 4. Cost & Time to Check 100 Items (Avg / Hit & Monthly Spend)

Measured directly from our 30-case runs (~87 LLM calls per 100 brand-new items; ~13 solved by rules alone) at official Dec 2026 paid API rates:

- **100 Cold (Brand-New) Items:** **`$0.031–$0.046`** (`Rp 500–747`) on Gemini Flash-Lite → **`$0.00031–$0.00046 / hit`** (`Rp 5.0–7.5`) · **`~16–20 s`** total (`6–10` concurrent calls). *Best Cost (`GPT-6 Luna`, modeled): `$0.0085–$0.0126` (`$0.00009–$0.00013 / hit`).*
- **100 Live Blended Items (`50%` L1 Repeat + `20%` L2 Reworded + `30%` Brand-New):** **`$0.0138`** (`Rp 220`) on Gemini Flash-Lite → **`$0.000138 / hit` (`Rp 2.20 / hit`)** · **`~4–6 s`** total. *Best Cost (`GPT-6 Luna`, modeled): **`$0.0037`** (`Rp 59`) → **`$0.000037 / hit` (`Rp 0.59 / hit`)**.*
- **100 Warm Repeat Items (`100%` L1 Hit):** **`$0.00` (`$0.00 / hit`)** · **`~0.5–1.3 s`** total (`2–4 ms` per check, `0` API calls).

| Monthly Volume (Live Blended Traffic) | Avg Cost / Hit *(Used Now · Gemini)* | Monthly Cost *(Used Now · Gemini)* | Avg Cost / Hit *(Best Cost · Luna)* | Monthly Cost *(Best Cost · Luna)* |
| :--- | :---: | :---: | :---: | :---: |
| **10,000 checks / month** | `$0.000138` (`Rp 2.20`) | **`$1.38 / mo`** (`Rp 22k`) | `$0.000037` (`Rp 0.59`) | **`$0.37 / mo`** (`Rp 6k`) |
| **100,000 checks / month** | `$0.000138` (`Rp 2.20`) | **`$13.80 / mo`** (`Rp 220k`) | `$0.000037` (`Rp 0.59`) | **`$3.71 / mo`** (`Rp 59k`) |
| **1,000,000 checks / month** | `$0.000138` (`Rp 2.20`) | **`$138.00 / mo`** (`Rp 2.20M`) | `$0.000037` (`Rp 0.59`) | **`$37.05 / mo`** (`Rp 593k`) |

---

## 5. What It Gets Wrong & Known Limitations

1. **Incompatible Units (`Count vs. Weight`, `Weight vs. Volume`):** Items like *Chicken eggs (tray 30 vs. per kg)* or *Cooking oil (18 kg vs. 1 L)* intentionally return `unsure` + `null` price rather than guessing egg weight or oil density—safe, but requires one initial staff answer per item family.
2. **Unstated Brand Flexibility:** When a buyer writes a generic item (*"Mineral water gallon 19 L"*, Case #23) or lists a habit brand they would gladly swap, our brand guard asks once (`unsure`) instead of silently approving a swap.
3. **Unseen Local Slang & API Outages:** First-time regional shorthand (`"1 ball"`, `"1 kodi"` without count) falls back to the LLM or a staff question—never a silent guess. Without valid API keys or under throttling, new items degrade safely to `unsure` with zero crashes.
4. **Small Sample Size (30 Cases):** Passing `15/15` answer keys and `15/15` audited blind cases validates the core rules, but 30 items cannot cover every hotel or restaurant edge case; ongoing shadow testing on real order history is needed to monitor drift.

---

## 6. What I Would Do Next

1. **Shadow-Audit Historical Buyamia Orders:** Run Python FastAPI in shadow mode on thousands of past hotel invoices before turning on auto-awarding, tracking **false `"yes"` matches** as our #1 financial safety metric and adding opt-in verified density/weight tables (e.g., palm oil `0.92 kg/L`) only where buyers approve them.
2. **Continuous `bge-m3` Fine-Tuning on Multi-Year Data (Cut LLM Calls):** As months and years of staff-verified matches and rejections accumulate via our API/portal in PostgreSQL, periodically retrain our tiny **4 MB `bge-m3` matching layer** (and category-aware typo detector) so local `$0` search handles an ever-larger share of quotes—pushing paid LLM calls down from ~30% toward `< 10%`, shipping only when updates pass **100%** on a hidden safety test.
3. **Canonical Master Product Catalog (`0.2 ms` at `$0`):** Link recurring supplier offers to a single Buyamia Master Product ID (replacing pairwise matching with a canonical SKU graph) so repeat cross-hotel comparisons become an instant **`0.2 ms` database lookup**—eliminating LLM calls completely on known catalog items.
4. **Product Photo Matching for Ambiguous Items:** Enable visual matching (vector slot already built in Qdrant) for non-F&B supplies, tableware, and hotel amenities where text descriptions alone cannot confirm whether two items match.

---

**Live Hosted Demo (No Local Setup):** Test `POST /v1/check` directly in your browser at **https://andya.id/assesment-test/check** (or open the full Buyer/Seller workspace at **https://andya.id/assesment-test**). To run locally, run `make run`.
