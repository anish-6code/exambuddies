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

    assert data["page_offset"] == 3 and norm["printed_page"] == 12  # from footer numbers

    # second call is served from the database
    again = client.get(f"/documents/{doc['id']}/toc").json()
    assert [e["id"] for e in again["entries"]] == [e["id"] for e in data["entries"]]


def test_toc_from_contents_page_with_offset(client, tmp_path):
    """No bookmarks: read the printed contents page and shift by the front matter."""
    doc = upload_book(client, make_book(tmp_path / "nobm.pdf", bookmarks=False, front_pages=5))
    data = client.get(f"/documents/{doc['id']}/toc").json()
    assert data["source"] == "contents" and data["page_offset"] == 5
    norm = next(e for e in data["entries"] if e["title"] == "2.2 Normalization")
    assert (norm["printed_page"], norm["pdf_start"], norm["pdf_end"]) == (12, 17, 19)


def test_offset_from_headings_when_no_page_numbers(tmp_path):
    from app.parsing import extract_pdf

    units = extract_pdf(make_book(tmp_path / "nonum.pdf", bookmarks=False, front_pages=4, page_numbers=False))
    entries = toc.read_contents(units, use_ai=False)
    assert toc.detect_offset(units, entries, skip=2) == 4


def test_no_index_at_all(client, tmp_path):
    doc = upload_book(client, make_book(tmp_path / "plain.pdf", bookmarks=False, contents=False))
    data = client.get(f"/documents/{doc['id']}/toc").json()
    assert data["source"] == "none" and data["entries"] == []


def test_rebuilding_the_index_keeps_topic_pages(client, mapped_topic):
    """Topics point at the old sections; a rebuild must not break them (Postgres enforces this)."""
    tid = mapped_topic["topic_id"]
    doc_id = client.get(f"/topics/{tid}/study").json()["document"]["id"]
    r = client.get(f"/documents/{doc_id}/toc", params={"rebuild": True})
    assert r.status_code == 200, r.text
    info = client.get(f"/topics/{tid}/study").json()
    assert (info["printed_start"], info["printed_end"]) == (12, 14)
    rows = client.get(f"/exams/{info['exam']['id']}/mappings").json()["rows"]
    assert rows[0]["section_title"] == "2.2 Normalization"  # linked to the rebuilt section
