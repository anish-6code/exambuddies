"""Exams and their syllabus topics."""
import re
from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlmodel import Session, select

from .db import (Attempt, Document, Exam, Explanation, Question, StudySession, Topic, TopicMapping,
                 get_session)

router = APIRouter()

UNIT_RE = re.compile(r"^(unit|module|chapter|part)\s*[\w.-]*\s*[:\-–]?\s*(.*)$", re.IGNORECASE)
BULLET_RE = re.compile(r"^\s*(?:[-*•▪◦]|\d+[.)]|[a-z][.)]|\(\w+\))\s+", re.IGNORECASE)


def parse_topics(text: str) -> list[tuple[str, str]]:
    """Turn pasted syllabus text into (unit, topic) pairs.

    "Unit 2: Database design" starts a unit. "Unit 3: ER model, keys" starts unit
    "Unit 3" and adds its listed topics. Commas or semicolons split a line into topics.
    """
    results: list[tuple[str, str]] = []
    unit = ""
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        m = UNIT_RE.match(line)
        if m:
            rest = m.group(2).strip()
            if "," in rest or ";" in rest:
                unit = line[: len(line) - len(rest)].strip(" :-–")
                results.extend((unit, t) for t in _split(rest))
            else:
                unit = line.rstrip(":").strip()
            continue
        line = BULLET_RE.sub("", line).strip()
        results.extend((unit, t) for t in _split(line))
    # Remove duplicates, keep order
    seen: set[str] = set()
    unique = []
    for u, t in results:
        key = t.lower()
        if key not in seen:
            seen.add(key)
            unique.append((u, t))
    return unique


def _split(line: str) -> list[str]:
    parts = re.split(r"[;,]\s*", line)
    return [p.strip(" .") for p in parts if len(p.strip(" .")) >= 2]


class ExamCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    subject: str = ""
    exam_date: Optional[date] = None
    topics_text: str = ""


class TopicsAdd(BaseModel):
    text: str = Field(min_length=1)


class ExamDetail(BaseModel):
    exam: Exam
    topics: list[Topic]
    documents: list[Document]


def _delete_topic_data(session: Session, topic_id: int) -> None:
    """Remove everything that belongs to a topic (its page mapping, explanations, ...)."""
    for m in session.exec(select(TopicMapping).where(TopicMapping.topic_id == topic_id)):
        session.delete(m)
    for model in (Attempt, Question, Explanation, StudySession):  # attempts before their questions
        for row in session.exec(select(model).where(model.topic_id == topic_id)):
            session.delete(row)
    session.flush()


def get_exam_or_404(session: Session, exam_id: int) -> Exam:
    exam = session.get(Exam, exam_id)
    if not exam:
        raise HTTPException(404, "Exam not found.")
    return exam


def _add_topics(session: Session, exam_id: int, text: str) -> list[Topic]:
    existing = {t.title.lower() for t in session.exec(select(Topic).where(Topic.exam_id == exam_id))}
    added = []
    for unit, title in parse_topics(text):
        if title.lower() in existing:
            continue
        topic = Topic(exam_id=exam_id, unit=unit, title=title)
        session.add(topic)
        added.append(topic)
    session.commit()
    for t in added:
        session.refresh(t)
    return added


@router.post("/exams", response_model=Exam)
def create_exam(req: ExamCreate, session: Session = Depends(get_session)):
    exam = Exam(name=req.name.strip(), subject=req.subject.strip(),
                exam_date=req.exam_date.isoformat() if req.exam_date else None)
    session.add(exam)
    session.commit()
    session.refresh(exam)
    if req.topics_text.strip():
        _add_topics(session, exam.id, req.topics_text)
        session.refresh(exam)  # the commit above expired it
    return exam


@router.get("/exams", response_model=list[Exam])
def list_exams(session: Session = Depends(get_session)):
    return session.exec(select(Exam).order_by(Exam.id.desc())).all()


@router.get("/exams/{exam_id}", response_model=ExamDetail)
def get_exam(exam_id: int, session: Session = Depends(get_session)):
    exam = get_exam_or_404(session, exam_id)
    topics = session.exec(select(Topic).where(Topic.exam_id == exam_id).order_by(Topic.id)).all()
    docs = session.exec(select(Document).where(Document.exam_id == exam_id).order_by(Document.id)).all()
    return ExamDetail(exam=exam, topics=topics, documents=docs)


@router.delete("/exams/{exam_id}")
def delete_exam(exam_id: int, session: Session = Depends(get_session)):
    exam = get_exam_or_404(session, exam_id)
    for t in session.exec(select(Topic).where(Topic.exam_id == exam_id)):
        _delete_topic_data(session, t.id)
        session.delete(t)
    for d in session.exec(select(Document).where(Document.exam_id == exam_id)):
        d.exam_id = None  # keep the file and its summaries
    session.delete(exam)
    session.commit()
    return {"deleted": exam_id}


@router.post("/exams/{exam_id}/topics", response_model=list[Topic])
def add_topics(exam_id: int, req: TopicsAdd, session: Session = Depends(get_session)):
    get_exam_or_404(session, exam_id)
    return _add_topics(session, exam_id, req.text)


@router.delete("/topics/{topic_id}")
def delete_topic(topic_id: int, session: Session = Depends(get_session)):
    topic = session.get(Topic, topic_id)
    if not topic:
        raise HTTPException(404, "Topic not found.")
    _delete_topic_data(session, topic_id)
    session.delete(topic)
    session.commit()
    return {"deleted": topic_id}
