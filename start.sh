#!/usr/bin/env bash
# Starts chessai and opens it in the browser. Extra options go to chessai:
#   bash start.sh --port 8080

set -euo pipefail
cd "$(dirname "$0")"

[ -x .venv/bin/chessai ] || { echo "Run this first:  bash setup.sh"; exit 1; }
. ./scripts/start_ollama.sh
start_ollama || echo "Ollama isn't running, so you will see plain facts instead of its explanations."
exec .venv/bin/chessai "$@"
