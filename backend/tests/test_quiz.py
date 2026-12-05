import pytest

from app import ai

QUESTIONS = [
    {"kind": "concept", "question": "Why does normalization reduce update anomalies?", "options": [],
     "answer_index": -1, "model_answer": "Each fact is stored once, so an update changes one place.",
     "key_points": ["each fact stored once", "update in one place"], "page": 12},
    {"kind": "mcq", "question": "Which form removes partial dependencies?", "options": ["1NF", "2NF", "3NF", "BCNF"],
     "answer_index": 1, "model_answer": "2NF removes partial dependencies on a composite key.",
     "key_points": ["2NF"], "page": 13},
    {"kind": "mcq", "question": "Broken", "options": ["a"], "answer_index": 3,  # invalid -> dropped
     "model_answer": "x", "key_points": [], "page": 99},
]


@pytest.fixture
def fake_questions(monkeypatch):
    calls = []

    def make(topic, subject, pages, n_concept=3, n_mcq=2, avoid=None):
        calls.append({"topic": topic, "pages": pages, "avoid": avoid})
        return QUESTIONS

    monkeypatch.setattr(ai, "make_questions", make)
    return calls


def test_new_quiz_hides_answers(client, mapped_topic, fake_questions):
    r = client.post(f"/topics/{mapped_topic['topic_id']}/quiz")
    assert r.status_code == 200, r.text
    quiz = r.json()
    assert quiz["round"] == 1 and len(quiz["questions"]) == 2  # broken MCQ dropped
    concept, mcq = quiz["questions"]
    assert concept["options"] == [] and concept["page"] == 12
    assert mcq["options"] == ["1NF", "2NF", "3NF", "BCNF"]
    assert "answer_index" not in mcq and "model_answer" not in mcq
    assert [n for n, _ in fake_questions[0]["pages"]] == [12, 13, 14]

    second = client.post(f"/topics/{mapped_topic['topic_id']}/quiz").json()
    assert second["round"] == 2
    assert "Why does normalization reduce update anomalies?" in fake_questions[1]["avoid"]


def test_quiz_needs_pages(client):
    exam = client.post("/exams", json={"name": "X", "topics_text": "Sorting"}).json()
    tid = client.get(f"/exams/{exam['id']}").json()["topics"][0]["id"]
    assert client.post(f"/topics/{tid}/quiz").status_code == 409
