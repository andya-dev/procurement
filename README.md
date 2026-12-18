# Like-for-Like Price Check API & Procurement Workbench

**B2B hospitality procurement price-comparison engine** for normalizing Indonesian and English supplier quotes against client baseline items using **deterministic Indonesian unit/pack parsing**, **exact `Decimal` financial math**, a **Zero-Silent-Guess policy veto**, **Redis L1 + local `bge-m3` (4 MB fine-tuned contrastive layer) → Qdrant L2 semantic matching**, **PostgreSQL 16 ACID auditability**, and a **live `/check` Evaluator UI + Buyer/Seller Web Workbench**.

> **Try Live Online (No Local Setup Required):**
> - **Interactive `/v1/check` Evaluator UI (30-Case Batch Table + Quick Check):** **https://andya.id/assesment-test/check**
> - **Full Procurement Platform (Buyer / Seller / HITL):** **https://andya.id/assesment-test**

| Document | Purpose |
| :--- | :--- |
| **[BUYAMIA-WriteUp.pdf](BUYAMIA-WriteUp.pdf)** · [WRITEUP.md](WRITEUP.md) | 2-page engineering write-up (system design, LLM comparison, 30-case results, 100-item cost & roadmap) |
| **[BUYAMIA-Official-30-Results.pdf](BUYAMIA-Official-30-Results.pdf)** · [official_30_results.csv](final-test/official_30_results.csv) | 30-case sample evaluation table PDF & raw CSV/JSON (**`15/15` Answer Keys Exact** + `15/15` Blind audited) |
| **[BUYAMIA-Technical-Presentation.pdf](BUYAMIA-Technical-Presentation.pdf)** | 12-slide A4 Landscape technical presentation deck |

---

## Cross-Platform Compatibility

Every build and runtime path is **platform-agnostic** and verified for:

| Environment | Recommended Command | Notes |
| :--- | :--- | :--- |
| **macOS (Apple Silicon `arm64` & Intel `x64`)** | `make env && make run` | All Dockerfiles use multi-arch base images (`python:3.13-slim`, `golang:1.25`, `rust:1-bookworm`, `node:22-alpine`). |
| **Linux (Ubuntu / Debian / Fedora)** | `make env && make run` | Native Docker Compose v2 & `make` support out of the box. |
| **Windows + WSL2 / Git Bash** | `make env && make run` | Auto-detects `docker compose` vs `docker-compose` and `python3` vs `python`. |
| **Windows PowerShell (Docker Desktop, no `make`)** | `Copy-Item .env.example .env; docker compose up -d --build` | Zero dependency on GNU Make. |
| **Windows PowerShell (Native Local Dev)** | `.\scripts\start-local.ps1` | Runs native binaries directly against Dockerized PG16/Redis/Qdrant. |

---

## Quickstart (Up & Running in 2 Minutes — Zero API Key Needed to Start!)

> **Zero-Key Instant Demo:** You can run `make run` right away **without** setting `GEMINI_API_KEY` — deterministic Indonesian unit/pack parsing, Zero-Silent-Guess enforcement, PPN 11% + Delivery + MOQ Landed Cost comparison, Sinta ↔ Rina Buying & Selling flows, and Redis Pub/Sub SSE notifications all work immediately. Add a `GEMINI_API_KEY` in `.env` anytime to activate live Cloud Gemini semantic checks.

### Option 1 — Using `make` (Recommended · macOS / Linux / WSL2 / Git Bash)

```bash
# 1. Build and launch PostgreSQL 16 + Redis 7 + Qdrant + Python FastAPI + Go Fiber v3 + Buyamia Router/UI
#    Automatically creates .env if missing, waits until 100% of backends report `ok`,
#    and opens http://localhost:8010/check in your browser!
make run

# Optional: launch the FULL 3-engine fleet (adds Rust Actix-web 4 on :8002 for A/B/C Shadow Compare)
make run-all

# 2. Run 1-command smoke test (fleet health + Redis Pub/Sub SSE + live 3-quote Like-for-Like check)
make smoke

# 3. Reset the Sinta <-> Rina demo workspace cleanly anytime
make reset-demo
```

### Key Web Interfaces (Auto-Opens `/check` Once All Backends Are 100% Ready)

