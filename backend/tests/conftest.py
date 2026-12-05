import os
import tempfile

import pytest

# Point the app at a throwaway database and upload folder before it is imported.
_tmp = tempfile.mkdtemp(prefix="exambuddies-test-")
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp}/test.db"
os.environ["UPLOAD_DIR"] = os.path.join(_tmp, "uploads")


@pytest.fixture
def client():
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as c:  # "with" runs startup, which creates the tables
        yield c


@pytest.fixture
def mapped_topic(client, tmp_path, monkeypatch):
    """An exam with a book and 'Normalization' mapped to printed pages 12-14."""
    from app import ai

    from .helpers import make_book

    monkeypatch.setattr(ai, "ask_json", lambda *a, **k: {"matches": []})
    exam = client.post("/exams", json={"name": "DBMS", "subject": "Databases", "topics_text": "Normalization"}).json()
    book = make_book(tmp_path / "book.pdf", bookmarks=True, front_pages=3)
    client.post("/documents", files={"file": ("book.pdf", book.read_bytes(), "application/pdf")},
                data={"doc_type": "book", "exam_id": str(exam["id"])})
    rows = client.post(f"/exams/{exam['id']}/map-topics").json()["rows"]
    return rows[0]
