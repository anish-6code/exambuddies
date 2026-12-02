"""Build small sample files for tests."""
from pathlib import Path

from pptx import Presentation
from pptx.util import Inches


def make_pptx(path: Path) -> Path:
    prs = Presentation()
    s1 = prs.slides.add_slide(prs.slide_layouts[1])  # title + content
    s1.shapes.title.text = "Normalization"
    body = s1.placeholders[1].text_frame
    body.text = "Removes redundancy"
    p = body.add_paragraph()
    p.text = "1NF: atomic values"
    p.level = 1
    s1.notes_slide.notes_text_frame.text = "Mention update anomalies."

    s2 = prs.slides.add_slide(prs.slide_layouts[5])  # title only
    s2.shapes.title.text = "Normal forms"
    table = s2.shapes.add_table(2, 2, Inches(1), Inches(2), Inches(4), Inches(1)).table
    table.cell(0, 0).text, table.cell(0, 1).text = "Form", "Rule"
    table.cell(1, 0).text, table.cell(1, 1).text = "2NF", "No partial dependency"
    prs.save(str(path))
    return path


def make_pdf(path: Path, pages: list[str]) -> Path:
    import pymupdf

    doc = pymupdf.open()
    for text in pages:
        page = doc.new_page()
        page.insert_text((72, 72), text)
    doc.save(str(path))
    return path
