#!/usr/bin/env bash
# Stop all native local BUYAMIA Like-for-Like Price Check services on macOS / Linux / WSL
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LOG_DIR="$ROOT_DIR/.local-logs"

for svc in python rust go router; do
  if [ -f "$LOG_DIR/$svc.pid" ]; then
    PID="$(cat "$LOG_DIR/$svc.pid")"
    if kill -0 "$PID" 2>/dev/null; then
      kill "$PID" 2>/dev/null || true
      echo "Stopped $svc (PID $PID)"
    fi
    rm -f "$LOG_DIR/$svc.pid"
  fi
done

echo "All local Like-for-Like services stopped."
