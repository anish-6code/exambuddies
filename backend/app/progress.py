"""Readiness: how prepared the student is, per topic, per unit and per exam.

Each topic also has a stage, the step to resume at when the student comes back:
  pages -> read (explanation) -> focus (timed session) -> quiz (recall check) -> done
A new topic starts at the first step.

A topic's readiness (0-1) mixes three signals, with recall weighted most:
  60%  recall   - average score of the latest answer to each of the last 5 questions
  20%  explained - an explanation of the topic's pages has been read
  20%  time     - focused minutes, full marks at 25 minutes (one Pomodoro)
"""
import re
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator
from sqlmodel import Session, select

from .db import Attempt, Exam, Explanation, StudySession, Topic, TopicMapping, get_session
from .exams import MAX_TOPIC_CHARS, MAX_TOPICS_PER_EXAM, MIN_TOPIC_CHARS, clean_title, get_exam_or_404

Stage = Literal["pages", "read", "focus", "quiz", "done"]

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
    stage: Stage  # the step to continue from
    last_activity: Optional[datetime]  # last explanation, focus session or answer


def stage_of(has_pages: bool, explained: bool, minutes: int, recall: Optional[float]) -> str:
    if not has_pages:
        return "pages"
    if not explained:
        return "read"
    if minutes == 0 and recall is None:
        return "focus"
    if recall is None or recall < DONE_AT:
        return "quiz"
    return "done"


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def last_activity(session: Session, ids: list[int]) -> dict[int, datetime]:
    out: dict[int, datetime] = {}
    for model, col in ((Explanation, Explanation.created_at), (StudySession, StudySession.started_at),
                       (Attempt, Attempt.created_at)):
        for tid, when in session.exec(select(model.topic_id, col).where(model.topic_id.in_(ids))):
            when = _aware(when)
            if tid not in out or when > out[tid]:
                out[tid] = when
    return out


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
    last = last_activity(session, ids)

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
            stage=stage_of(t.id in mapped, t.id in explained, minutes[t.id], r),
            last_activity=last.get(t.id),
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


# ---------------------------------------------------------------- one topic, find or open a topic

class TopicRef(BaseModel):
    topic_id: int
    title: str
    exam_id: int
    exam_name: str
    stage: Stage
    readiness: float
    last_activity: Optional[datetime]


def _refs(session: Session, topics: list[Topic]) -> list[TopicRef]:
    exams = {e.id: e.name for e in session.exec(select(Exam).where(Exam.id.in_({t.exam_id for t in topics})))}
    return [TopicRef(topic_id=p.topic_id, title=p.title, exam_id=t.exam_id, exam_name=exams.get(t.exam_id, ""),
                     stage=p.stage, readiness=p.readiness, last_activity=p.last_activity)
            for t, p in zip(topics, topic_progress(session, topics))]


@router.get("/topics/{topic_id}/progress", response_model=TopicProgress)
def get_topic_progress(topic_id: int, session: Session = Depends(get_session)):
    topic = session.get(Topic, topic_id)
    if not topic:
        raise HTTPException(404, "Topic not found.")
    return topic_progress(session, [topic])[0]


@router.get("/topics/search", response_model=list[TopicRef])
def search_topics(q: str = Query(min_length=1, max_length=MAX_TOPIC_CHARS), exam_id: Optional[int] = None,
                  session: Session = Depends(get_session)):
    """Topics whose title contains the words typed, best match first (at most 8)."""
    needle = clean_title(q).lower()
    if not needle:
        return []
    stmt = select(Topic)
    if exam_id is not None:
        stmt = stmt.where(Topic.exam_id == exam_id)
    hits = [t for t in session.exec(stmt).all() if needle in t.title.lower()]
    hits.sort(key=lambda t: (t.title.lower() != needle, not t.title.lower().startswith(needle), len(t.title)))
    return _refs(session, hits[:8])


