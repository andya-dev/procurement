# ==============================================================================
# BUYAMIA Like-for-Like Price Check — Platform-Agnostic Makefile
# Works on macOS (Apple Silicon & Intel), Linux, WSL2, and Windows (Git Bash/Make)
# ==============================================================================

.DEFAULT_GOAL := help

# Auto-detect Docker Compose v2 (`docker compose`) vs v1 (`docker-compose`)
COMPOSE := $(shell docker compose version >/dev/null 2>&1 && echo "docker compose" || echo "docker-compose")

# Auto-detect Python binary (`python3` on macOS/Linux/WSL, `python` on Windows)
PYTHON  := $(shell command -v python3 >/dev/null 2>&1 && echo "python3" || echo "python")

# Configurable Router port (override with `make run ROUTER_PORT=8080` if 8010 is busy)
ROUTER_PORT ?= 8010

# Default CLI evaluator arguments (override with `make eval FILE=path/to/file.xlsx ENGINE=a PROFILE=P1_HYBRID_L1`)
FILE    ?= datasets/synthetic_30_cases.json
ENGINE  ?= c
PROFILE ?= P1_HYBRID_L1
OUT     ?= cli/outputs/eval_report.json

.PHONY: help env infra build build-all run up run-all stop restart logs ps health \
        smoke reset-demo test test-python test-router test-go test-rust coverage eval benchmark \
        build-local run-local stop-local clean

help: ## Show all available Make targets
	@echo ""
	@echo "BUYAMIA Like-for-Like Price Check — Available Commands"
	@echo "======================================================"
	@awk 'BEGIN {FS = ":.*## "} /^[a-zA-Z0-9_-]+:.*## / {printf "  \033[36m%-16s\033[0m %s\n", $$1, $$2}' $(MAKEFILE_LIST)
	@echo ""
	@echo "Examples:"
	@echo "  make env && make run"
	@echo "  make run-all"
	@echo "  make eval FILE=datasets/synthetic_30_cases.json ENGINE=c PROFILE=P1_HYBRID_L1"
	@echo ""

env: ## Create .env from .env.example if it does not already exist
	@if [ ! -f .env ]; then \
		cp .env.example .env; \
		echo "Created .env from .env.example — set GEMINI_API_KEY in .env before running."; \
	else \
		echo ".env already exists (kept untouched)."; \
	fi

infra: ## Start only shared data infra (PostgreSQL 16 + Redis 7 + Qdrant) via Docker
	$(COMPOSE) up -d postgres redis qdrant

build: ## Build Docker images (Python FastAPI + Go Fiber v3 + Router & React UI)
	$(COMPOSE) build

build-all: ## Build ALL Docker images including Rust Actix-web 4 (--release)
	$(COMPOSE) --profile all-engines build

run: env ## Build & start stack in Docker (PG16 + Redis + Qdrant + Python + Go + Router) & open /check UI
	$(COMPOSE) up -d --build
	@$(PYTHON) scripts/wait_and_open.py --url http://127.0.0.1:$(ROUTER_PORT) --display-url http://localhost:$(ROUTER_PORT) --require A,C --open-path /check --timeout 90
	@echo "Run 'make smoke' to verify API + SSE, 'make reset-demo' to reset demo data, or 'make logs' to tail logs."

up: run ## Alias for 'make run'

run-all: env ## Build & start FULL 3-engine fleet in Docker (Python + Rust + Go + Router) & open /check UI
	$(COMPOSE) --profile all-engines up -d --build
	@$(PYTHON) scripts/wait_and_open.py --url http://127.0.0.1:$(ROUTER_PORT) --display-url http://localhost:$(ROUTER_PORT) --require A,B,C --open-path /check --timeout 120

stop: ## Stop all Docker containers (preserves PostgreSQL volume data)
	$(COMPOSE) --profile all-engines down

restart: stop run ## Restart Docker stack cleanly

ps: ## Show running container status
	$(COMPOSE) --profile all-engines ps

logs: ## Tail Docker logs across all running services
	$(COMPOSE) --profile all-engines logs -f --tail=100

