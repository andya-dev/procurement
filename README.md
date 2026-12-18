# BUYAMIA — Like-for-Like Price Check API & Workbench

**Production-ready B2B hospitality procurement price-comparison engine** engineered for the BUYAMIA Senior AI Engineer Assessment.

Normalizes messy Indonesian and English supplier quotes against hotel baseline items using **deterministic Indonesian unit/pack parsing**, **exact `Decimal` financial math**, a **hard Zero-Silent-Guess policy veto**, a **tiered semantic AI funnel (`P0 → P3`)**, **PostgreSQL 16 ACID auditability**, and a **live Buyer / Seller / HITL Web Workbench**.

| Document | Purpose |
| :--- | :--- |
| **[BUYAMIA-WriteUp.pdf](BUYAMIA-WriteUp.pdf)** · [WRITEUP.md](WRITEUP.md) | Executive engineering write-up (strictly 2 pages) for founder/leadership review |
| **[BUYAMIA-Official-30-Results.pdf](BUYAMIA-Official-30-Results.pdf)** · [OFFICIAL-30-CASES-REPORT.md](final-test/OFFICIAL-30-CASES-REPORT.md) | Official Buyamia 30-case table PDF & CSV/JSON (**`15/15` Answer Keys Exact** + `15/15` Blind audited) |
| **[BENCHMARK-OFFICIAL-3X4-SUMMARY-AND-RANKING.md](final-test/BENCHMARK-OFFICIAL-3X4-SUMMARY-AND-RANKING.md)** | **Official 30-Case 3×4 Benchmark Summary & `#1 → #12` Rankings** (+ [Factorial](final-test/BENCHMARK-OFFICIAL-FACTORIAL-3X4-REPORT.md) & [A/B/C](final-test/BENCHMARK-OFFICIAL-ABC-REPORT.md)) |
| **[FINAL-ARCH-TUNING-AND-GPU-ECONOMICS.md](final-arch/FINAL-ARCH-TUNING-AND-GPU-ECONOMICS.md)** | **Base vs. Locally Trained/Tuned Stack (RTX 4050 GBDT + Contrastive `bge-m3` + Ollama 7B) & Cloud GPU Breakeven (`req/s`)** |
| **[PRESENTATION-EXECUTIVE-SUMMARY.md](final-arch/PRESENTATION-EXECUTIVE-SUMMARY.md)** | **Slide-Ready Storytelling Executive Summary** (`Cloud API Only` → `BasicFlow (P1 L1)` → `AdvancedFlow (L2)` → `FineTune Hybrid` → `Self Hosted GPU`, 9 comparison tables) |
| **[BUYAMIA-Technical-Presentation.pdf](BUYAMIA-Technical-Presentation.pdf)** | 12-slide A4 Landscape CEO & CTO deck (business problem, 4-gate design, FineTune Hybrid algorithm, official 30-case proof & scale economics) |
| **[BENCHMARK-3X4-SUMMARY-AND-RANKING.md](docs/benchmarks/BENCHMARK-3X4-SUMMARY-AND-RANKING.md)** | 100-item catalog stress flowcharts, Big-O cost analysis, and sorted `#1 → #12` rankings |
| **[BENCHMARK-FACTORIAL-3X4-REPORT.md](docs/benchmarks/BENCHMARK-FACTORIAL-3X4-REPORT.md)** | Full zero-429 telemetry across 3 frameworks × 4 cloud-native profiles (100-item catalog) |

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

## System Architecture

