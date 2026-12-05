"""Recall quizzes: questions made from the topic's book pages, and grading."""
import json
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlmodel import Session, func, select

from . import ai
from .db import Question, get_session
from .study import MAX_SOURCE_CHARS, _load
from .parsing import load_units

router = APIRouter()


class QuestionPublic(BaseModel):
    """What the student sees before answering (no answers included)."""
    id: int
    kind: str
    question: str
    options: list[str]
    page: Optional[int]


class QuizOut(BaseModel):
    topic_id: int
    round: int
    questions: list[QuestionPublic]


class QuizRequest(BaseModel):
    concept: int = Field(3, ge=0, le=6)
    mcq: int = Field(2, ge=0, le=6)


def public(q: Question) -> QuestionPublic:
    return QuestionPublic(id=q.id, kind=q.kind, question=q.question, options=json.loads(q.options_json), page=q.page)


def topic_pages(session: Session, topic_id: int) -> tuple[str, str, list[tuple[int, str]]]:
    """(topic title, subject, [(printed page, text)]) for a mapped topic."""
    topic, exam, m, doc = _load(session, topic_id)
    if not m or not doc:
        raise HTTPException(409, "Set this topic's pages first.")
    units = load_units(doc.stored_path)
    pages = [(n - doc.page_offset, units[n - 1]["text"]) for n in range(m.pdf_start, m.pdf_end + 1)]
    if sum(len(t) for _, t in pages) > MAX_SOURCE_CHARS:
        raise HTTPException(422, "This topic's pages are too long. Narrow them to about 40 pages.")
    return topic.title, (exam.subject if exam else ""), pages


def _valid(q: dict) -> bool:
    if not q["question"].strip() or not q["model_answer"].strip():
        return False
    if q["kind"] == "mcq":
        return len(q["options"]) >= 2 and 0 <= q["answer_index"] < len(q["options"])
    return True


@router.post("/topics/{topic_id}/quiz", response_model=QuizOut)
def new_quiz(topic_id: int, req: QuizRequest = QuizRequest(), session: Session = Depends(get_session)):
    if req.concept + req.mcq == 0:
        raise HTTPException(422, "Ask for at least one question.")
    title, subject, pages = topic_pages(session, topic_id)
    earlier = session.exec(select(Question.question).where(Question.topic_id == topic_id)).all()
    try:
        raw = ai.make_questions(title, subject, pages, req.concept, req.mcq, avoid=list(earlier))
    except ai.AIError as exc:
        raise HTTPException(502, str(exc)) from exc

    good = [q for q in raw if _valid(q)]
    if not good:
        raise HTTPException(502, "The AI didn't write usable questions. Try again.")
    last_round = session.exec(select(func.max(Question.round)).where(Question.topic_id == topic_id)).one()
    round_no = (last_round or 0) + 1
    rows = []
    for q in good:
        mcq = q["kind"] == "mcq"
        page = q["page"] if any(q["page"] == n for n, _ in pages) else None
        rows.append(Question(
            topic_id=topic_id, round=round_no, kind=q["kind"], question=q["question"].strip(),
            options_json=json.dumps(q["options"] if mcq else []), answer_index=q["answer_index"] if mcq else -1,
            model_answer=q["model_answer"].strip(), key_points_json=json.dumps(q["key_points"]), page=page,
        ))
    session.add_all(rows)
    session.commit()
    for r in rows:
        session.refresh(r)
    return QuizOut(topic_id=topic_id, round=round_no, questions=[public(r) for r in rows])
