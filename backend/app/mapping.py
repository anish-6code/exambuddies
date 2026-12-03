"""Match each exam topic to the pages of a textbook that cover it."""
from dataclasses import dataclass
from typing import Optional

from . import ai
from .db import Document, TocEntry, Topic
from .search import index_for
from .toc import _norm

MAX_SECTION_PAGES = 40  # longer matches are probably a whole chapter; narrow with search
AI_MIN_CONFIDENCE = 0.5

MATCH_SCHEMA = {
    "type": "object",
    "properties": {
        "matches": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "topic": {"type": "integer"},
                    "entry": {"type": "integer"},
                    "confidence": {"type": "number"},
                },
                "required": ["topic", "entry", "confidence"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["matches"],
    "additionalProperties": False,
}


@dataclass
class Match:
    document_id: int
    toc_entry_id: Optional[int]
    pdf_start: int
    pdf_end: int
    confidence: float
    method: str


def match_by_title(topic: Topic, entries: list[TocEntry]) -> Optional[TocEntry]:
    """Free, exact-ish match: the topic's words appear as a heading. Prefer the most specific."""
    target = _norm(topic.title)
    if len(target) < 3:
        return None
    exact = [e for e in entries if _norm(e.title) == target]
    if exact:
        return max(exact, key=lambda e: e.level)
    contains = [e for e in entries if f" {target} " in f" {_norm(e.title)} "]
    if contains:
        return min(contains, key=lambda e: (e.pdf_end - e.pdf_start, -e.level))
    return None


def match_with_ai(topics: list[Topic], entries: list[TocEntry], subject: str) -> dict[int, tuple[int, float]]:
    """One AI call per book: topic index -> (entry index or -1, confidence)."""
    entry_lines = "\n".join(
        f"[{i}] {'  ' * (e.level - 1)}{e.title} (pages {e.pdf_start}-{e.pdf_end})" for i, e in enumerate(entries)
    )
    topic_lines = "\n".join(f"[{i}] {t.title}" for i, t in enumerate(topics))
    data = ai.ask_json(
        system="You match exam syllabus topics to sections of a textbook's table of contents.",
        prompt=(f"Subject: {subject or 'unknown'}\n\nFor each topic, pick the ONE most specific section that "
                "teaches it. Use entry -1 if no section covers it. confidence is 0 to 1.\n\n"
                f"<contents>\n{entry_lines}\n</contents>\n\n<topics>\n{topic_lines}\n</topics>"),
        schema=MATCH_SCHEMA,
    )
    out = {}
    for m in data["matches"]:
        if 0 <= m["topic"] < len(topics):
            entry = m["entry"] if 0 <= m["entry"] < len(entries) else -1
            out[m["topic"]] = (entry, max(0.0, min(1.0, float(m["confidence"]))))
    return out


def match_by_search(topic: Topic, doc: Document, pages: list[str], skip: int,
                    within: Optional[tuple[int, int]] = None) -> Optional[Match]:
    index = index_for(doc.file_hash, tuple(pages))
    if within:  # narrow a long section: search only inside it
        start, end = within
        scores = index.scores(topic.title)
        best = max(range(start - 1, end), key=scores.__getitem__)
        if scores[best] <= 0:
            return None
        lo = max(start, best + 1 - 2)
        return Match(doc.id, None, lo, min(end, lo + 5), 0.5, "search")
    hit = index.best_window(topic.title, skip=skip)
    if not hit:
        return None
    return Match(doc.id, None, hit.start, hit.end, 0.35, "search")


def map_topics(topics: list[Topic], books: list[tuple[Document, list[TocEntry], list[str], int]],
               subject: str = "") -> tuple[dict[int, Match], list[str]]:
    """Returns topic.id -> best Match across books, plus warnings for the user."""
    best: dict[int, Match] = {}
    warnings: list[str] = []

    def offer(topic: Topic, match: Optional[Match]):
        if match and (topic.id not in best or match.confidence > best[topic.id].confidence):
            best[topic.id] = match

    for doc, entries, pages, skip in books:
        left: list[Topic] = []
        for t in topics:
            e = match_by_title(t, entries)
            if e:
                offer(t, Match(doc.id, e.id, e.pdf_start, e.pdf_end, 0.9, "title"))
            else:
                left.append(t)

        if left and entries:
            try:
                picks = match_with_ai(left, entries, subject)
            except ai.AIError as exc:
                picks = {}
                if str(exc) not in warnings:
                    warnings.append(f"AI matching unavailable ({exc}). Used keyword search instead.")
            for i, t in enumerate(left):
                entry_i, conf = picks.get(i, (-1, 0.0))
                if entry_i >= 0 and conf >= AI_MIN_CONFIDENCE:
                    e = entries[entry_i]
                    offer(t, Match(doc.id, e.id, e.pdf_start, e.pdf_end, round(conf, 2), "ai"))

        for t in topics:
            m = best.get(t.id)
            if m is None or m.document_id != doc.id:
                if m is None:
                    offer(t, match_by_search(t, doc, pages, skip))
            elif m.pdf_end - m.pdf_start + 1 > MAX_SECTION_PAGES:
                narrowed = match_by_search(t, doc, pages, skip, within=(m.pdf_start, m.pdf_end))
                if narrowed:
                    narrowed.toc_entry_id = m.toc_entry_id
                    best[t.id] = narrowed
    return best, warnings