| URL | What It Is |
| :--- | :--- |
| **`http://localhost:8010/check`** *(alias `/tester` · also at `:8001/check`)* | **Interactive `/v1/check` API Tester (No Postman Needed):** Preloaded with all **30 official Buyamia cases** (`15` answer keys + `15` blind) in a clean table. Edit any cell inline, **`+ Add Row`** or remove rows, click **`▶ Run All (1-by-1)`** to watch live **`✓ PASSED` / `✗ DIFF`** verification, export CSV, or switch to **Quick Single Check** for multi-offer testing + raw JSON/`curl`. |
| **`http://localhost:8010`** | **Full Buyamia Procurement Platform:** Two-sided Buyer (`Rina`) / Seller (`Sinta`) workbench with live Redis Pub/Sub SSE notifications, PPN 11% + delivery landed ranking, and Dual Qdrant semantic catalog matching. |
| **`http://localhost:8010/docs`** | **Interactive OpenAPI / Swagger UI** for direct API exploration. |

*(Set `BUYAMIA_NO_BROWSER=1` if running on a headless server or in CI to skip auto-opening the browser.)*

---

### Option 2 — Using Pure `docker compose` (No `make` Required · Any OS)

**macOS / Linux / WSL:**
```bash
cp .env.example .env
# Edit .env and set GEMINI_API_KEY=<your-key>

docker compose up -d --build
# Wait until 100% of backends are `ok` and open http://localhost:8010/check automatically:
python3 scripts/wait_and_open.py --require A,C

# Full 3-engine fleet (includes Rust Actix-web 4):
# docker compose --profile all-engines up -d --build && python3 scripts/wait_and_open.py --require A,B,C
```

**Windows PowerShell:**
```powershell
Copy-Item .env.example .env
# Edit .env and set GEMINI_API_KEY=<your-key>

docker compose up -d --build
# Wait until 100% of backends are `ok` and open http://localhost:8010/check automatically:
python scripts/wait_and_open.py --require A,C
```

---

### Option 3 — Native Local Development (No App Containers)

1. Start shared data infrastructure (`PostgreSQL 16 :5434`, `Redis 7 :6379`, `Qdrant :6333`):
   ```bash
   make infra
   # or: docker compose up -d postgres redis qdrant
   ```
2. Install Python dependencies:
   ```bash
   pip install -r services/python-fastapi/requirements.txt -r services/router/requirements.txt
   ```
3. Build and launch services *(automatically loads `.env`, waits until 100% of started backends report `ok`, and opens `http://localhost:8010/check`)*:
   - **macOS / Linux / WSL:**
     ```bash
     make build-local && make run-local
     # Stop: make stop-local
     ```
   - **Windows PowerShell:**
     ```powershell
     .\scripts\start-local.ps1
     # Stop: .\scripts\stop-local.ps1
     ```

---

## `Makefile` Command Reference

Run `make help` at any time to display all targets:

| Command | Description |
| :--- | :--- |
| `make help` | List all available targets with descriptions |
| `make env` | Copy `.env.example` → `.env` safely (never overwrites existing `.env`) |
| `make build` | Build default Docker images (Python FastAPI, Go Fiber v3, Router + React UI) |
| `make build-all` | Build all Docker images including Rust `1.100` Actix-web 4 (`--release`) |
| `make run` / `make up` | Auto-create `.env`, build & start default stack in Docker, wait for `:8010` ready |
| `make run-all` | Build and start full 3-engine fleet in Docker (`Python + Rust + Go + Router/UI`) |
| `make health` | Query `http://127.0.0.1:8010/v1/health` (backends + Redis Pub/Sub SSE transport) |
| `make smoke` | Run 1-command live health + 3-quote Like-for-Like API verification |
| `make reset-demo` | Reset Sinta ↔ Rina demo data back to the clean seeded baseline |
| `make logs` | Tail live logs from all running containers |
| `make ps` | Inspect running container health and ports |
| `make stop` | Stop all containers while preserving PostgreSQL volume data |
| `make restart` | Clean stop + rebuild + start |
| `make test` | Run all unit & integration tests (`test-python`, `test-go`, `test-rust`) |
| `make eval FILE=...` | Evaluate any `.json`, `.csv`, or `.xlsx` procurement file via CLI |
| `make benchmark` | Execute the full Zero-429 3×4 controlled benchmark suite |
| `make clean` | Stop containers, delete volumes, and clear local build caches |

---

## Final System Architecture (`Rules + Redis L1 + Local bge-m3 Qdrant L2 + Cloud LLM`)

