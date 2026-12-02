"""Turn uploaded files into plain text, one unit per slide (PPTX) or page (PDF)."""
import json
from pathlib import Path
from typing import TypedDict

from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE


class Unit(TypedDict):
    number: int  # 1-based slide or page number
    title: str
    text: str


def _shape_lines(shape) -> list[str]:
    """Text from one shape, including grouped shapes and tables."""
    lines: list[str] = []
    if shape.shape_type == MSO_SHAPE_TYPE.GROUP:
        for inner in shape.shapes:
            lines.extend(_shape_lines(inner))
    elif getattr(shape, "has_table", False) and shape.has_table:
        for row in shape.table.rows:
            cells = [c.text.strip() for c in row.cells]
            if any(cells):
                lines.append(" | ".join(cells))
    elif getattr(shape, "has_text_frame", False) and shape.has_text_frame:
        for para in shape.text_frame.paragraphs:
            text = "".join(run.text for run in para.runs).strip()
            if text:
                lines.append(("  " * para.level) + "- " + text)
    return lines


def extract_pptx(path: Path) -> list[Unit]:
    prs = Presentation(str(path))
    units: list[Unit] = []
    for i, slide in enumerate(prs.slides, start=1):
        title_shape = slide.shapes.title
        title = title_shape.text.strip() if title_shape is not None and title_shape.has_text_frame else ""
        lines: list[str] = []
        for shape in slide.shapes:
            if title_shape is not None and shape.shape_id == title_shape.shape_id:
                continue
            lines.extend(_shape_lines(shape))
        if slide.has_notes_slide:
            notes = slide.notes_slide.notes_text_frame.text.strip()
            if notes:
                lines.append("Speaker notes: " + notes)
        units.append({"number": i, "title": title, "text": "\n".join(lines)})
    return units


def extract_pdf(path: Path) -> list[Unit]:
    import pymupdf

    units: list[Unit] = []
    with pymupdf.open(str(path)) as doc:
        for i, page in enumerate(doc, start=1):
            text = page.get_text("text").strip()
            first_line = next((ln.strip() for ln in text.splitlines() if ln.strip()), "")
            units.append({"number": i, "title": first_line[:120], "text": text})
    return units


def extract(path: Path, kind: str) -> list[Unit]:
    if kind == "pptx":
        return extract_pptx(path)
    if kind == "pdf":
        return extract_pdf(path)
    raise ValueError(f"Unsupported kind: {kind}")


def text_cache_path(stored_path: str) -> Path:
    return Path(stored_path).with_suffix(".units.json")


def parse_and_cache(stored_path: str, kind: str) -> list[Unit]:
    """Extract once and keep the result next to the upload."""
    cache = text_cache_path(stored_path)
    if cache.exists():
        return json.loads(cache.read_text(encoding="utf-8"))
    units = extract(Path(stored_path), kind)
    cache.write_text(json.dumps(units, ensure_ascii=False), encoding="utf-8")
    return units


def load_units(stored_path: str) -> list[Unit]:
    return json.loads(text_cache_path(stored_path).read_text(encoding="utf-8"))


def total_chars(units: list[Unit]) -> int:
    return sum(len(u["title"]) + len(u["text"]) for u in units)
