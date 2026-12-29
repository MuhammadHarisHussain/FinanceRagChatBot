"""Settings. Change them in the .env file in the project folder, not here."""
import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

DATA = Path(os.getenv("DATA_DIR") or ROOT / "data")
REPORTS, CACHE, INDEX = DATA / "reports", DATA / "cache", DATA / "index"
ANSWERS = DATA / "answers.json"  # finished answers, so the same question is not written twice
FRONTEND = ROOT / "frontend" / "dist"

OLLAMA_URL = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434")
LLM_MODEL = os.getenv("LLM_MODEL", "qwen3:4b-instruct")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()  # empty: everything stays on this computer
GEMINI_MODEL = os.getenv("GEMINI_MODEL") or "gemini-3.8-flash"
GEMINI_BACKUP_MODEL = os.getenv("GEMINI_BACKUP_MODEL", "gemini-3.5-flash-lite")  # used when the first one is busy
LLM_CONTEXT = int(os.getenv("LLM_CONTEXT", "16384"))

EMBED_MODEL = os.getenv("EMBED_MODEL", "BAAI/bge-m3")
RERANK_MODEL = os.getenv("RERANK_MODEL", "BAAI/bge-reranker-v2-m3")
SEARCH_DEVICE = os.getenv("SEARCH_DEVICE", "cpu")
RERANK_POOL = int(os.getenv("RERANK_POOL", "12"))
DOCLING_DEVICE = os.getenv("DOCLING_DEVICE", "auto")
