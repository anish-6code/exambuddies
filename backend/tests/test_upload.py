def test_rejects_wrong_type(client):
    r = client.post("/documents", files={"file": ("notes.txt", b"hello", "text/plain")})
    assert r.status_code == 400


def test_rejects_empty_file(client):
    r = client.post("/documents", files={"file": ("a.pdf", b"", "application/pdf")})
    assert r.status_code == 400


def test_upload_and_fetch(client):
    r = client.post(
        "/documents",
        files={"file": ("deck.pdf", b"%PDF-1.4 fake", "application/pdf")},
        data={"doc_type": "slides"},
    )
    assert r.status_code == 200, r.text
    doc = r.json()
    assert doc["kind"] == "pdf" and doc["doc_type"] == "slides"
    assert len(doc["file_hash"]) == 64

    assert client.get(f"/documents/{doc['id']}").json()["filename"] == "deck.pdf"
    assert client.get("/documents/99999").status_code == 404