```mermaid
flowchart LR
    UI["/check Batch Evaluator & Web Workbench\nhttp://localhost:8010/check · :8010"] --> RTR["Traffic Router (:8010)\nDirect · Canary · Shadow Compare\n+ Dual Qdrant bge-m3 Catalog Matcher"]
    RTR --> A["Option A (:8001)\nPython 3.13 + FastAPI"]
    RTR --> B["Option B (:8002)\nRust 1.100 + Actix-web 4"]
    RTR --> C["Option C (:8003)\nGo 1.27 + Fiber v3"]
    A & B & C --> RULES["Gate 1: Indonesian Unit Parser\n+ Exact Decimal Math + Safety Guardrails\n(0% Math Hallucination · < 2 ms · $0)"]
    RULES --> L1["Gate 2: Exact Memory (L1)\nRedis 7 + PostgreSQL 16 HITL\n(~50% repeat traffic · 2–4 ms · $0)"]
    L1 -- "L1 MISS" --> L2["Gate 3: Local Semantic Cache (L2)\nOllama bge-m3 + 4 MB Fine-Tuned Layer -> Qdrant\n(~20% reworded · 125 ms · $0 · 0% trap FPR)"]
    L2 -- "L2 MISS" --> LLM["Gate 4: Cloud LLM Judge (~30% Novel)\ngemini-3.5-flash-lite (601 ms · 15/15)\n(Provider-agnostic: GPT-6 Luna ready)"]
    LLM --> VETO["Zero-Silent-Guess Veto\n+ PostgreSQL 16 ACID Audit & Cache Writeback"]
```

### Core Guarantees & Local `bge-m3` Fine-Tuned Layer
1. **Zero Silent Guessing:** Ambiguous packs (`1 dus`, `1 tray`, `1 pack` without inner quantity) and incompatible dimensions (`tray 30` vs `per kg` without verified weight) **never** return a guessed price (`converted_price_idr: null`, `match: "unsure"`, `flags: ["unit_mismatch"]`, and **strictly 1 clear question**).
2. **Deterministic Financial Math & Safety Guardrails:** Exact `Decimal` conversions (`ROUND_HALF_UP`), single-serve beverage format guards (`330 ml vs 620 ml`, `can vs PET`), returnable 19 L water gallon brand-deposit guards, and `10×` missing-zero typo detection.
3. **Local `bge-m3` + 4 MB Contrastive Fine-Tuned Adapter → Qdrant (`$0` Marginal Cost):**
   - **L2 Paraphrase Cache (`/v1/check`):** Freezes multilingual `bge-m3` (`1024d`, running locally via Ollama) and projects through our `4 MB` contrastive adapter (`final-arch/models/bge_m3_contrastive_adapter_rtx4050.pt`, trained in `1.5 s`). Catches bilingual rewordings (`"Vanili cair Red Bell"` ↔ `"Red Bell Essence"`) in **`125 ms` at `$0`** (vs. `374 ms` for cloud embeddings) while cutting look-alike trap false positives (*Chicken Breast vs. Thigh*, *Sweet vs. Salty Soy*, *Beer 330 ml vs. 620 ml*) from **`46.7% → 0.0%` (`15/15` blocked)** and preserving **`10/10 (100%)`** real paraphrase recall.
   - **Write-Time Dual Qdrant Catalog Matcher (Marketplace UI):** Indexes supplier catalog SKUs and open buyer RFQs into two Qdrant HNSW collections (`buyamia_supplier_catalog_v1`, `buyamia_open_rfqs_v1`) with `bge-m3` + the 4 MB adapter so cross-language matching (`Honey` ↔ `Madu murni`) works with **zero reliance on `category` tags** and `< 20 ms` reads (gracefully falling back to bilingual token matching when Ollama/Qdrant are offline).
4. **Dynamic Architecture Profiles (`X-Arch-Profile` Header):**
   - `P1_HYBRID_L1` *(Default)* — Deterministic Fast Path + Redis L1 + Batched `gemini-3.5-flash-lite`.
   - `P2_HYBRID_L1_L2` — Activates Qdrant Multi-Vector L2 (`text_dense` + `image_dense` + `lexical_sparse`, `is_tenant: true`, INT8).
   - `P3_CLOUD_CASCADE` — Adds Tier-2 `gemini-3.5-flash` fallback when Tier-1 confidence `< 0.85`.
   - `P0_NAIVE_CLOUD` — Uncached baseline for ablation comparison.

---

## Interactive Web Platform (`http://localhost:8010`)

The single-origin React + TypeScript + Tailwind platform demonstrates end-to-end B2B procurement between **2 switchable accounts** (top-right account menu):

1. **Sinta Dewi — Bali Horizon Hospitality Group (Buying & Selling · Hybrid)**
   - **Buying (`/buying`):** Compare incoming supplier quotes normalized for **pack size + PPN 11% (Incl./Excl.) + delivery fee + MOQ + lead time + quote expiry**, select **any** comparable supplier (`#1`, `#2`, etc.) with optional audit reason, log WhatsApp quotes, and resolve **Needs Clarification** tickets inline (with cross-store Redis L1 & Qdrant L2 cache invalidation).
   - **Selling (`/selling`):** Manage **`My Products`**, view strictly **catalog-matched `Open Buyer Requests`** from external buyers, submit/revise (`v1 → v2` with revision history) or withdraw quotes bound to verified SKUs, and track **`Quote History`** (`Won` / `Active` / `Not Selected`).
