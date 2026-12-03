"""Read a textbook's table of contents and work out the real PDF pages of each section."""
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

CONTENTS_HEADING = re.compile(r"^\s*(table\s+of\s+)?contents\s*$", re.IGNORECASE)
# "4.2 Normalization ........ 112"  or  "Chapter 3  Transactions   87"
ENTRY_LINE = re.compile(r"^(?P<title>.*?[A-Za-z].*?)\s*(?:[.·…_\-\s]{2,}|\s)(?P<page>\d{1,4})$")
NUMBERING = re.compile(r"^(?P<num>\d+(?:\.\d+){0,4})\.?\s+\S")
CHAPTER_WORD = re.compile(r"^(chapter|unit|part|module)\b", re.IGNORECASE)
LONE_NUMBER = re.compile(r"^\d{1,4}$")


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


def page_labels(path: Path) -> list[str]:
    """Page labels stored in the PDF (e.g. 'iii', '1', '2'); empty strings if none."""
    import pymupdf

    with pymupdf.open(str(path)) as doc:
        return [page.get_label() or "" for page in doc]


def _lines(text: str) -> list[str]:
    return [" ".join(ln.split()) for ln in text.splitlines() if ln.strip()]


def _looks_like_contents(text: str) -> bool:
    lines = _lines(text)
    return len(lines) >= 3 and sum(bool(ENTRY_LINE.match(ln)) for ln in lines) / len(lines) >= 0.4


def find_contents_pages(units: list[dict], scan: int = 30) -> list[int]:
    """The 'Contents' page near the start, plus the pages that continue it."""
    pages: list[int] = []
    for u in units[:scan]:
        lines = _lines(u["text"])
        if not pages:
            if any(CONTENTS_HEADING.match(ln) for ln in lines[:5]):
                pages.append(u["number"])
        elif _looks_like_contents(u["text"]):
            pages.append(u["number"])
        else:
            break
    return pages


def _level(title: str) -> int:
    m = NUMBERING.match(title)
    if m:
        return m.group("num").count(".") + 1
    return 1


def parse_contents_text(text: str) -> list[Entry]:
    """Pull 'title ... page' lines out of contents-page text, without AI."""
    raw = _lines(text)
    merged: list[str] = []
    for ln in raw:  # a page number alone on its own line belongs to the line above
        if LONE_NUMBER.match(ln) and merged and not ENTRY_LINE.match(merged[-1]):
            merged[-1] = f"{merged[-1]} {ln}"
        else:
            merged.append(ln)

    entries: list[Entry] = []
    for ln in merged:
        if CONTENTS_HEADING.match(ln):
            continue
        m = ENTRY_LINE.match(ln)
        if not m:
            continue
        title = m.group("title").strip(" .·…_-")
        if len(title) < 2:
            continue
        entries.append(Entry(title=title, level=_level(title), printed_page=int(m.group("page"))))
    return entries


CONTENTS_SCHEMA = {
    "type": "object",
    "properties": {
        "entries": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "level": {"type": "integer"},
                    "page": {"type": "integer"},
                },
                "required": ["title", "level", "page"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["entries"],
    "additionalProperties": False,
}


def parse_contents_ai(text: str) -> list[Entry]:
    """For contents pages the plain-text parser can't read (odd layouts, split columns)."""
    from . import ai

    data = ai.ask_json(
        system="You read the table-of-contents pages of textbooks and return them as data.",
        prompt=("List every chapter and section in this table of contents, in order. "
                "level: 1 for chapters, 2 for sections, 3 for sub-sections. "
                "page: the printed page number shown (Arabic numerals only; skip entries with "
                "roman-numeral pages such as the preface).\n\n<contents>\n" + text + "\n</contents>"),
        schema=CONTENTS_SCHEMA,
    )
    return [Entry(title=e["title"].strip(), level=max(1, min(4, e["level"])), printed_page=e["page"])
            for e in data["entries"] if e["title"].strip() and e["page"] > 0]


def read_contents(units: list[dict], use_ai: bool = True) -> list[Entry]:
    pages = find_contents_pages(units)
    if not pages:
        return []
    text = "\n".join(units[p - 1]["text"] for p in pages)
    entries = parse_contents_text(text)
    if len(entries) < 3 and use_ai:
        entries = parse_contents_ai(text)
    return entries


def _norm(text: str) -> str:
    text = NUMBERING.sub(lambda m: m.group(0)[len(m.group("num")):], text.strip())  # drop "4.2 "
    text = CHAPTER_WORD.sub("", text)
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def _printed_number(text: str) -> Optional[int]:
    """The page number printed in a page's header or footer, if any."""
    lines = _lines(text)
    for ln in lines[-2:] + lines[:2]:
        m = re.fullmatch(r"(?:page\s+)?[-–]?\s*(\d{1,4})\s*[-–]?", ln, re.IGNORECASE)
        if m:
            return int(m.group(1))
    return None


def _top_vote(votes: dict[int, int], minimum: int) -> Optional[int]:
    if not votes:
        return None
    offset, count = max(votes.items(), key=lambda kv: kv[1])
    return offset if count >= minimum and offset >= 0 else None


def detect_offset(units: list[dict], entries: list[Entry], page_labels: Optional[list[str]] = None,
                  skip: int = 0) -> Optional[int]:
    """How many PDF pages come before printed page 1 (pdf_page = printed_page + offset).

    Tries, in order: the PDF's own page labels, page numbers printed in headers/footers,
    and finding each contents heading near its printed page. None if nothing agrees.
    """
    if page_labels:
        votes: dict[int, int] = {}
        for i, label in enumerate(page_labels, start=1):
            if label.isdigit():
                votes[i - int(label)] = votes.get(i - int(label), 0) + 1
        found = _top_vote(votes, minimum=3)
        if found is not None:
            return found

    votes = {}
    for u in units[skip:]:
        n = _printed_number(u["text"])
        if n is not None and n <= len(units):
            votes[u["number"] - n] = votes.get(u["number"] - n, 0) + 1
    found = _top_vote(votes, minimum=3)
    if found is not None:
        return found

    votes = {}
    for e in entries:
        if not e.printed_page:
            continue
        target = _norm(e.title)
        if len(target) < 4:
            continue
        for d in range(0, 61):
            idx = e.printed_page + d - 1
            if idx >= len(units):
                break
            if idx < skip:
                continue
            head = _norm(" ".join(_lines(units[idx]["text"])[:6]))
            if target in head:
                votes[d] = votes.get(d, 0) + 1
                break
    return _top_vote(votes, minimum=2)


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