health: ## Check fleet health on Router (:$(ROUTER_PORT)/v1/health)
	@curl -fsS http://127.0.0.1:$(ROUTER_PORT)/v1/health | $(PYTHON) -m json.tool

smoke: ## Run 1-command live API + Redis SSE + Like-for-Like smoke check against :$(ROUTER_PORT)
	@echo "1) Checking fleet health & Redis Pub/Sub SSE..."
	@curl -fsS http://127.0.0.1:$(ROUTER_PORT)/v1/health | $(PYTHON) -m json.tool
	@echo ""
	@echo "2) Running live Like-for-Like price check (3-quote UHT Milk scenario)..."
	@curl -fsS -X POST http://127.0.0.1:$(ROUTER_PORT)/route/c/v1/check \
		-H "Content-Type: application/json" \
		-H "X-Arch-Profile: P1_HYBRID_L1" \
		-d '{"client_item":{"name":"Susu UHT Full Cream Greenfields","unit":"1 L","quantity":24,"current_price":22000},"offers":[{"supplier_name":"PT Bali Dairy Direct","product_name":"Greenfields Fresh UHT Milk Full Cream","pack_description":"karton 12 x 1L","price":240000},{"supplier_name":"UD Ubud Beverage Supply","product_name":"Greenfields UHT Full Cream","pack_description":"1 dus","price":235000},{"supplier_name":"CV Denpasar Grosir","product_name":"Frisian Flag Kental Manis Putih","pack_description":"kaleng 370g","price":12500}]}' \
		| $(PYTHON) -m json.tool

reset-demo: ## Reset Sinta <-> Rina marketplace demo state back to clean seeded baseline
	@curl -fsS -X POST http://127.0.0.1:$(ROUTER_PORT)/api/marketplace/reset-demo | $(PYTHON) -m json.tool

test-python: ## Run Python FastAPI unit & integration test suite (pytest + coverage)
	cd services/python-fastapi && $(PYTHON) -m pytest --cov=app --cov-report=term-missing -q

test-router: ## Run Router & Marketplace Clean-Architecture domain + API tests (pytest + coverage)
	cd services/router && $(PYTHON) -m pytest --cov=domain --cov=marketplace --cov-report=term-missing -q

test-go: ## Run Go 1.27 Fiber v3 unit tests with coverage
	cd services/go-fiber && GOTOOLCHAIN=auto go test -cover ./...

test-rust: ## Run Rust 1.100 Actix-web 4 unit & compile-time zero-guess tests
	cd services/rust-actix && cargo test --release

test: test-python test-router test-go test-rust ## Run ALL unit & integration test suites (Python + Router + Go + Rust)

coverage: test-python test-router test-go ## Print test coverage summary across Python, Router, and Go

eval: ## Run CLI evaluator on a .json/.csv/.xlsx file (override FILE=, ENGINE=, PROFILE=)
	$(PYTHON) cli/evaluate_file.py "$(FILE)" --engine "$(ENGINE)" --profile "$(PROFILE)" --output "$(OUT)"

benchmark: ## Run full Zero-429 3x4 apples-to-apples benchmark suite
	$(PYTHON) benchmarks/ultimate_apples_to_apples.py

deck: ## Rebuild BUYAMIA-Technical-Presentation.pdf (A4 Landscape) from HTML + Chart.js
	$(PYTHON) docs/presentation/build_pdf.py

build-local: ## Build Web UI + Go + Rust natively on host (non-Docker dev mode)
	cd web && npm install && npm run build
	cd services/go-fiber && GOTOOLCHAIN=auto go build -ldflags="-s -w" -o option-c-server ./cmd/server
	cd services/rust-actix && cargo build --release

run-local: infra ## Start native host services (macOS/Linux/WSL via scripts/start-local.sh)
	@chmod +x scripts/start-local.sh scripts/stop-local.sh
	@./scripts/start-local.sh

stop-local: ## Stop native host services (macOS/Linux/WSL via scripts/stop-local.sh)
	@chmod +x scripts/stop-local.sh
	@./scripts/stop-local.sh

clean: ## Stop containers, remove volumes, and clean local build artifacts
	$(COMPOSE) --profile all-engines down -v --remove-orphans
	rm -rf web/dist cli/outputs services/python-fastapi/.pytest_cache
