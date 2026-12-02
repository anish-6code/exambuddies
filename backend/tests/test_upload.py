from .helpers import make_pdf, make_pptx


def test_rejects_wrong_type(client):
    r = client.post("/documents", files={"file": ("notes.txt", b"hello", "text/plain")})
    assert r.status_code == 400


def test_rejects_empty_file(client):
    r = client.post("/documents", files={"file": ("a.pdf", b"", "application/pdf")})
    assert r.status_code == 400


def test_corrupt_pdf_is_marked_failed(client):
    r = client.post("/documents", files={"file": ("bad.pdf", b"%PDF-1.4 junk", "application/pdf")})
    assert r.status_code == 200
    assert r.json()["status"] == "failed" and r.json()["error"]


def test_upload_pdf_and_read_text(client, tmp_path):
    pdf = make_pdf(tmp_path / "book.pdf", ["Chapter 1 Introduction to databases", "Chapter 2 ER model"])
    r = client.post("/documents", files={"file": ("book.pdf", pdf.read_bytes(), "application/pdf")},
                    data={"doc_type": "book"})
    doc = r.json()
    assert doc["status"] == "parsed" and doc["pages"] == 2 and doc["doc_type"] == "book"

    units = client.get(f"/documents/{doc['id']}/text").json()["units"]
    assert units[1]["number"] == 2 and "ER model" in units[1]["text"]
    assert client.get("/documents/99999").status_code == 404


def test_upload_pptx(client, tmp_path):
    deck = make_pptx(tmp_path / "deck.pptx")
    r = client.post("/documents", files={"file": ("deck.pptx", deck.read_bytes(), "application/octet-stream")})
    assert r.json()["status"] == "parsed" and r.json()["pages"] == 2
