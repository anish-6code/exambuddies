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


BOOK = [  # (level, title, number of body pages)
    (1, "1 Introduction to Databases", 3),
    (2, "1.1 Database System Architecture", 2),
    (2, "1.2 Data Models", 2),
    (1, "2 Relational Database Design", 2),
    (2, "2.1 Functional Dependencies", 2),
    (2, "2.2 Normalization", 3),
    (1, "3 Transactions", 4),
]


def make_book(path: Path, bookmarks: bool, front_pages: int = 3, contents: bool = True,
              page_numbers: bool = True) -> Path:
    """A small fake textbook.

    Front matter (title page, contents, preface) has no printed numbers; body pages are
    numbered from 1 in the footer, so pdf_page = printed_page + front_pages.
    """
    import pymupdf

    doc = pymupdf.open()
    # Work out printed start pages first, for the contents page
    starts, printed = [], 1
    for level, title, n in BOOK:
        starts.append(printed)
        printed += n
    total_body = printed - 1

    doc.new_page().insert_text((72, 100), "DATABASE SYSTEMS\nA Student Textbook", fontsize=18)
    if contents:
        page = doc.new_page()
        lines = ["Contents", ""] + [
            f"{'    ' * (level - 1)}{title} {'.' * 12} {start}"
            for (level, title, _), start in zip(BOOK, starts)
        ]
        page.insert_text((72, 72), "\n".join(lines), fontsize=10)
    while doc.page_count < front_pages:
        doc.new_page().insert_text((72, 72), "Preface\nThis book is for students.")

    body_start = doc.page_count + 1
    for (level, title, n), start in zip(BOOK, starts):
        topic = title.split(" ", 1)[1]
        for i in range(n):
            text = (f"{title}\n\n" if i == 0 else "") + (
                f"This page explains {topic.lower()} in detail. Key idea number {i + 1} of {topic.lower()}."
            )
            page = doc.new_page()
            page.insert_text((72, 72), text)
            if page_numbers:
                page.insert_text((290, 800), str(start + i))
    if bookmarks:
        doc.set_toc([[level, title, start + body_start - 1] for (level, title, _), start in zip(BOOK, starts)])
    assert doc.page_count == body_start - 1 + total_body
    doc.save(str(path))
    return path


def make_pdf(path: Path, pages: list[str]) -> Path:
    import pymupdf

    doc = pymupdf.open()
    for text in pages:
        page = doc.new_page()
        page.insert_text((72, 72), text)
    doc.save(str(path))
    return path
