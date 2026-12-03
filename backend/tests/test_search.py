from app.parsing import extract_pdf
from app.search import PageIndex, tokenize

from .helpers import make_book


def test_tokenize():
    assert tokenize("The Functional Dependencies of keys") == ["functional", "dependencie", "key"]


def test_best_window_finds_topic_pages(tmp_path):
    units = extract_pdf(make_book(tmp_path / "b.pdf", bookmarks=False, front_pages=3))
    index = PageIndex([u["text"] for u in units])
    hit = index.best_window("normalization", skip=3)
    assert hit is not None
    # Normalization is on PDF pages 15-17 in the test book
    assert 15 <= hit.start <= hit.end <= 17
    assert index.best_window("quantum chromodynamics") is None
