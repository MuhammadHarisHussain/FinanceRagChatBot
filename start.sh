#!/usr/bin/env bash
cd "$(dirname "$0")/backend"
[ -d .venv ] || { echo "Run ./setup.sh first."; exit 1; }
echo "Open http://localhost:8000 in your browser. Press Ctrl+C here to stop."
exec .venv/bin/python -m uvicorn main:app --host 127.0.0.1 --port 8000