2. **Rina Pratiwi — Uluwatu Cliff Villas (Buying Only)**
   - Role-scoped UI automatically hides all `Selling` modules; create immutable Purchase Requests with deadlines, compare Sinta's live quotes against WhatsApp offers (including PPN 11% landed cost normalization), and award winners.
- **Real-Time Notifications (Redis Pub/Sub SSE + `Last-Event-ID`):** Live bell badge & toast alerts for `NEW_RFQ`, `NEW_QUOTE`, `QUOTE_REVISED`, `QUOTE_WITHDRAWN`, `RFQ_AWARDED`, `RFQ_CLOSED_OTHER_SELECTED`, and `RFQ_CANCELLED`.
- **Settings & Analytics (`/settings`, `/analytics`):** Inspect live runtime engine fleet (`Go Fiber v3`, `Rust Actix-web 4`, `Python FastAPI`) and architecture profiles (`P1` / `P2` / `P3` / `P0`).

---

## API Reference

### 1. Check Supplier Offers (`POST /route/{a|b|c}/v1/check`)
- Engine routing: `/route/a` (`Python FastAPI`), `/route/b` (`Rust Actix-web 4`), `/route/c` (`Go Fiber v3`), or `/v1/check` (canary).
- Optional headers: `X-Arch-Profile`, `Idempotency-Key`, `X-Trace-Id`.

```bash
curl -sS -X POST "http://127.0.0.1:8010/route/c/v1/check" \
  -H "Content-Type: application/json" \
  -H "X-Arch-Profile: P1_HYBRID_L1" \
  -H "Idempotency-Key: bali-rfq-2041" \
  -d '{
    "client_item": {
      "name": "Olive oil extra virgin",
      "unit": "1 L",
      "quantity": 5,
      "current_price": 185000
    },
    "offers": [
      {
        "product_name": "Bertolli Extra Virgin Olive Oil",
        "pack_description": "botol 55ml",
        "price": 16500
      },
      {
        "product_name": "Olive Oil Extra Virgin",
        "pack_description": "1 dus",
        "price": 900000
      }
    ]
  }'
```

### 2. Live 3-Engine Shadow Compare (`POST /compare/check`)
Broadcasts the exact same payload concurrently to **Python FastAPI**, **Rust Actix-web 4**, and **Go Fiber v3** and verifies verdict + exact Decimal parity (`all_agree: true`):

```bash
curl -sS -X POST "http://127.0.0.1:8010/compare/check" \
  -H "Content-Type: application/json" \
  -d '{"client_item":{"name":"Kecap Manis Bango","unit":"1 L","quantity":12,"current_price":32000},"offers":[{"product_name":"Kecap Asin Bango","pack_description":"botol 600ml","price":18000}]}'
```

### 3. Human-in-the-Loop Clarifications & Audit Traces
- `GET /route/c/v1/clarifications?status=OPEN` — List open `unsure` tickets from PostgreSQL 16.
- `POST /route/c/v1/clarifications/{ticket_id}/resolve` — Resolve a ticket and write to `canonical_equivalences`.
- `GET /route/c/v1/traces/{trace_id}` — Fetch full ACID audit trace (AST, formula, tokens, cost).
- `POST /route/c/v1/jobs/batch` — Enqueue durable async bulk job on Redis Streams (`XACK` + 3× retry + DLQ).

---

## CLI File Evaluator (`.json`, `.csv`, `.xlsx`)

