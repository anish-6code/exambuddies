import os
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BACKEND_DIR / ".env")


SUMMARY_MODEL = os.getenv("SUMMARY_MODEL", "claude-opus-5-5")
SLIDE_MODEL = os.getenv("SLIDE_MODEL", "claude-opus-5-5")
DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{BACKEND_DIR / 'exambuddies.db'}")
# One or more frontend URLs allowed to call the API, comma-separated
# (e.g. "https://exambuddies.vercel.app,http://localhost:3000").
FRONTEND_ORIGINS = [o.strip().rstrip("/") for o in os.getenv("FRONTEND_ORIGIN", "http://localhost:3000").split(",") if o.strip()]
MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "100"))
# Where the local RAG engine keeps each document's trained vectors and index
RAG_DIR = os.getenv("RAG_DIR", str(BACKEND_DIR / "rag_store"))

