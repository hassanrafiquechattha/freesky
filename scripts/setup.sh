#!/usr/bin/env sh
# FreeSky POSIX setup: free/local-first, no API key required.
set -eu
cd "$(dirname "$0")/.."
PYTHON="${PYTHON:-python3}"
MODEL="${FREESKY_MODEL:-qwen3-vl:8b-instruct}"
LOCAL="${1:-ollama}"
"$PYTHON" -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -e .
.venv/bin/freesky init --local "$LOCAL" --model "$MODEL"
echo "Next: start $LOCAL with a vision model, then run .venv/bin/freesky doctor"
