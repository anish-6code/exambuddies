"""Studying a topic: its book pages and an AI explanation with page citations."""
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlmodel import Session, select

from . import ai
from .db import Document, Exam, Explanation, Topic, TopicMapping, engine, get_session
from .content import load_units

router = APIRouter()

MAX_SOURCE_CHARS = 150_000  # roughly 40-50 textbook pages


class StudyInfo(BaseModel):
    topic: Topic
    exam: Exam
    mapping: Optional[TopicMapping]
    document: Optional[Document]
    printed_start: Optional[int] = None
    printed_end: Optional[int] = None
    saved_explanation: Optional[Explanation] = None  # latest one for the current pages


def _load(session: Session, topic_id: int) -> tuple[Topic, Exam, Optional[TopicMapping], Optional[Document]]:
    topic = session.get(Topic, topic_id)
    if not topic:
        raise HTTPException(404, "Topic not found.")
    exam = session.get(Exam, topic.exam_id)
    m = session.exec(select(TopicMapping).where(TopicMapping.topic_id == topic_id)).first()
    doc = session.get(Document, m.document_id) if m else None
    return topic, exam, m, doc


@router.get("/topics/{topic_id}/study", response_model=StudyInfo)
def study_info(topic_id: int, session: Session = Depends(get_session)):
    topic, exam, m, doc = _load(session, topic_id)
    info = StudyInfo(topic=topic, exam=exam, mapping=m, document=doc)
    if m and doc:
        info.printed_start = max(1, m.pdf_start - doc.page_offset)
        info.printed_end = max(1, m.pdf_end - doc.page_offset)
        info.saved_explanation = _cached(session, topic.id, doc.id, m.pdf_start, m.pdf_end)
    return info


@router.get("/documents/{doc_id}/page")
def book_page(doc_id: int, printed: int, session: Session = Depends(get_session)):
    """Text of one page, by the number printed in the book (used when a citation is clicked)."""
    doc = session.get(Document, doc_id)
    if not doc or doc.status != "parsed":
        raise HTTPException(404, "Document not found.")
    pdf_page = printed + doc.page_offset
    units = load_units(session, doc)
    if not 1 <= pdf_page <= len(units):
        raise HTTPException(404, f"Page {printed} is not in this book.")
    return {"printed": printed, "pdf_page": pdf_page, "text": units[pdf_page - 1]["text"]}


def _cached(session: Session, topic_id: int, document_id: int, pdf_start: int, pdf_end: int,
            depth: Optional[str] = None) -> Optional[Explanation]:
    """The saved explanation for exactly these pages (and depth, if given), newest first."""
    q = select(Explanation).where(
        Explanation.topic_id == topic_id, Explanation.document_id == document_id,
        Explanation.pdf_start == pdf_start, Explanation.pdf_end == pdf_end,
    )
    if depth:
        q = q.where(Explanation.depth == depth)
    return session.exec(q.order_by(Explanation.id.desc())).first()


@router.get("/topics/{topic_id}/explanation")
def explanation(topic_id: int, depth: Literal["quick", "standard", "deep"] = "standard",
                fresh: bool = False, session: Session = Depends(get_session)):
    """Stream an explanation of the topic from its mapped pages (plain text / Markdown).

    A saved explanation for the same pages and depth is returned instantly unless fresh=true.
    """
    topic, exam, m, doc = _load(session, topic_id)
    if not m or not doc:
        raise HTTPException(409, "Set this topic's pages first.")

    units = load_units(session, doc)
    pages = [(n - doc.page_offset, units[n - 1]["text"]) for n in range(m.pdf_start, m.pdf_end + 1)]
    size = sum(len(t) for _, t in pages)
    if size > MAX_SOURCE_CHARS:
        raise HTTPException(422, f"These {len(pages)} pages are too long to explain at once. "
                                 "Narrow the topic's pages (about 40 or fewer) and try again.")
    if size < 50:
        raise HTTPException(422, "These pages have no readable text.")
    try:
        ai.ensure_ready()
    except ai.AIError as exc:
        raise HTTPException(502, str(exc)) from exc

    key = dict(topic_id=topic.id, document_id=doc.id, pdf_start=m.pdf_start, pdf_end=m.pdf_end, depth=depth)
    cached = _cached(session, **key)
    if cached and not fresh:
        return StreamingResponse(iter([cached.content]), media_type="text/plain; charset=utf-8",
                                 headers={"X-ExamBuddies-Cache": "hit"})
    title, subject = topic.title, exam.subject if exam else ""

    def generate():
        parts: list[str] = []
        try:
            for chunk in ai.explain_stream(title, subject, pages, depth):
                parts.append(chunk)
                yield chunk
        except ai.AIError as exc:
            yield f"\n\n> **ExamBuddies:** {exc}"
            return
        with Session(engine) as s:
            old = _cached(s, **key)
            if old:
                s.delete(old)  # keep only the newest explanation per depth
            s.add(Explanation(content="".join(parts), **key))
            s.commit()

    # Give the database connection back before the (possibly minute-long) stream starts;
    # generate() opens its own session to save the result.
    session.close()
    return StreamingResponse(generate(), media_type="text/plain; charset=utf-8")
