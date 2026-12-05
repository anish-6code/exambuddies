"""Readiness: how prepared the student is, per topic, per unit and per exam.

A topic's readiness (0-1) mixes three signals, with recall weighted most:
  60%  recall   - average score of the latest answer to each of the last 5 questions
  20%  explained - an explanation of the topic's pages has been read
  20%  time     - focused minutes, full marks at 25 minutes (one Pomodoro)
"""
from collections import defaultdict
from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlmodel import Session, select

from .db import Attempt, Exam, Explanation, StudySession, Topic, TopicMapping, get_session
from .exams import get_exam_or_404

router = APIRouter()

RECALL_WEIGHT, EXPLAINED_WEIGHT, TIME_WEIGHT = 0.6, 0.2, 0.2
FULL_TIME_MINUTES = 25
RECENT_QUESTIONS = 5
DONE_AT = 0.7  # recall needed to call a topic done
WEAK_BELOW = 0.5  # recall below this, once tried, marks a weak topic


class TopicProgress(BaseModel):
    topic_id: int
    title: str
    unit: str
    status: str  # not_started | studying | done
    has_pages: bool
    explained: bool
    minutes: int
    questions_answered: int
    recall: Optional[float]  # 0-1, None until a question is answered
    readiness: float  # 0-1
    weak: bool


class UnitProgress(BaseModel):
    unit: str
    readiness: float
    topics: int
    done: int


class ExamProgress(BaseModel):
    exam_id: int
    days_left: Optional[int]
    readiness: float
    topics: int
    done: int
    minutes: int
    units: list[UnitProgress]
    topic_progress: list[TopicProgress]
    weak: list[int]  # topic ids, weakest first
    next_topic: Optional[int]  # what to study next


def days_left(exam: Exam) -> Optional[int]:
    if not exam.exam_date:
        return None
    return (date.fromisoformat(exam.exam_date) - date.today()).days


def recall_scores(session: Session, topic_ids: list[int]) -> dict[int, tuple[float, int]]:
    """topic id -> (recall 0-1, questions answered). Only topics with answers appear."""
    if not topic_ids:
        return {}
    attempts = session.exec(
        select(Attempt).where(Attempt.topic_id.in_(topic_ids)).order_by(Attempt.created_at, Attempt.id)
    ).all()
    latest: dict[int, dict[int, Attempt]] = defaultdict(dict)  # topic -> question -> latest attempt
    for a in attempts:
        latest[a.topic_id].pop(a.question_id, None)  # re-insert so dict order = most recent last
        latest[a.topic_id][a.question_id] = a
    out = {}
    for tid, by_q in latest.items():
        recent = list(by_q.values())[-RECENT_QUESTIONS:]
        out[tid] = (sum(a.score for a in recent) / (10 * len(recent)), len(by_q))
    return out


def topic_progress(session: Session, topics: list[Topic]) -> list[TopicProgress]:
    ids = [t.id for t in topics]
    if not ids:
        return []
    recall = recall_scores(session, ids)
    explained = set(session.exec(select(Explanation.topic_id).where(Explanation.topic_id.in_(ids))).all())
    mapped = set(session.exec(select(TopicMapping.topic_id).where(TopicMapping.topic_id.in_(ids))).all())
    minutes: dict[int, int] = defaultdict(int)
    for tid, m in session.exec(select(StudySession.topic_id, StudySession.minutes).where(StudySession.topic_id.in_(ids))):
        minutes[tid] += m

    rows = []
    for t in topics:
        r, answered = recall.get(t.id, (None, 0))
        readiness = (RECALL_WEIGHT * (r or 0) + EXPLAINED_WEIGHT * (t.id in explained)
                     + TIME_WEIGHT * min(1, minutes[t.id] / FULL_TIME_MINUTES))
        if r is not None and r >= DONE_AT:
            status = "done"
        elif r is not None or minutes[t.id] or t.id in explained or t.status == "studying":
            status = "studying"
        else:
            status = "not_started"
        rows.append(TopicProgress(
            topic_id=t.id, title=t.title, unit=t.unit, status=status, has_pages=t.id in mapped,
            explained=t.id in explained, minutes=minutes[t.id], questions_answered=answered,
            recall=None if r is None else round(r, 3), readiness=round(readiness, 3),
            weak=r is not None and r < WEAK_BELOW,
        ))
    return rows


def refresh_status(session: Session, topic_id: int) -> None:
    """Store the topic's status (done once recall reaches 70%) so lists can show it."""
    topic = session.get(Topic, topic_id)
    if topic:
        topic.status = topic_progress(session, [topic])[0].status
        session.add(topic)
        session.commit()


def _avg(values: list[float]) -> float:
    return round(sum(values) / len(values), 3) if values else 0.0


def exam_progress(session: Session, exam: Exam) -> ExamProgress:
    topics = session.exec(select(Topic).where(Topic.exam_id == exam.id).order_by(Topic.id)).all()
    rows = topic_progress(session, list(topics))

    by_unit: dict[str, list[TopicProgress]] = defaultdict(list)
    for r in rows:
        by_unit[r.unit or "Topics"].append(r)
    units = [UnitProgress(unit=u, readiness=_avg([r.readiness for r in rs]), topics=len(rs),
                          done=sum(r.status == "done" for r in rs)) for u, rs in by_unit.items()]

    weak = sorted((r for r in rows if r.weak), key=lambda r: r.recall or 0)
    # Next: a weak topic first, then the least-ready topic that has pages and isn't done.
    todo = sorted((r for r in rows if r.status != "done" and r.has_pages), key=lambda r: r.readiness)
    next_topic = weak[0].topic_id if weak else (todo[0].topic_id if todo else None)

    return ExamProgress(
        exam_id=exam.id, days_left=days_left(exam), readiness=_avg([r.readiness for r in rows]),
        topics=len(rows), done=sum(r.status == "done" for r in rows), minutes=sum(r.minutes for r in rows),
        units=units, topic_progress=rows, weak=[r.topic_id for r in weak], next_topic=next_topic,
    )


@router.get("/exams/{exam_id}/progress", response_model=ExamProgress)
def get_progress(exam_id: int, session: Session = Depends(get_session)):
    return exam_progress(session, get_exam_or_404(session, exam_id))


class DashboardExam(BaseModel):
    exam: Exam
    days_left: Optional[int]
    readiness: float
    topics: int
    done: int
    minutes: int
    weak: int
    next_topic: Optional[int]
    next_topic_title: Optional[str]


@router.get("/dashboard", response_model=list[DashboardExam])
def dashboard(session: Session = Depends(get_session)):
    """Every exam with its readiness, soonest exam first (exams without a date last)."""
    out = []
    for exam in session.exec(select(Exam)).all():
        p = exam_progress(session, exam)
        titles = {r.topic_id: r.title for r in p.topic_progress}
        out.append(DashboardExam(exam=exam, days_left=p.days_left, readiness=p.readiness, topics=p.topics,
                                 done=p.done, minutes=p.minutes, weak=len(p.weak), next_topic=p.next_topic,
                                 next_topic_title=titles.get(p.next_topic)))
    past = lambda d: d is not None and d < 0  # noqa: E731
    out.sort(key=lambda e: (past(e.days_left), e.days_left is None, e.days_left or 0, -e.exam.id))
    return out
