def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_tables_created(client):
    from sqlmodel import inspect

    from app.db import engine

    tables = set(inspect(engine).get_table_names())
    assert {"exam", "topic", "document", "summary"} <= tables
