"""Timed study sessions (focus blocks)."""
from datetime import timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlmodel import Session, select

from .db import StudySession, Topic, get_session, utcnow

router = APIRouter()


class SessionStart(BaseModel):
    planned_minutes: int = Field(25, ge=1, le=180)


class SessionEnd(BaseModel):
    # The browser knows how long the timer really ran (pauses excluded).
    focused_minutes: int | None = Field(None, ge=0, le=600)


@router.post("/topics/{topic_id}/sessions", response_model=StudySession)
def start_session(topic_id: int, req: SessionStart, session: Session = Depends(get_session)):
    topic = session.get(Topic, topic_id)
    if not topic:
        raise HTTPException(404, "Topic not found.")
    s = StudySession(topic_id=topic_id, planned_minutes=req.planned_minutes)
    session.add(s)
    if topic.status == "not_started":
        topic.status = "studying"
        session.add(topic)
    session.commit()
    session.refresh(s)
    return s


@router.post("/sessions/{session_id}/end", response_model=StudySession)
def end_session(session_id: int, req: SessionEnd, session: Session = Depends(get_session)):
    s = session.get(StudySession, session_id)
    if not s:
        raise HTTPException(404, "Session not found.")
    if s.ended_at is None:
        s.ended_at = utcnow()
        started = s.started_at if s.started_at.tzinfo else s.started_at.replace(tzinfo=timezone.utc)
        wall = int((s.ended_at - started).total_seconds() // 60)
        # Trust the timer's count, but never more than the time that actually passed.
        s.minutes = min(req.focused_minutes, wall + 1) if req.focused_minutes is not None else wall
        session.add(s)
        session.commit()
        session.refresh(s)
    return s


def minutes_studied(session: Session, topic_id: int) -> int:
    rows = session.exec(select(StudySession).where(StudySession.topic_id == topic_id)).all()
    return sum(r.minutes for r in rows)