class TopicOpen(BaseModel):
    exam_id: int
    title: str = Field(max_length=MAX_TOPIC_CHARS * 2)

    @field_validator("title")
    @classmethod
    def tidy(cls, v: str) -> str:
        v = clean_title(v)
        if len(v) < MIN_TOPIC_CHARS:
            raise ValueError(f"Topic needs at least {MIN_TOPIC_CHARS} characters.")
        if not re.search(r"[A-Za-z0-9]", v):
            raise ValueError("Topic needs some letters or numbers.")
        return v


class TopicOpened(BaseModel):
    topic: TopicRef
    created: bool  # True: a new topic, starting from the first step


@router.post("/topics/open", response_model=TopicOpened)
def open_topic(req: TopicOpen, session: Session = Depends(get_session)):
    """Continue a topic the student already has in this exam, or add it as a new one."""
    exam = get_exam_or_404(session, req.exam_id)
    topics = session.exec(select(Topic).where(Topic.exam_id == exam.id)).all()
    match = next((t for t in topics if t.title.lower() == req.title.lower()), None)
    created = match is None
    if created:
        if len(topics) >= MAX_TOPICS_PER_EXAM:
            raise HTTPException(400, f"An exam can have at most {MAX_TOPICS_PER_EXAM} topics.")
        match = Topic(exam_id=exam.id, title=req.title)
        session.add(match)
        session.commit()
        session.refresh(match)
    return TopicOpened(topic=_refs(session, [match])[0], created=created)


# ---------------------------------------------------------------- performance overview

class DayActivity(BaseModel):
    day: date
    minutes: int
    answered: int


class Overview(BaseModel):
    exams: int
    topics: int
    done: int
    studying: int
    not_started: int
    readiness: float  # 0-1, average over exams
    minutes_total: int
    minutes_week: int
    answered: int
    recall: Optional[float]  # 0-1, average over topics with answers
    week: list[DayActivity]  # last 7 days, oldest first
    continue_topic: Optional[TopicRef]  # the topic studied most recently that isn't done
    weak_topics: list[TopicRef]


@router.get("/overview", response_model=Overview)
def overview(tz: int = Query(0, ge=-14 * 60, le=14 * 60, description="Minutes east of UTC, for the student's days"),
             session: Session = Depends(get_session)):
    exams = session.exec(select(Exam)).all()
    topics = session.exec(select(Topic)).all()
    rows = topic_progress(session, list(topics))
    by_id = {t.id: t for t in topics}

    shift = timedelta(minutes=tz)
    today = (datetime.now(timezone.utc) + shift).date()
    days = [today - timedelta(days=i) for i in range(6, -1, -1)]
    minutes = dict.fromkeys(days, 0)
    answered = dict.fromkeys(days, 0)
    for started, m in session.exec(select(StudySession.started_at, StudySession.minutes)):
        d = (_aware(started) + shift).date()
        if d in minutes:
            minutes[d] += m
    for created in session.exec(select(Attempt.created_at)).all():
        d = (_aware(created) + shift).date()
        if d in answered:
            answered[d] += 1

    recalls = [r.recall for r in rows if r.recall is not None]
    started = sorted((r for r in rows if r.last_activity and r.stage != "done"),
                     key=lambda r: r.last_activity, reverse=True)
    weak = sorted((r for r in rows if r.weak), key=lambda r: r.recall or 0)[:5]
    exam_ready = [exam_progress(session, e).readiness for e in exams]
    return Overview(
        exams=len(exams), topics=len(rows),
        done=sum(r.status == "done" for r in rows),
        studying=sum(r.status == "studying" for r in rows),
        not_started=sum(r.status == "not_started" for r in rows),
        readiness=_avg(exam_ready),
        minutes_total=sum(r.minutes for r in rows), minutes_week=sum(minutes.values()),
        answered=sum(r.questions_answered for r in rows),
        recall=_avg(recalls) if recalls else None,
        week=[DayActivity(day=d, minutes=minutes[d], answered=answered[d]) for d in days],
        continue_topic=_refs(session, [by_id[started[0].topic_id]])[0] if started else None,
        weak_topics=_refs(session, [by_id[r.topic_id] for r in weak]),
    )
