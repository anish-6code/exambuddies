from app import ai


def test_length_retry(monkeypatch):
    answers = [" ".join(["w"] * 900), " ".join(["w"] * 310)]
    calls = []
    monkeypatch.setattr(ai, "_ask", lambda *a, **k: calls.append(a) or answers[len(calls) - 1])
    units = [{"number": 1, "title": "T", "text": "some text"}]
    out = ai.summarize(units, "Slide", 300, "simple", None)
    assert ai.word_count(out) == 310 and len(calls) == 2


def test_large_deck_is_condensed_first(monkeypatch):
    calls = []
    monkeypatch.setattr(ai, "_ask", lambda m, s, p, effort: calls.append(effort) or " ".join(["w"] * 100))
    units = [{"number": i, "title": f"S{i}", "text": "x" * 2000} for i in range(1, 41)]  # ~80k chars
    ai.summarize(units, "Slide", 100, "bullets", None)
    assert calls.count("low") >= 4 and calls[-1] == "medium"
