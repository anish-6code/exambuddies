"""Turn uploaded files into plain text, one unit per slide (PPTX) or page (PDF)."""
import tempfile
from dataclasses import dataclass, field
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
        units = extract_pptx(path)
    elif kind == "pdf":
        units = extract_pdf(path)
    else:
        raise ValueError(f"Unsupported kind: {kind}")
    for u in units:  # Postgres text can't hold NUL characters, which some PDFs contain
        u["title"] = u["title"].replace("\x00", "")
        u["text"] = u["text"].replace("\x00", "")
    return units


def read_pdf_index(path: Path) -> tuple[list[list], list[str]]:
    """The PDF's bookmarks ([[level, title, page], ...]) and page labels ('iii', '1', ...)."""
    import pymupdf

    with pymupdf.open(str(path)) as doc:
        bookmarks = [[int(lvl), str(title).replace("\x00", ""), int(page)] for lvl, title, page in doc.get_toc(simple=True)]
        labels = [page.get_label() or "" for page in doc]
    return bookmarks, labels


@dataclass
class Content:
    """Everything ExamBuddies needs from a file, so the file itself never has to be kept."""
    units: list[Unit]
    bookmarks: list[list] = field(default_factory=list)
    labels: list[str] = field(default_factory=list)


def read_file(path: Path, kind: str) -> Content:
    units = extract(path, kind)
    if kind == "pdf":
        bookmarks, labels = read_pdf_index(path)
        return Content(units, bookmarks, labels)
    return Content(units)


def read_bytes(data: bytes, kind: str) -> Content:
    """Parse an upload held in memory (via a temporary file that is deleted straight after)."""
    with tempfile.TemporaryDirectory(prefix="exambuddies-") as tmp:
        path = Path(tmp) / f"upload.{kind}"
        path.write_bytes(data)
        return read_file(path, kind)


def total_chars(units: list[Unit]) -> int:
    return sum(len(u["title"]) + len(u["text"]) for u in units)
