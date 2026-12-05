"""Uploaded files are not kept: their text lives in the database (works on hosts with temporary disks)."""
import json

from sqlmodel import Session, select

from app import content
from app.db import Document, DocumentContent, engine, engine_url

from .helpers import make_book


def upload(client, path):
    r = client.post("/documents", files={"file": (path.name, path.read_bytes(), "application/pdf")},
                    data={"doc_type": "book"})
    assert r.status_code == 200, r.text
    return r.json()


def test_text_comes_from_the_database_not_disk(client, tmp_path):
    book = make_book(tmp_path / "book.pdf", bookmarks=True)
    doc = upload(client, book)
    book.unlink()  # the original is gone, as on a fresh server
    content._cache.clear()  # and nothing is cached in memory

    with Session(engine) as db:
        row = db.exec(select(DocumentContent).where(DocumentContent.file_hash == doc["file_hash"])).one()
        assert json.loads(row.bookmarks_json) and len(json.loads(row.page_labels_json)) == doc["pages"]
        assert db.get(Document, doc["id"]).stored_path == ""

    units = client.get(f"/documents/{doc['id']}/text").json()["units"]
    assert len(units) == doc["pages"] and any("Normalization" in u["text"] for u in units)
    toc = client.get(f"/documents/{doc['id']}/toc", params={"rebuild": True}).json()
    assert toc["source"] == "bookmarks"  # bookmarks were saved too


def test_same_file_twice_is_stored_once(client, tmp_path):
    book = make_book(tmp_path / "twice.pdf", bookmarks=False, front_pages=2)
    a, b = upload(client, book), upload(client, book)
    assert a["id"] != b["id"] and a["file_hash"] == b["file_hash"]
    with Session(engine) as db:
        rows = db.exec(select(DocumentContent).where(DocumentContent.file_hash == a["file_hash"])).all()
    assert len(rows) == 1


def test_older_uploads_on_disk_are_moved_into_the_database(client, tmp_path):
    book = make_book(tmp_path / "legacy.pdf", bookmarks=True)
    with Session(engine) as db:
        doc = Document(filename="legacy.pdf", stored_path=str(book), file_hash="legacy-" + tmp_path.name,
                       kind="pdf", doc_type="book", pages=20, status="parsed")
        db.add(doc)
        db.commit()
        db.refresh(doc)
    assert client.get(f"/documents/{doc.id}/text").status_code == 200
    content._cache.clear()
    book.unlink()
    assert client.get(f"/documents/{doc.id}/text").status_code == 200  # now read from the database


def test_missing_text_asks_for_a_new_upload(client):
    with Session(engine) as db:
        doc = Document(filename="lost.pdf", file_hash="nothing-stored", kind="pdf", pages=3, status="parsed")
        db.add(doc)
        db.commit()
        db.refresh(doc)
    r = client.get(f"/documents/{doc.id}/text")
    assert r.status_code == 410 and "upload it again" in r.json()["detail"]


def test_database_urls():
    neon = "postgresql://user:pw@ep-x.neon.tech/neondb?sslmode=require"
    assert engine_url(neon) == "postgresql+psycopg://user:pw@ep-x.neon.tech/neondb?sslmode=require"
    assert engine_url("postgres://u:p@h/db") == "postgresql+psycopg://u:p@h/db"
    assert engine_url("sqlite:///x.db") == "sqlite:///x.db"
