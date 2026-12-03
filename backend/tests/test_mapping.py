import pytest

from app import ai

from .helpers import make_book


@pytest.fixture
def exam_with_book(client, tmp_path):
    exam = client.post("/exams", json={
        "name": "DBMS", "subject": "Databases",
        "topics_text": "Normalization\nData models\nACID properties of transactions\nQuantum computing",
    }).json()
    book = make_book(tmp_path / "book.pdf", bookmarks=False, front_pages=3)
    r = client.post("/documents", files={"file": ("book.pdf", book.read_bytes(), "application/pdf")},
                    data={"doc_type": "book", "exam_id": str(exam["id"])})
    assert r.json()["status"] == "parsed"
    return exam


def by_title(rows):
    return {r["topic_title"]: r for r in rows}


def test_map_topics_title_ai_and_search(client, exam_with_book, monkeypatch):
    def fake_ask_json(system, prompt, schema, effort="low"):
        # topics left after title matching: [0] ACID..., [1] Quantum computing; entry 6 = "3 Transactions"
        assert "[0] ACID properties of transactions" in prompt
        return {"matches": [{"topic": 0, "entry": 6, "confidence": 0.8},
                            {"topic": 1, "entry": -1, "confidence": 0.1}]}

    monkeypatch.setattr(ai, "ask_json", fake_ask_json)
    data = client.post(f"/exams/{exam_with_book['id']}/map-topics").json()
    rows = by_title(data["rows"])

    norm = rows["Normalization"]
    assert norm["mapping"]["method"] == "title"
    assert (norm["mapping"]["pdf_start"], norm["mapping"]["pdf_end"]) == (15, 17)
    assert (norm["printed_start"], norm["printed_end"]) == (12, 14)
    assert norm["section_title"] == "2.2 Normalization"

    assert rows["Data models"]["mapping"]["method"] == "title"
    acid = rows["ACID properties of transactions"]["mapping"]
    assert acid["method"] == "ai" and acid["confidence"] == 0.8 and acid["pdf_start"] == 18

    assert rows["Quantum computing"]["mapping"] is None
    assert any("Quantum computing" in w for w in data["warnings"])


def test_without_ai_falls_back_to_search(client, exam_with_book, monkeypatch):
    def broken(*a, **k):
        raise ai.AIError("ANTHROPIC_API_KEY is not set.")

    monkeypatch.setattr(ai, "ask_json", broken)
    data = client.post(f"/exams/{exam_with_book['id']}/map-topics").json()
    acid = by_title(data["rows"])["ACID properties of transactions"]["mapping"]
    assert acid["method"] == "search" and acid["pdf_start"] >= 18
    assert any("AI matching unavailable" in w for w in data["warnings"])


def test_map_requires_a_book(client):
    exam = client.post("/exams", json={"name": "Empty", "topics_text": "Sorting"}).json()
    assert client.post(f"/exams/{exam['id']}/map-topics").status_code == 409


def test_deleting_topic_removes_mapping(client, exam_with_book, monkeypatch):
    monkeypatch.setattr(ai, "ask_json", lambda *a, **k: {"matches": []})
    rows = client.post(f"/exams/{exam_with_book['id']}/map-topics").json()["rows"]
    norm = by_title(rows)["Normalization"]
    assert client.delete(f"/topics/{norm['topic_id']}").status_code == 200
    assert client.delete(f"/exams/{exam_with_book['id']}").status_code == 200


def test_edit_and_confirm_mapping(client, exam_with_book, monkeypatch):
    monkeypatch.setattr(ai, "ask_json", lambda *a, **k: {"matches": []})
    data = client.post(f"/exams/{exam_with_book['id']}/map-topics").json()
    rows = by_title(data["rows"])
    norm = rows["Normalization"]

    # confirm only
    r = client.put(f"/topics/{norm['topic_id']}/mapping", json={"confirmed": True}).json()
    assert r["mapping"]["confirmed"] and r["mapping"]["method"] == "title"

    # change pages (printed numbers): 12-13 -> PDF 15-16
    r = client.put(f"/topics/{norm['topic_id']}/mapping", json={"printed_start": 12, "printed_end": 13}).json()
    assert (r["mapping"]["pdf_start"], r["mapping"]["pdf_end"]) == (15, 16) and r["mapping"]["method"] == "manual"

    # bad ranges
    assert client.put(f"/topics/{norm['topic_id']}/mapping", json={"printed_start": 14, "printed_end": 2}).status_code == 422
    assert client.put(f"/topics/{norm['topic_id']}/mapping", json={"printed_end": 500}).status_code == 422

    # set pages for a topic that wasn't found
    q = rows["Quantum computing"]
    doc_id = client.get(f"/exams/{exam_with_book['id']}").json()["documents"][0]["id"]
    assert client.put(f"/topics/{q['topic_id']}/mapping", json={"printed_start": 1}).status_code == 422
    r = client.put(f"/topics/{q['topic_id']}/mapping",
                   json={"document_id": doc_id, "printed_start": 1, "printed_end": 2}).json()
    assert r["mapping"]["pdf_start"] == 4

    # re-running the mapping keeps what the student confirmed
    again = by_title(client.post(f"/exams/{exam_with_book['id']}/map-topics?rebuild=true").json()["rows"])
    assert again["Normalization"]["mapping"]["pdf_end"] == 16
