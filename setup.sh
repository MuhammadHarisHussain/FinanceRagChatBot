#!/usr/bin/env bash
# First-time setup for Linux and macOS
set -e
cd "$(dirname "$0")"
PY=""
for name in python3.12 python3.13 python3.11 python3; do
  if command -v "$name" >/dev/null && "$name" -c 'import sys; sys.exit(not (3,11) <= sys.version_info[:2] <= (3,13))'; then PY="$name"; break; fi
done
[ -n "$PY" ] || { echo "Install Python 3.12 first: https://www.python.org/downloads/"; exit 1; }
command -v ollama >/dev/null || { echo "Install Ollama first: https://ollama.com/download"; exit 1; }
[ -f .env ] || cp .env.example .env
echo "1/3  Python packages"
[ -d backend/.venv ] || "$PY" -m venv backend/.venv
backend/.venv/bin/python -m pip install --upgrade pip -q
backend/.venv/bin/python -m pip install -r backend/requirements.txt
echo "2/3  Language model"
MODEL=$(grep -E '^LLM_MODEL=' .env | cut -d= -f2 | tr -d '\r')
ollama pull "${MODEL:-qwen3:4b-instruct}"
echo "3/3  Search and Docling models"
(cd backend && .venv/bin/python download_models.py)
echo "Setup is complete. Run ./start.sh"
