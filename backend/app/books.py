"""Book index (table of contents) endpoints."""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from pydantic import Field as PField
from sqlmodel import Session, delete, select

from . import ai, mapping, toc
from .db import Document, TocEntry, Topic, TopicMapping, get_session, utcnow
from .exams import get_exam_or_404
from .content import get_content, load_units

router = APIRouter()


class TocResponse(BaseModel):
    document_id: int
    source: Optional[str]
    page_offset: int
    entries: list[TocEntry]


def read_toc(session: Session, doc: Document, rebuild: bool = False, use_ai: bool = True) -> list[TocEntry]:
    """Find the book's sections once and store them."""
    existing = session.exec(
        select(TocEntry).where(TocEntry.document_id == doc.id).order_by(TocEntry.position)
    ).all()
    if doc.toc_source and not rebuild:
        return list(existing)

    # Topics may point at the old sections: unlink them first (Postgres enforces the foreign key),
    # and link them again below to the new section with the same title, if there is one.
    old_titles = {e.id: e.title for e in existing}
    linked = session.exec(select(TopicMapping).where(TopicMapping.toc_entry_id.in_(list(old_titles)))).all()
    relink = [(m, old_titles[m.toc_entry_id]) for m in linked]
    for m in linked:
        m.toc_entry_id = None
        session.add(m)
    session.flush()
    session.exec(delete(TocEntry).where(TocEntry.document_id == doc.id))
    content = get_content(session, doc)
    units = content.units
    contents_pages = toc.find_contents_pages(units)
    skip = contents_pages[-1] if contents_pages else 0

    entries = toc.from_bookmarks(content.bookmarks)
    if entries:
        source = "bookmarks"
        offset = toc.detect_offset(units, [], content.labels, skip=skip)
        for e in entries:
            if offset is not None and e.pdf_page - offset >= 1:
                e.printed_page = e.pdf_page - offset
    else:
        entries = toc.read_contents(units, use_ai=use_ai)
        source = "contents" if entries else "none"
        offset = toc.detect_offset(units, entries, content.labels, skip=skip)
        for e in entries:
            e.pdf_page = e.printed_page + (offset or 0)

    doc.page_offset = offset or 0
    sections = toc.build_sections(entries, doc.pages)

    rows = [
        TocEntry(document_id=doc.id, position=i, title=s.title, level=s.level,
                 printed_page=s.printed_page, pdf_start=s.pdf_start, pdf_end=s.pdf_end)
        for i, s in enumerate(sections)
    ]
    session.add_all(rows)
    session.flush()  # gives the new rows their ids
    by_title = {r.title: r.id for r in rows}
    for m, title in relink:
        m.toc_entry_id = by_title.get(title)
        session.add(m)
    doc.toc_source = source if rows else "none"
    session.add(doc)
    session.commit()
    for r in rows:
        session.refresh(r)
    return rows


def _get_book(session: Session, doc_id: int) -> Document:
    doc = session.get(Document, doc_id)
    if not doc:
        raise HTTPException(404, "Document not found.")
    if doc.kind != "pdf":
        raise HTTPException(400, "Only PDF books have a table of contents.")
    if doc.status != "parsed":
        raise HTTPException(409, doc.error or "Document is not parsed.")
    return doc


class MappingRow(BaseModel):
    topic_id: int
    topic_title: str
    unit: str
    mapping: Optional[TopicMapping]
    document_name: Optional[str] = None
    section_title: Optional[str] = None
    printed_start: Optional[int] = None
    printed_end: Optional[int] = None


class MappingsResponse(BaseModel):
    rows: list[MappingRow]
    warnings: list[str] = []


def _rows(session: Session, exam_id: int) -> list[MappingRow]:
    topics = session.exec(select(Topic).where(Topic.exam_id == exam_id).order_by(Topic.id)).all()
    rows = []
    for t in topics:
        m = session.exec(select(TopicMapping).where(TopicMapping.topic_id == t.id)).first()
        row = MappingRow(topic_id=t.id, topic_title=t.title, unit=t.unit, mapping=m)
        if m:
            doc = session.get(Document, m.document_id)
            entry = session.get(TocEntry, m.toc_entry_id) if m.toc_entry_id else None
            row.document_name = doc.filename if doc else None
            row.section_title = entry.title if entry else None
            offset = doc.page_offset if doc else 0
            row.printed_start = max(1, m.pdf_start - offset)
            row.printed_end = max(1, m.pdf_end - offset)
        rows.append(row)
    return rows


@router.get("/exams/{exam_id}/mappings", response_model=MappingsResponse)
def get_mappings(exam_id: int, session: Session = Depends(get_session)):
    get_exam_or_404(session, exam_id)
    return MappingsResponse(rows=_rows(session, exam_id))


