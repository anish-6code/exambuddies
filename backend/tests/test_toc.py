from app import toc

from .helpers import make_book


def upload_book(client, path):
    r = client.post("/documents", files={"file": (path.name, path.read_bytes(), "application/pdf")},
                    data={"doc_type": "book"})
    assert r.json()["status"] == "parsed", r.text
    return r.json()


def test_build_sections_end_pages():
    entries = [toc.Entry("Ch1", 1, pdf_page=4), toc.Entry("1.1", 2, pdf_page=4),
               toc.Entry("1.2", 2, pdf_page=6), toc.Entry("Ch2", 1, pdf_page=9)]
    s = toc.build_sections(entries, page_count=12)
    assert [(x.title, x.pdf_start, x.pdf_end) for x in s] == [
        ("Ch1", 4, 8), ("1.1", 4, 5), ("1.2", 6, 8), ("Ch2", 9, 12),
    ]


def test_toc_from_bookmarks(client, tmp_path):
    doc = upload_book(client, make_book(tmp_path / "bm.pdf", bookmarks=True))
    data = client.get(f"/documents/{doc['id']}/toc").json()
    assert data["source"] == "bookmarks"
    norm = next(e for e in data["entries"] if e["title"] == "2.2 Normalization")
    # front matter is 3 pages; Normalization starts on printed page 12 -> PDF page 15
    assert (norm["pdf_start"], norm["pdf_end"]) == (15, 17)
    assert norm["level"] == 2

    # second call is served from the database
    again = client.get(f"/documents/{doc['id']}/toc").json()
    assert [e["id"] for e in again["entries"]] == [e["id"] for e in data["entries"]]
