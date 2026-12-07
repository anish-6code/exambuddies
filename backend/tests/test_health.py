def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok" and isinstance(r.json()["ai"], bool)


def test_tables_created(client):
    from sqlmodel import inspect

    from app.db import engine

    tables = set(inspect(engine).get_table_names())
    assert {"exam", "topic", "document", "summary"} <= tables


def test_cors_allows_the_frontend(client):
    r = client.options("/health", headers={"Origin": "http://localhost:3000", "Access-Control-Request-Method": "GET"})
    assert r.headers["access-control-allow-origin"] == "http://localhost:3000"
    r = client.options("/health", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "GET"})
    assert "access-control-allow-origin" not in r.headers


def test_origins_are_comma_separated(monkeypatch):
    import importlib

    from app import config

    monkeypatch.setenv("FRONTEND_ORIGIN", "https://exambuddies.vercel.app/, http://localhost:3000")
    try:
        assert importlib.reload(config).FRONTEND_ORIGINS == ["https://exambuddies.vercel.app", "http://localhost:3000"]
    finally:
        monkeypatch.undo()
        importlib.reload(config)
