import pytest

from app import ai

from .helpers import make_book


@pytest.fixture
def mapped_topic(client, tmp_path, monkeypatch):
    """An exam with a book and 'Normalization' mapped to printed pages 12-14."""
    monkeypatch.setattr(ai, "ask_json", lambda *a, **k: {"matches": []})
    exam = client.post("/exams", json={"name": "DBMS", "subject": "Databases", "topics_text": "Normalization"}).json()
    book = make_book(tmp_path / "book.pdf", bookmarks=True, front_pages=3)
    client.post("/documents", files={"file": ("book.pdf", book.read_bytes(), "application/pdf")},
                data={"doc_type": "book", "exam_id": str(exam["id"])})
    rows = client.post(f"/exams/{exam['id']}/map-topics").json()["rows"]
    return rows[0]


@pytest.fixture
def fake_stream(monkeypatch):
    calls = []

    def stream(topic, subject, pages, depth):
        calls.append({"topic": topic, "pages": pages, "depth": depth})
        yield "## In one line\nNormalization removes redundancy (p. 12)."
        yield " More text."

    monkeypatch.setattr(ai, "ensure_ready", lambda: None)
    monkeypatch.setattr(ai, "explain_stream", stream)
    return calls


def test_study_info_and_page(client, mapped_topic):
    info = client.get(f"/topics/{mapped_topic['topic_id']}/study").json()
    assert info["topic"]["title"] == "Normalization"
    assert (info["printed_start"], info["printed_end"]) == (12, 14)

    doc_id = info["document"]["id"]
    page = client.get(f"/documents/{doc_id}/page", params={"printed": 12}).json()
    assert page["pdf_page"] == 15 and "Normalization" in page["text"]
    assert client.get(f"/documents/{doc_id}/page", params={"printed": 999}).status_code == 404


def test_explanation_streams_with_printed_page_markers(client, mapped_topic, fake_stream):
    r = client.get(f"/topics/{mapped_topic['topic_id']}/explanation", params={"depth": "quick"})
    assert r.status_code == 200
    assert r.text == "## In one line\nNormalization removes redundancy (p. 12). More text."
    sent = fake_stream[0]
    assert sent["depth"] == "quick" and [n for n, _ in sent["pages"]] == [12, 13, 14]


def test_explanation_needs_pages(client):
    exam = client.post("/exams", json={"name": "X", "topics_text": "Sorting"}).json()
    tid = client.get(f"/exams/{exam['id']}").json()["topics"][0]["id"]
    assert client.get(f"/topics/{tid}/explanation").status_code == 409


def test_explanation_without_key(client, mapped_topic, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_AUTH_TOKEN", raising=False)
    monkeypatch.setattr(ai, "_client", None)
    r = client.get(f"/topics/{mapped_topic['topic_id']}/explanation")
    assert r.status_code == 502 and "ANTHROPIC_API_KEY" in r.json()["detail"]


def test_error_mid_stream_is_shown(client, mapped_topic, monkeypatch):
    def broken(*a, **k):
        yield "Partial "
        raise ai.AIError("The AI stopped while writing the explanation. Try again.")

    monkeypatch.setattr(ai, "ensure_ready", lambda: None)
    monkeypatch.setattr(ai, "explain_stream", broken)
    r = client.get(f"/topics/{mapped_topic['topic_id']}/explanation")
    assert r.text.startswith("Partial ") and "stopped while writing" in r.text


def test_explanation_cache(client, mapped_topic, fake_stream):
    tid = mapped_topic["topic_id"]
    first = client.get(f"/topics/{tid}/explanation", params={"depth": "standard"})
    assert "X-ExamBuddies-Cache" not in first.headers

    second = client.get(f"/topics/{tid}/explanation", params={"depth": "standard"})
    assert second.headers["X-ExamBuddies-Cache"] == "hit" and second.text == first.text
    assert len(fake_stream) == 1  # no second AI call

    saved = client.get(f"/topics/{tid}/study").json()["saved_explanation"]
    assert saved["depth"] == "standard" and saved["content"] == first.text

    client.get(f"/topics/{tid}/explanation", params={"depth": "standard", "fresh": "true"})
    assert len(fake_stream) == 2

    # changing the pages means the old explanation no longer applies
    client.put(f"/topics/{tid}/mapping", json={"printed_start": 12, "printed_end": 12})
    assert client.get(f"/topics/{tid}/study").json()["saved_explanation"] is None
