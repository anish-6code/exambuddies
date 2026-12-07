from datetime import date, timedelta

from app import ai

from .test_quiz import fake_questions  # noqa: F401  (fixture)


def test_new_exam_has_zero_readiness(client):
    soon = (date.today() + timedelta(days=9)).isoformat()
    exam = client.post("/exams", json={"name": "OS", "exam_date": soon,
                                       "topics_text": "Unit 1: Processes, Threads\nUnit 2: Memory\nPaging"}).json()
    p = client.get(f"/exams/{exam['id']}/progress").json()
    assert p["days_left"] == 9 and p["readiness"] == 0 and p["topics"] == 3 and p["done"] == 0
    assert [u["unit"] for u in p["units"]] == ["Unit 1", "Unit 2: Memory"]
    assert all(t["status"] == "not_started" and t["recall"] is None for t in p["topic_progress"])
    assert p["next_topic"] is None  # nothing has pages yet
    assert client.get("/exams/9999/progress").status_code == 404


def test_readiness_grows_with_study_and_recall(client, mapped_topic, fake_questions, monkeypatch):  # noqa: F811
    tid = mapped_topic["topic_id"]
    exam_id = client.get(f"/topics/{tid}/study").json()["exam"]["id"]
    progress = lambda: client.get(f"/exams/{exam_id}/progress").json()  # noqa: E731

    first = progress()["topic_progress"][0]
    assert first["readiness"] == 0 and first["has_pages"] and progress()["next_topic"] == tid

    # 25 focused minutes = the full time share
    s = client.post(f"/topics/{tid}/sessions", json={"planned_minutes": 25}).json()
    client.post(f"/sessions/{s['id']}/end", json={"focused_minutes": 0})
    from app.db import StudySession, engine
    from sqlmodel import Session
    with Session(engine) as db:
        row = db.get(StudySession, s["id"])
        row.minutes = 25
        db.add(row)
        db.commit()
    t = progress()["topic_progress"][0]
    assert t["minutes"] == 25 and t["readiness"] == 0.2 and t["status"] == "studying"

    # One wrong MCQ -> weak topic
    concept, mcq = client.post(f"/topics/{tid}/quiz").json()["questions"]
    client.post(f"/questions/{mcq['id']}/answer", json={"answer": "0"})
    p = progress()
    t = p["topic_progress"][0]
    assert t["recall"] == 0 and t["weak"] and p["weak"] == [tid] and p["next_topic"] == tid

    # Re-answering replaces the old score; a strong written answer makes it done
    client.post(f"/questions/{mcq['id']}/answer", json={"answer": "1"})
    monkeypatch.setattr(ai, "grade_answer", lambda *a: {"score": 8, "correct_points": [], "missing_points": [],
                                                         "feedback": "ok"})
    client.post(f"/questions/{concept['id']}/answer", json={"answer": "stored once"})
    p = progress()
    t = p["topic_progress"][0]
    assert t["recall"] == 0.9 and t["questions_answered"] == 2 and not t["weak"]
    assert t["status"] == "done" and p["done"] == 1
    assert t["readiness"] == round(0.6 * 0.9 + 0.2, 3)
    assert client.get(f"/exams/{exam_id}").json()["topics"][0]["status"] == "done"  # stored too


def test_dashboard_orders_by_exam_date(client):
    today = date.today()
    later = client.post("/exams", json={"name": "Later", "exam_date": (today + timedelta(days=30)).isoformat()}).json()
    soon = client.post("/exams", json={"name": "Soon", "exam_date": (today + timedelta(days=2)).isoformat()}).json()
    undated = client.post("/exams", json={"name": "Undated"}).json()
    past = client.post("/exams", json={"name": "Past"}).json()
    # The API refuses past dates, so set one directly, as for an exam that has since happened
    from sqlmodel import Session

    from app.db import Exam, engine
    with Session(engine) as s:
        row = s.get(Exam, past["id"])
        row.exam_date = (today - timedelta(days=3)).isoformat()
        s.add(row)
        s.commit()
    order = [e["exam"]["id"] for e in client.get("/dashboard").json()]
    mine = [i for i in order if i in {later["id"], soon["id"], undated["id"], past["id"]}]
    assert mine == [soon["id"], later["id"], undated["id"], past["id"]]
