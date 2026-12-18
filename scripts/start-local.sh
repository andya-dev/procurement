#!/usr/bin/env bash
# Start all BUYAMIA Like-for-Like Price Check services natively on macOS / Linux / WSL
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PYTHON_BIN="$(command -v python3 || command -v python)"
LOG_DIR="$ROOT_DIR/.local-logs"
mkdir -p "$LOG_DIR"

# Load .env if present (create from .env.example if missing)
if [ ! -f "$ROOT_DIR/.env" ]; then
  cp "$ROOT_DIR/.env.example" "$ROOT_DIR/.env"
fi
set -a
# shellcheck disable=SC1091
source "$ROOT_DIR/.env"
set +a

echo "Starting BUYAMIA Like-for-Like Price Check Fleet (macOS/Linux/WSL)..."

REQUIRED="A"
(cd "$ROOT_DIR/services/python-fastapi" && "$PYTHON_BIN" -m uvicorn app.api.main:app --host 127.0.0.1 --port 8001 > "$LOG_DIR/python.log" 2>&1) &
echo $! > "$LOG_DIR/python.pid"

if [ -x "$ROOT_DIR/services/rust-actix/target/release/buyamia-lfl-option-b-rust" ]; then
  (cd "$ROOT_DIR/services/rust-actix" && ./target/release/buyamia-lfl-option-b-rust > "$LOG_DIR/rust.log" 2>&1) &
  echo $! > "$LOG_DIR/rust.pid"
  REQUIRED="${REQUIRED},B"
else
  echo "  [info] Rust release binary not built yet (optional: cd services/rust-actix && cargo build --release)"
fi

if [ -x "$ROOT_DIR/services/go-fiber/option-c-server" ]; then
  (cd "$ROOT_DIR/services/go-fiber" && ./option-c-server > "$LOG_DIR/go.log" 2>&1) &
  echo $! > "$LOG_DIR/go.pid"
  REQUIRED="${REQUIRED},C"
else
  echo "  [info] Go binary not built yet (run: cd services/go-fiber && go build -o option-c-server ./cmd/server)"
fi

(cd "$ROOT_DIR/services/router" && "$PYTHON_BIN" -m uvicorn main:app --host 127.0.0.1 --port 8010 > "$LOG_DIR/router.log" 2>&1) &
echo $! > "$LOG_DIR/router.pid"

# Wait until 100% of started backends report status == "ok" and auto-open http://localhost:8010/check
"$PYTHON_BIN" "$ROOT_DIR/scripts/wait_and_open.py" \
  --url "http://127.0.0.1:8010" \
  --display-url "http://localhost:8010" \
  --require "$REQUIRED" \
  --open-path "/check" \
  --timeout 90