```mermaid
flowchart LR
    UI["Buyer / Seller / HITL Workbench\nhttp://localhost:8010"] --> RTR["Traffic Router (:8010)\nDirect · Canary · Shadow Compare"]
    RTR --> A["Option A (:8001)\nPython 3.13 + FastAPI"]
    RTR --> B["Option B (:8002)\nRust 1.100 + Actix-web 4"]
    RTR --> C["Option C (:8003)\nGo 1.27 + Fiber v3"]
    A & B & C --> CORE["1. Indonesian Unit AST & Exact Decimal Math\n2. 0-Token Fast Path & Redis L1 Singleflight\n3. Optional Qdrant L2 Semantic Cache (P2)\n4. Batched Gemini 3.5-Flash-Lite + Zero-Guess Veto"]
    CORE --> PG["PostgreSQL 16 ACID Audit\n+ HITL Clarification Flywheel"]
```

### Core Guarantees
1. **Zero Silent Guessing:** Ambiguous packs (`1 dus`, `1 tray`, `1 pack` without inner quantity) and cross-dimension pairs (`kg` vs `liter` without verified density) **never** produce a guessed price (`converted_price_idr: null`, `match: "unsure"`, `flags: ["unit_mismatch"]`, and **strictly 1 clear question**).
2. **Deterministic Financial Math:** All price conversions run in exact `Decimal` (`ROUND_HALF_UP`) with anomaly guards for `Rp 0`, missing-zero typos (`<= -60%`), and 12×/24× carton confusion (`>= +300%`).
3. **Dynamic Architecture Profiles (`X-Arch-Profile` Header):**
   - `P1_HYBRID_L1` *(Default Production)* — Deterministic Fast Path + Redis L1 + Batched `gemini-3.5-flash-lite`. Cost: **`O((1 - α)U)`** cold, **`O(1)` (`$0`)** warm.
   - `P2_HYBRID_L1_L2` — Adds Cloud `gemini-embedding-001` → **Qdrant Named Multi-Vectors** (`text_dense` 768d + `image_dense` 512d `on_disk` + `lexical_sparse` IDF) with **`is_tenant: true`** HNSW & **INT8 quantization** (`cosine >= 0.93`). Cost: **`O(K)`** cold (`K <= (1 - α)U`), **`O(1)`** warm.
   - `P3_CLOUD_CASCADE` — Adds Tier-2 `gemini-3.5-flash` escalation when Tier-1 confidence `< 0.85`.
   - `P0_NAIVE_CLOUD` — Uncached baseline for ablation comparison. Cost: `O(N)` forever.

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

## Controlled 3×4 Benchmark Summary (`0` Rate-Limit Fallbacks · Fresh Run `2026-12-16`)

Measured from a clean 0-state baseline using official Dec 2026 Google Gemini API pricing (`gemini-3.5-flash-lite` `$0.30/$2.50` per 1M · `gemini-3.5-flash` `$1.50/$9.00` · `gemini-embedding-001` `$0.15/1M`), Qdrant Named Multi-Vectors (`is_tenant: true` + INT8), equalized in-process singleflight, HTTP/2 pooling, PostgreSQL 16 ACID writes, and external OS `psutil` RSS:

| Framework (`Same P1_HYBRID_L1`) | 30 Hard Cases | 100-Item Cold Cost (`0` 429s) | Pure 300-Req ACID Throughput | Server `p50 / p99 / max` | True OS RAM (`rps/MB`) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Rust `1.100` · `Actix-web 4`** | **`33/33` (`100.0%`)** | `$0.02427` (`Rp 388`) | **`264.3 req/s`** (`1.14s`) | `2.39 / 7.76 / 13.31 ms` | `39.32 MB` (`6.72`) |
| **Go `1.27` · `Fiber v3`** | **`33/33` (`100.0%`)** | **`$0.02426` (`Rp 388`)** | `231.8 req/s` (`1.29s`) | **`2.24 / 7.19 / 7.60 ms`** | **`31.96 MB` (`7.25`)** |
| **Python `3.13` · `FastAPI`** | **`33/33` (`100.0%`)** | `$0.02440` (`Rp 390`) | `156.7 req/s` (`1.91s`) | `32.73 / 143.2 / 156.3 ms` | `95.52 MB` (`1.64`) |

