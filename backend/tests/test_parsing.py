from app.parsing import extract_pptx

from .helpers import make_pptx


def test_extract_pptx(tmp_path):
    units = extract_pptx(make_pptx(tmp_path / "deck.pptx"))
    assert [u["number"] for u in units] == [1, 2]

    first = units[0]
    assert first["title"] == "Normalization"
    assert "- Removes redundancy" in first["text"]
    assert "  - 1NF: atomic values" in first["text"]  # indented sub-point
    assert "Speaker notes: Mention update anomalies." in first["text"]
    assert "Normalization" not in first["text"]  # title not repeated in body

    assert "2NF | No partial dependency" in units[1]["text"]
