from app import toc
from app.parsing import extract_pdf

from .helpers import make_book


def test_parse_contents_text():
    text = """Contents
    Preface ..................... ix
    1 Introduction to Databases ........ 1
    1.1 Database System Architecture .... 4
    Chapter 2 Relational Design 23
    2.1.3 Third Normal Form
    41
    Index ........ 301"""
    entries = toc.parse_contents_text(text)
    assert [(e.title, e.level, e.printed_page) for e in entries] == [
        ("1 Introduction to Databases", 1, 1),
        ("1.1 Database System Architecture", 2, 4),
        ("Chapter 2 Relational Design", 1, 23),
        ("2.1.3 Third Normal Form", 3, 41),
        ("Index", 1, 301),
    ]


def test_ai_fallback_when_text_parser_fails(monkeypatch):
    from app import ai

    seen = {}

    def fake_ask_json(system, prompt, schema, effort="low"):
        seen["prompt"] = prompt
        return {"entries": [{"title": "Sorting", "level": 1, "page": 5},
                            {"title": "Merge sort", "level": 2, "page": 9},
                            {"title": "", "level": 1, "page": 3}]}

    monkeypatch.setattr(ai, "ask_json", fake_ask_json)
    units = [{"number": 1, "title": "", "text": "CONTENTS\nSorting\nMerge sort\nfive nine"}]
    entries = toc.read_contents(units)
    assert [(e.title, e.level, e.printed_page) for e in entries] == [("Sorting", 1, 5), ("Merge sort", 2, 9)]
    assert "Merge sort" in seen["prompt"]


def test_find_contents_page_in_book(tmp_path):
    units = extract_pdf(make_book(tmp_path / "b.pdf", bookmarks=False))
    pages = toc.find_contents_pages(units)
    assert pages == [2]
    entries = toc.parse_contents_text(units[1]["text"])
    assert [e.printed_page for e in entries] == [1, 4, 6, 8, 10, 12, 15]
    assert entries[5].title == "2.2 Normalization" and entries[5].level == 2