- **`P0 → P1` Architecture ROI:** Accuracy **`93.9% → 100.0%`**, LLM calls **`-73.3%`** (`30 → 8`), Cloud cost **`-74.3%`**, median latency **`2,610 ms → 2.08 ms`**.
- **`P1 → P2` (+ Qdrant Multi-Vector L2):** **`10`** bilingual paraphrase hits on 100 items → extra **`-19.2%`** LLM call reduction (`52 → 42`) and **`-17.5%`** net spend reduction (`$0.02001 / 100 items` ≈ `Rp 320`).
- **Provider-Agnostic Upside:** Switching the judge to **OpenAI `GPT-6 Luna` (`$0.10/$0.50`) + `text-embedding-3-small` (`$0.02/1M`)** reduces cost another **`-74.6%`** (`$0.00618 / 100 items` on `P1`, `$0.00506` on `P2`).
- **Official Buyamia 30-Case Sample File ([OFFICIAL-30-CASES-REPORT.md](final-test/OFFICIAL-30-CASES-REPORT.md)):** **`15/15` (`100.0%`)** exact match & exact converted price on all odd answer keys + **`15/15`** audited clean even cases, **`0`** silent guesses, **`0`** fallbacks (`$0.0140` / `Rp 224` for 30 cold cases → `$0.0467` / `Rp 747` per 100 unseen items on Gemini `3.5-flash-lite`, or `$0.0126` / `Rp 201` on `GPT-6 Luna`).
- **Chaos & Parity:** **`4/4 PASS`** on all 3 frameworks · Shadow Compare **`all_agree = True`** (`Go 16.9ms` · `Rust 18.4ms` · `Python 25.5ms`).

---

## Repository Structure

```text
.
├── Makefile                         # Platform-agnostic workflow commands (make run, build, test, eval)
├── docker-compose.yml               # One-command multi-arch stack (macOS ARM64/x64, Linux, WSL, Windows)
├── .env.example                     # Safe environment template (zero secrets)
├── .gitignore                       # Ignores .env, build outputs, binaries, node_modules, caches
├── README.md                        # Project overview & cross-platform guide
├── WRITEUP.md                       # Executive <= 2-page assessment write-up
├── WALKTHROUGH-20MIN-SCRIPT.md      # 20-minute live interview walkthrough script
│
├── services/
│   ├── python-fastapi/              # Option A (:8001) — Python 3.13 + FastAPI + asyncpg + Dockerfile
│   ├── rust-actix/                  # Option B (:8002) — Rust 1.100 + Actix-web 4 (--release) + Dockerfile
│   ├── go-fiber/                    # Option C (:8003) — Go 1.27 + Fiber v3 + pgxpool + Dockerfile
│   └── router/                      # Traffic Router, 3-Engine Shadow Comparator & UI Host (:8010) + Dockerfile
│
├── web/                             # React 19 + TypeScript + Tailwind Buyer/Seller/HITL Workbench
├── cli/                             # Universal CLI File Evaluator (.json, .csv, .xlsx)
├── final-test/                      # Official Buyamia 30-Case evaluation, 3×4 benchmarks & reports
├── final-arch/                      # Locally trained GBDT + RTX 4050 Contrastive bge-m3 + Ollama 7B & Cloud GPU breakeven
├── benchmarks/                      # Reproducible 3×4 Zero-429 benchmark harness & ultimate_results.json
├── datasets/                        # 30 labeled hard hospitality cases & 100-item catalog benchmark
├── infra/                           # PostgreSQL 16 schema (init.sql) & diagnostic probes
├── scripts/                         # Native start/stop scripts (.sh for macOS/Linux/WSL, .ps1 for Windows)
└── docs/
    ├── architecture/                # R&D design specs (01–05): unit grammar, edge cases, stack audit
    ├── benchmarks/                  # 3×4 Summary & Big-O Ranking, Factorial Report, ABC Report
    └── notes/                       # Assessment brief & progress tracker
```
