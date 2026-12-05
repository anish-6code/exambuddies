from datetime import timedelta

from sqlmodel import Session

from app.db import StudySession, engine


def make_topic(client):
    exam = client.post("/exams", json={"name": "DBMS", "topics_text": "Normalization"}).json()
    return client.get(f"/exams/{exam['id']}").json()["topics"][0]


def test_session_start_and_end(client):
    topic = make_topic(client)
    s = client.post(f"/topics/{topic['id']}/sessions", json={"planned_minutes": 25}).json()
    assert s["planned_minutes"] == 25 and s["ended_at"] is None

    # pretend 30 minutes passed
    with Session(engine) as db:
        row = db.get(StudySession, s["id"])
        row.started_at = row.started_at - timedelta(minutes=30)
        db.add(row)
        db.commit()

    ended = client.post(f"/sessions/{s['id']}/end", json={"focused_minutes": 24}).json()
    assert ended["minutes"] == 24 and ended["ended_at"]
    # ending twice changes nothing
    assert client.post(f"/sessions/{s['id']}/end", json={"focused_minutes": 99}).json()["minutes"] == 24

    assert client.get(f"/exams/{topic['exam_id']}").json()["topics"][0]["status"] == "studying"


def test_cannot_claim_more_than_elapsed(client):
    topic = make_topic(client)
    s = client.post(f"/topics/{topic['id']}/sessions", json={"planned_minutes": 50}).json()
    ended = client.post(f"/sessions/{s['id']}/end", json={"focused_minutes": 50}).json()
    assert ended["minutes"] <= 1


def test_bad_inputs(client):
    topic = make_topic(client)
    assert client.post(f"/topics/{topic['id']}/sessions", json={"planned_minutes": 0}).status_code == 422
    assert client.post("/topics/9999/sessions", json={}).status_code == 404
    assert client.post("/sessions/9999/end", json={}).status_code == 404
