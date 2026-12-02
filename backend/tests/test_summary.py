import pytest

from app import ai

from .helpers import make_pptx


@pytest.fixture
def fake_ai(monkeypatch):
    """Replace the real Claude call; record prompts and return canned answers."""
    calls = []

    def fake_ask(model, system, prompt, effort):
        calls.append({"model": model, "prompt": prompt, "effort": effort})
        return " ".join(["word"] * 300)

    monkeypatch.setattr(ai, "_ask", fake_ask)
    return calls


def upload_deck(client, tmp_path):
    deck = make_pptx(tmp_path / "deck.pptx")
    return client.post("/documents", files={"file": ("deck.pptx", deck.read_bytes(), "application/octet-stream")}).json()


def test_summary_and_cache(client, tmp_path, fake_ai):
    doc = upload_deck(client, tmp_path)
    r = client.post(f"/documents/{doc['id']}/summary", json={"words": 300, "style": "bullets"})
    assert r.status_code == 200, r.text
    assert r.json()["word_count"] == 300
    assert len(fake_ai) == 1  # small deck: one direct call, no condensing
    assert "[Slide 1] Normalization" in fake_ai[0]["prompt"]
    assert "about 300 words" in fake_ai[0]["prompt"]

    again = client.post(f"/documents/{doc['id']}/summary", json={"words": 300, "style": "bullets"})
    assert again.json()["id"] == r.json()["id"]
    assert len(fake_ai) == 1  # served from cache


def test_exam_style_needs_marks(client, tmp_path, fake_ai):
    doc = upload_deck(client, tmp_path)
    r = client.post(f"/documents/{doc['id']}/summary", json={"words": 300, "style": "exam"})
    assert r.status_code == 422

    r = client.post(f"/documents/{doc['id']}/summary", json={"words": 300, "style": "exam", "marks": 10})
    assert r.status_code == 200
    assert "10-mark answer" in fake_ai[-1]["prompt"]


def test_missing_key_gives_clear_error(client, tmp_path, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_AUTH_TOKEN", raising=False)
    monkeypatch.setattr(ai, "_client", None)
    doc = upload_deck(client, tmp_path)
    r = client.post(f"/documents/{doc['id']}/summary", json={"words": 120, "style": "simple"})
    assert r.status_code == 502 and "ANTHROPIC_API_KEY" in r.json()["detail"]