Evaluate any unseen procurement test file (including Buyamia's official ~30-case sample sheet):

```bash
make eval FILE=datasets/synthetic_30_cases.json ENGINE=c PROFILE=P1_HYBRID_L1

# Or directly (works on any OS without make):
python cli/evaluate_file.py path/to/buyamia_30_cases.xlsx --engine a --profile P1_HYBRID_L1 --output cli/outputs/official_eval.json
```

---

## Official 30-Case 3×4 Benchmark Summary (`0` Fallbacks · Live Run `2026-12-17`)

Measured from a clean 0-state baseline on the **Official 30-Case Sample File** (`15` answer keys + `15` blind cases + `10` bilingual paraphrases) using official Dec 2026 paid API pricing (`gemini-3.5-flash-lite` `$0.30/$2.50` per 1M · `gemini-embedding-001` `$0.15/1M`), Qdrant Named Multi-Vectors (`is_tenant: true` + INT8), PostgreSQL 16 ACID writes, and external OS `psutil` RSS:

| Framework (`Same P1_HYBRID_L1`) | Answer Keys (`15`) | 30-Case / 100-Item Cold Cost (`0` 429s) | Pure 300-Req ACID Throughput | Server `p50 / p99 / max` | True OS RAM (`rps/MB`) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Go `1.27` · `Fiber v3`** | **`15/15` (`100.0%`)** | **`$0.0138` / `$0.0459`** (`Rp 734`) | **`177.5 req/s`** (`1.69s`) | **`2.12`** `/ 4.58 / 8.99 ms` | **`31.7 MB` (`5.60`)** |
| **Rust `1.100` · `Actix-web 4`** | **`15/15` (`100.0%`)** | `$0.0138` / `$0.0459` (`Rp 734`) | `144.2 req/s` (`2.08s`) | `2.48 /` **`3.98 / 4.52 ms`** | `41.7 MB` (`3.46`) |
| **Python `3.13` · `FastAPI`** | **`15/15` (`100.0%`)** | `$0.0140` / `$0.0465` (`Rp 745`) | `163.8 req/s` (`1.83s`) | `4.63 / 21.31 / 28.54 ms` | `95.7 MB` (`1.71`) |

- **Rules vs. Raw LLM (`P0 → P1`):** Accuracy **`14/15 → 15/15 (100%)`** (naive `P0` falsely accepted Case #9 *Beer 620 ml for 330 ml*), **`0`** silent guesses, **`$0.00`** on warm repeats.
- **Qdrant L2 Paraphrase Cache (`P2` & Local `bge-m3` + 4 MB Adapter):** **`10/10 (100%)`** bilingual paraphrase hits (`0` LLM calls), cutting look-alike trap false positives from `46.7% → 0.0%` at `125 ms` local `$0` cost.
- **Reliability & Parity:** **`12/12` chaos tests PASS** across all 3 runtimes · Live Shadow Compare **`30/30 (100%) all_agree = True`** (`Go 7.7ms` · `Rust 9.0ms` · `Python 11.9ms`).
- **Full Results & Raw Telemetry:** [BUYAMIA-Official-30-Results.pdf](BUYAMIA-Official-30-Results.pdf) · [official_30_results.csv](final-test/official_30_results.csv) · [official_benchmark_3x4.json](final-test/official_benchmark_3x4.json) · [exp5_finetune_hybrid_e2e_results.json](final-arch/exp5_finetune_hybrid_e2e_results.json)

---

## Repository Structure

```text
.
├── Makefile                             # Platform-agnostic workflow commands (make run, build, test, eval)
├── docker-compose.yml                   # One-command multi-arch stack (macOS ARM64/x64, Linux, WSL, Windows)
├── .env.example                         # Safe environment template (zero secrets)
├── .gitignore                           # Ignores .env, build outputs, binaries, node_modules, caches
├── README.md                            # Project overview & cross-platform setup guide
├── WRITEUP.md                           # 2-page engineering write-up
├── BUYAMIA-WriteUp.pdf                  # Rendered 2-page engineering write-up (A4 Portrait)
├── BUYAMIA-Official-30-Results.pdf      # Rendered 30-case evaluation table (A4 Landscape)
├── BUYAMIA-Technical-Presentation.pdf   # 12-slide technical presentation deck
│
├── services/
│   ├── python-fastapi/                  # Option A (:8001) — Python 3.13 + FastAPI + asyncpg + Dockerfile
│   ├── rust-actix/                      # Option B (:8002) — Rust 1.100 + Actix-web 4 (--release) + Dockerfile
│   ├── go-fiber/                        # Option C (:8003) — Go 1.27 + Fiber v3 + pgxpool + Dockerfile
│   └── router/                          # Traffic Router, /check Evaluator UI, Shadow Compare & Marketplace (:8010)
│
├── web/                                 # React 19 + TypeScript + Tailwind Buyer/Seller/HITL Workbench
├── cli/                                 # Universal CLI File Evaluator (.json, .csv, .xlsx)
├── final-test/                          # Official 30-case evaluation CSV/JSON & benchmark harness
├── final-arch/                          # Local GBDT + 4 MB Contrastive bge-m3 adapter & E2E verification scripts
├── infra/                               # PostgreSQL 16 schema (init.sql) & diagnostic probes
├── scripts/                             # Start/stop scripts & readiness launcher (wait_and_open.py)
└── docs/presentation/                   # HTML sources & Playwright PDF builders
```
