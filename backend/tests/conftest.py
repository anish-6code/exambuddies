import os
import tempfile

import pytest

# Point the app at a throwaway database before it is imported. Set TEST_DATABASE_URL to run the
# suite against Postgres instead (its tables are dropped and re-created).
_tmp = tempfile.mkdtemp(prefix="exambuddies-test-")
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL") or f"sqlite:///{_tmp}/test.db"
os.environ["RAG_DIR"] = f"{_tmp}/rag_store"


@pytest.fixture(scope="session", autouse=True)
def fresh_postgres():
    """Start a Postgres test run from empty tables (SQLite runs already use a new file)."""
    if os.environ.get("TEST_DATABASE_URL"):
        from sqlmodel import SQLModel

        from app.db import engine

        SQLModel.metadata.drop_all(engine)
    yield


@pytest.fixture(autouse=True)
def empty_tables():
    """Each test starts from empty tables (exam names must be unique, and tests reuse names)."""
    from sqlmodel import SQLModel

    from app.db import engine

    SQLModel.metadata.drop_all(engine)
    SQLModel.metadata.create_all(engine)
    yield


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
