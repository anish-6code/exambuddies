from datetime import date, timedelta

from app.exams import parse_topics


def test_parse_topics():
    text = """
    Unit 1: Introduction
    1. Database system architecture
    - Data models; schemas
    Unit 2: ER model, relational model, keys
    • Functional dependencies
    """
    assert parse_topics(text) == [
        ("Unit 1: Introduction", "Database system architecture"),
        ("Unit 1: Introduction", "Data models"),
        ("Unit 1: Introduction", "schemas"),
        ("Unit 2", "ER model"),
        ("Unit 2", "relational model"),
        ("Unit 2", "keys"),
        ("Unit 2", "Functional dependencies"),
    ]


def test_parse_topics_plain_lines_and_duplicates():
    assert parse_topics("Normalization\nnormalization\nTransactions") == [
        ("", "Normalization"), ("", "Transactions"),
    ]


def test_exam_crud(client):
    r = client.post("/exams", json={"name": "DBMS End Sem", "subject": "DBMS",
                                     "exam_date": "2026-12-20", "topics_text": "Normalization\nIndexing"})
    assert r.status_code == 200, r.text
    exam = r.json()
    assert exam["exam_date"] == "2026-12-20"

    added = client.post(f"/exams/{exam['id']}/topics", json={"text": "Indexing\nTransactions"}).json()
    assert [t["title"] for t in added] == ["Transactions"]  # Indexing already there

    detail = client.get(f"/exams/{exam['id']}").json()
    assert [t["title"] for t in detail["topics"]] == ["Normalization", "Indexing", "Transactions"]

    tid = detail["topics"][0]["id"]
    assert client.delete(f"/topics/{tid}").status_code == 200
    assert len(client.get(f"/exams/{exam['id']}").json()["topics"]) == 2

    assert client.delete(f"/exams/{exam['id']}").status_code == 200
    assert client.get(f"/exams/{exam['id']}").status_code == 404


def test_upload_to_missing_exam(client):
    r = client.post("/documents", files={"file": ("a.pdf", b"%PDF x", "application/pdf")}, data={"exam_id": "9999"})
    assert r.status_code == 404


def test_exam_date_must_be_within_two_years(client):
    today = date.today()
    for bad in (today - timedelta(days=1), today + timedelta(days=2 * 366 + 1)):
        r = client.post("/exams", json={"name": f"Bad {bad}", "exam_date": bad.isoformat()})
        assert r.status_code == 422, bad
    for ok in (today, today + timedelta(days=365), today + timedelta(days=700)):
        assert client.post("/exams", json={"name": f"Ok {ok}", "exam_date": ok.isoformat()}).status_code == 200, ok


def test_exam_name_cannot_be_blank(client):
    assert client.post("/exams", json={"name": "   "}).status_code == 422
