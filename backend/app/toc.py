"""Read a textbook's table of contents and work out the real PDF pages of each section."""
from dataclasses import dataclass
from pathlib import Path
from typing import Optional


@dataclass
class Entry:
    title: str
    level: int
    printed_page: Optional[int] = None  # number printed in the book's contents
    pdf_page: Optional[int] = None  # 1-based page in the PDF file


@dataclass
class Section:
    title: str
    level: int
    printed_page: Optional[int]
    pdf_start: int
    pdf_end: int


def from_bookmarks(path: Path) -> list[Entry]:
    """PDF bookmarks give exact PDF pages, when the file has them."""
    import pymupdf

    with pymupdf.open(str(path)) as doc:
        toc = doc.get_toc(simple=True)  # [[level, title, page], ...]
    entries = []
    for level, title, page in toc:
        title = " ".join(str(title).split())
        if title and page and page > 0:
            entries.append(Entry(title=title, level=int(level), pdf_page=int(page)))
    return entries


def build_sections(entries: list[Entry], page_count: int) -> list[Section]:
    """Give every entry an end page: one before the next entry at the same or a higher level."""
    usable = [e for e in entries if e.pdf_page and 1 <= e.pdf_page <= page_count]
    sections = []
    for i, e in enumerate(usable):
        end = page_count
        for nxt in usable[i + 1:]:
            if nxt.level <= e.level:
                end = max(e.pdf_page, nxt.pdf_page - 1)
                break
        sections.append(Section(e.title, e.level, e.printed_page, e.pdf_page, end))
    return sections
