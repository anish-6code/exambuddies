from datetime import datetime, timezone
from typing import Optional

from sqlmodel import Field, Session, SQLModel, create_engine

from .config import DATABASE_URL


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Exam(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str
    subject: str = ""
    exam_date: Optional[str] = None  # ISO date, e.g. "2026-12-20"
    created_at: datetime = Field(default_factory=utcnow)


class Topic(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    exam_id: int = Field(foreign_key="exam.id", index=True)
    title: str
    unit: str = ""
    status: str = "not_started"  # not_started | studying | done


class Document(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    exam_id: Optional[int] = Field(default=None, foreign_key="exam.id", index=True)
    filename: str
    stored_path: str = ""  # only set for files uploaded before text moved into the database
    file_hash: str = Field(index=True)
    kind: str  # pptx | pdf
    doc_type: str = "notes"  # book | slides | notes | past_paper
    pages: int = 0
    status: str = "uploaded"  # uploaded | parsed | failed
    error: Optional[str] = None
    toc_source: Optional[str] = None  # bookmarks | contents | none (set once the index is read)
    page_offset: int = 0  # pdf_page = printed_page + page_offset
    created_at: datetime = Field(default_factory=utcnow)


class DocumentContent(SQLModel, table=True):
    """The extracted text and index of an uploaded file, shared by identical uploads.

    Kept in the database (not on disk) so it survives hosts with temporary disks.
    """
    file_hash: str = Field(primary_key=True)
    kind: str  # pptx | pdf
    units_json: str  # [{"number", "title", "text"}, ...]
    bookmarks_json: str = "[]"  # [[level, title, pdf_page], ...]
    page_labels_json: str = "[]"
    created_at: datetime = Field(default_factory=utcnow)


class TocEntry(SQLModel, table=True):
    """One heading from the book's table of contents, with its real PDF page range."""
    id: Optional[int] = Field(default=None, primary_key=True)
    document_id: int = Field(foreign_key="document.id", index=True)
    position: int  # order in the contents
    title: str
    level: int = 1  # 1 = chapter, 2 = section, ...
    printed_page: Optional[int] = None
    pdf_start: int
    pdf_end: int


class TopicMapping(SQLModel, table=True):
    """Where a topic is in a book: a PDF page range, and how it was found."""
    id: Optional[int] = Field(default=None, primary_key=True)
    topic_id: int = Field(foreign_key="topic.id", index=True, unique=True)
    document_id: int = Field(foreign_key="document.id", index=True)
    toc_entry_id: Optional[int] = Field(default=None, foreign_key="tocentry.id")
    pdf_start: int
    pdf_end: int
    confidence: float = 0.0  # 0..1
    method: str  # title | ai | search | manual
    confirmed: bool = False
    updated_at: datetime = Field(default_factory=utcnow)


class Explanation(SQLModel, table=True):
    """A saved explanation of a topic from specific book pages."""
    id: Optional[int] = Field(default=None, primary_key=True)
    topic_id: int = Field(foreign_key="topic.id", index=True)
    document_id: int = Field(foreign_key="document.id")
    pdf_start: int
    pdf_end: int
    depth: str  # quick | standard | deep
    content: str
    created_at: datetime = Field(default_factory=utcnow)


class StudySession(SQLModel, table=True):
    """One timed focus block on a topic."""
    id: Optional[int] = Field(default=None, primary_key=True)
    topic_id: int = Field(foreign_key="topic.id", index=True)
    planned_minutes: int
    started_at: datetime = Field(default_factory=utcnow)
    ended_at: Optional[datetime] = None
    minutes: int = 0  # actual focused minutes, set when it ends


class Question(SQLModel, table=True):
    """A recall question about a topic. Questions made together share a round number."""
    id: Optional[int] = Field(default=None, primary_key=True)
    topic_id: int = Field(foreign_key="topic.id", index=True)
    round: int = 1
    kind: str  # concept | mcq
    question: str
    options_json: str = "[]"  # MCQ choices
    answer_index: int = -1  # MCQ correct choice
    model_answer: str
    key_points_json: str = "[]"  # what a full answer must mention
    page: Optional[int] = None  # printed page to review
    created_at: datetime = Field(default_factory=utcnow)


class Attempt(SQLModel, table=True):
    """A student's answer to a question, with its grade."""
    id: Optional[int] = Field(default=None, primary_key=True)
    question_id: int = Field(foreign_key="question.id", index=True)
    topic_id: int = Field(foreign_key="topic.id", index=True)
    answer: str
    score: float  # 0..10
    feedback: str = ""
    correct_points_json: str = "[]"
    missing_points_json: str = "[]"
    created_at: datetime = Field(default_factory=utcnow)


class Summary(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    document_id: int = Field(foreign_key="document.id", index=True)
    file_hash: str = Field(index=True)
    words: int
    style: str  # bullets | simple | story | exam
    marks: Optional[int] = None  # 2 | 5 | 10 when style == "exam"
    content: str
    word_count: int = 0
    created_at: datetime = Field(default_factory=utcnow)


def engine_url(url: str) -> str:
    """Accept the postgres:// URLs that Neon and others hand out, using the psycopg 3 driver."""
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix):]
    return url


def make_engine(url: str):
    url = engine_url(url)
    if url.startswith("sqlite"):
        return create_engine(url, connect_args={"check_same_thread": False})
    # Hosted Postgres (e.g. Neon) closes idle connections: test each one before use.
    return create_engine(url, pool_pre_ping=True, pool_recycle=300)


engine = make_engine(DATABASE_URL)


def init_db() -> None:
    SQLModel.metadata.create_all(engine)


def get_session():
    with Session(engine) as session:
        yield session
