"""Continuing a topic where you left off, starting new ones, and the overview."""
from app import ai


def _exam(client, name="DBMS", topics="Normalization\nIndexing"):
    return client.post("/exams", json={"name": name, "topics_text": topics}).json()


def test_new_topic_starts_at_first_step(client):
    exam = _exam(client)
    r = client.post("/topics/open", json={"exam_id": exam["id"], "title": "  Query   optimisation "})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["created"] is True
    assert body["topic"]["title"] == "Query optimisation"
    assert body["topic"]["stage"] == "pages"  # nothing done yet: first step


def test_existing_topic_is_continued_not_duplicated(client):
    exam = _exam(client)
    first = client.post("/topics/open", json={"exam_id": exam["id"], "title": "normalization"}).json()
    assert first["created"] is False and first["topic"]["title"] == "Normalization"
    assert len(client.get(f"/exams/{exam['id']}").json()["topics"]) == 2


def test_stage_moves_on_as_you_study(client, mapped_topic, monkeypatch):
    tid = mapped_topic["topic_id"]
    assert client.get(f"/topics/{tid}/progress").json()["stage"] == "read"

    monkeypatch.setattr(ai, "ensure_ready", lambda: None)
    monkeypatch.setattr(ai, "explain_stream", lambda *a, **k: iter(["## In one line\nNormal forms."]))
    client.get(f"/topics/{tid}/explanation")
    assert client.get(f"/topics/{tid}/progress").json()["stage"] == "focus"

    s = client.post(f"/topics/{tid}/sessions", json={"planned_minutes": 25}).json()
    client.post(f"/sessions/{s['id']}/end", json={"focused_minutes": 0})
    p = client.get(f"/topics/{tid}/progress").json()
    assert p["last_activity"] is not None


def test_open_topic_validation(client):
    exam = _exam(client)
    for bad in ("", " ", "a", "!!!"):
        assert client.post("/topics/open", json={"exam_id": exam["id"], "title": bad}).status_code == 422, bad
    assert client.post("/topics/open", json={"exam_id": 9999, "title": "Joins"}).status_code == 404


def test_search_topics(client):
    exam = _exam(client, topics="Normalization\nIndexing\nB-tree indexing")
    hits = client.get("/topics/search", params={"q": "index"}).json()
    assert [h["title"] for h in hits] == ["Indexing", "B-tree indexing"]
    assert hits[0]["exam_name"] == "DBMS" and hits[0]["exam_id"] == exam["id"]
    assert client.get("/topics/search", params={"q": ""}).status_code == 422


def test_exam_validation(client):
    assert client.post("/exams", json={"name": "OS"}).status_code == 200
    assert client.post("/exams", json={"name": " os "}).status_code == 409  # same name
    assert client.post("/exams", json={"name": "A"}).status_code == 422
    assert client.post("/exams", json={"name": "Maths", "subject": "x" * 81}).status_code == 422
    assert client.post("/exams", json={"name": "Physics", "topics_text": ". , ;"}).status_code == 400
    e = _exam(client, name="Chemistry")
    assert client.post(f"/exams/{e['id']}/topics", json={"text": "-"}).status_code == 400


def test_overview(client):
    exam = _exam(client)
    o = client.get("/overview").json()
    assert o["exams"] == 1 and o["topics"] == 2 and o["not_started"] == 2
    assert len(o["week"]) == 7 and o["recall"] is None and o["continue_topic"] is None
    client.post("/topics/open", json={"exam_id": exam["id"], "title": "Joins"})
    assert client.get("/overview").json()["topics"] == 3


def test_overview_time_zone(client):
    assert client.get("/overview", params={"tz": 330}).status_code == 200
    assert client.get("/overview", params={"tz": 2000}).status_code == 422
