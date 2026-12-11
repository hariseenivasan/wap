#!/bin/bash
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$SCRIPT_DIR"
PYTHON_BIN="${PYTHON_BIN:-$(command -v python3)}"
LOGS_DIR="${LOGS_DIR:-$SCRIPT_DIR/logs}"
mkdir -p "$LOGS_DIR"
while true; do
  "$PYTHON_BIN" -m uvicorn src.server:app --host 0.0.0.0 --port "${PORT:-3001}" >> "$LOGS_DIR/wap_out.log" 2>> "$LOGS_DIR/wap_err.log"
  sleep 2
done