@router.post("/exams/{exam_id}/map-topics", response_model=MappingsResponse)
def map_exam_topics(exam_id: int, rebuild: bool = False, session: Session = Depends(get_session)):
    exam = get_exam_or_404(session, exam_id)
    docs = session.exec(select(Document).where(
        Document.exam_id == exam_id, Document.kind == "pdf", Document.status == "parsed")).all()
    if not docs:
        raise HTTPException(409, "Upload a textbook PDF for this exam first.")

    topics = session.exec(select(Topic).where(Topic.exam_id == exam_id).order_by(Topic.id)).all()
    existing = {m.topic_id: m for m in session.exec(
        select(TopicMapping).where(TopicMapping.topic_id.in_([t.id for t in topics])))}
    # Never overwrite a mapping the student confirmed or edited.
    todo = [t for t in topics if t.id not in existing or (rebuild and not existing[t.id].confirmed)]
    if not todo:
        return MappingsResponse(rows=_rows(session, exam_id))

    books, warnings = [], []
    for doc in docs:
        try:
            entries = read_toc(session, doc)
        except ai.AIError as exc:
            entries = []
            warnings.append(f"{doc.filename}: could not read the contents page ({exc}).")
        units = load_units(session, doc)
        contents = toc.find_contents_pages(units)
        skip = contents[-1] if contents else 0
        books.append((doc, entries, [u["text"] for u in units], skip))

    matches, more = mapping.map_topics(todo, books, exam.subject)
    warnings += more
    for t in todo:
        old = existing.get(t.id)
        if old:
            session.delete(old)
            session.flush()
        m = matches.get(t.id)
        if m:
            session.add(TopicMapping(topic_id=t.id, document_id=m.document_id, toc_entry_id=m.toc_entry_id,
                                     pdf_start=m.pdf_start, pdf_end=m.pdf_end, confidence=m.confidence,
                                     method=m.method))
    session.commit()
    missing = [t.title for t in todo if t.id not in matches]
    if missing:
        warnings.append(f"Not found in your books: {', '.join(missing)}. Set their pages by hand.")
    return MappingsResponse(rows=_rows(session, exam_id), warnings=warnings)


class MappingUpdate(BaseModel):
    document_id: Optional[int] = None  # needed only when the topic has no mapping yet
    printed_start: Optional[int] = PField(None, ge=1)
    printed_end: Optional[int] = PField(None, ge=1)
    confirmed: bool = True


@router.put("/topics/{topic_id}/mapping", response_model=MappingRow)
def update_mapping(topic_id: int, req: MappingUpdate, session: Session = Depends(get_session)):
    """The student fixes or confirms where a topic is. Pages are the numbers printed in the book."""
    topic = session.get(Topic, topic_id)
    if not topic:
        raise HTTPException(404, "Topic not found.")
    m = session.exec(select(TopicMapping).where(TopicMapping.topic_id == topic_id)).first()

    doc_id = req.document_id or (m.document_id if m else None)
    if doc_id is None:
        raise HTTPException(422, "Choose which book this topic is in.")
    doc = session.get(Document, doc_id)
    if not doc or doc.exam_id != topic.exam_id:
        raise HTTPException(404, "That book is not part of this exam.")

    pages_changed = req.printed_start is not None or req.printed_end is not None
    if m is None and not pages_changed:
        raise HTTPException(422, "Give the start and end pages.")
    if pages_changed:
        start = req.printed_start or (m.pdf_start - doc.page_offset)
        end = req.printed_end or (m.pdf_end - doc.page_offset)
        if end < start:
            raise HTTPException(422, "The end page must be on or after the start page.")
        pdf_start, pdf_end = start + doc.page_offset, end + doc.page_offset
        if pdf_end > doc.pages:
            raise HTTPException(422, f"The book only goes up to page {doc.pages - doc.page_offset}.")
        if m is None or m.document_id != doc.id:
            if m:
                session.delete(m)
                session.flush()
            m = TopicMapping(topic_id=topic_id, document_id=doc.id, pdf_start=pdf_start, pdf_end=pdf_end,
                             method="manual", confidence=1.0)
        else:
            m.pdf_start, m.pdf_end = pdf_start, pdf_end
            m.method, m.confidence, m.toc_entry_id = "manual", 1.0, None
    m.confirmed = req.confirmed
    m.updated_at = utcnow()
    session.add(m)
    session.commit()
    return next(r for r in _rows(session, topic.exam_id) if r.topic_id == topic_id)


@router.get("/documents/{doc_id}/toc", response_model=TocResponse)
def get_toc(doc_id: int, rebuild: bool = False, session: Session = Depends(get_session)):
    doc = _get_book(session, doc_id)
    try:
        entries = read_toc(session, doc, rebuild=rebuild)
    except ai.AIError as exc:
        raise HTTPException(502, str(exc)) from exc
    return TocResponse(document_id=doc.id, source=doc.toc_source, page_offset=doc.page_offset, entries=entries)
