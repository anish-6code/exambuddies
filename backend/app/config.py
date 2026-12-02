import os
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BACKEND_DIR / ".env")


def _path(value: str) -> Path:
    p = Path(value)
    return p if p.is_absolute() else (BACKEND_DIR / p).resolve()


SUMMARY_MODEL = os.getenv("SUMMARY_MODEL", "claude-opus-5-5")
SLIDE_MODEL = os.getenv("SLIDE_MODEL", "claude-opus-5-5")
UPLOAD_DIR = _path(os.getenv("UPLOAD_DIR", "../uploads"))
DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{BACKEND_DIR / 'exambuddies.db'}")
FRONTEND_ORIGIN = os.getenv("FRONTEND_ORIGIN", "http://localhost:3000")
MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "100"))

UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
