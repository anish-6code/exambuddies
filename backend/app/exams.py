"""Exams and their syllabus topics."""
import re
from datetime import date, timedelta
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
    return [clean_title(p) for p in parts if len(clean_title(p)) >= MIN_TOPIC_CHARS]


MIN_TOPIC_CHARS, MAX_TOPIC_CHARS = 2, 150
MAX_TOPICS_TEXT = 20_000  # characters of pasted syllabus
MAX_TOPICS_PER_EXAM = 300


def clean_title(text: str) -> str:
    """Trim, collapse spaces and cap the length of a topic title."""
    return re.sub(r"\s+", " ", text).strip(" .")[:MAX_TOPIC_CHARS].strip()


class ExamCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    subject: str = Field("", max_length=80)
    exam_date: Optional[date] = None
    topics_text: str = Field("", max_length=MAX_TOPICS_TEXT)

    @field_validator("name")
    @classmethod
    def name_long_enough(cls, v: str) -> str:
        v = re.sub(r"\s+", " ", v).strip()
        if len(v) < 2:
            raise ValueError("Exam name needs at least 2 characters.")
        return v

    @field_validator("subject")
    @classmethod
    def tidy_subject(cls, v: str) -> str:
        return re.sub(r"\s+", " ", v).strip()

    @field_validator("exam_date")
    @classmethod
    def date_within_two_years(cls, v: Optional[date]) -> Optional[date]:
        if v is None:
            return v
        today = date.today()
        if v < today:
            raise ValueError("Exam date can't be in the past.")
        if v > max_exam_date(today):
            raise ValueError("Exam date must be within the next 2 years.")
        return v


MAX_EXAM_YEARS = 2


def max_exam_date(today: date) -> date:
    """The latest allowed exam date: the same day, MAX_EXAM_YEARS from today (Feb 29 -> Feb 28)."""
    try:
        return today.replace(year=today.year + MAX_EXAM_YEARS)
    except ValueError:
        return today.replace(year=today.year + MAX_EXAM_YEARS, day=28)


class TopicsAdd(BaseModel):
    text: str = Field(min_length=1, max_length=MAX_TOPICS_TEXT)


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
    parsed = parse_topics(text)
    if not parsed:
        raise HTTPException(400, "No topics found. Put one topic per line (at least 2 characters each).")
    existing = {t.title.lower() for t in session.exec(select(Topic).where(Topic.exam_id == exam_id))}
    new = [(u, t) for u, t in parsed if t.lower() not in existing]
    if len(existing) + len(new) > MAX_TOPICS_PER_EXAM:
        raise HTTPException(400, f"An exam can have at most {MAX_TOPICS_PER_EXAM} topics.")
    added = []
    for unit, title in new:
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
    taken = {e.lower() for e in session.exec(select(Exam.name)).all()}
    if req.name.lower() in taken:
        raise HTTPException(409, f'You already have an exam called "{req.name}".')
    if req.topics_text.strip() and not parse_topics(req.topics_text):
        raise HTTPException(400, "No topics found. Put one topic per line (at least 2 characters each).")
    exam = Exam(name=req.name, subject=req.subject,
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
