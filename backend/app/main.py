import hashlib
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal, Optional

from fastapi import Depends, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlmodel import Session, select

from . import ai
from .config import FRONTEND_ORIGINS, MAX_UPLOAD_MB
from .db import Document, Exam, Summary, get_session, init_db
from .books import router as books_router
from .exams import router as exams_router
from .progress import router as progress_router
from .quiz import router as quiz_router
from .rag_api import router as rag_router
from .sessions import router as sessions_router
from .study import router as study_router
from .content import find_content, load_units, save_content
from .parsing import read_bytes, total_chars

ALLOWED = {".pptx": "pptx", ".pdf": "pdf"}
DOC_TYPES = {"book", "slides", "notes", "past_paper"}


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(title="ExamBuddies API", version="0.1.0", lifespan=lifespan)

app.include_router(exams_router)
app.include_router(books_router)
app.include_router(study_router)
app.include_router(sessions_router)
app.include_router(quiz_router)
app.include_router(progress_router)
app.include_router(rag_router)

app.add_middleware(
    CORSMiddleware,
    allow_origins=FRONTEND_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-ExamBuddies-Cache"],
)


@app.get("/health")
def health():
    """`ai` says whether an Anthropic API key is set (the key itself is never returned)."""
    return {"status": "ok", "ai": ai.is_configured()}


@app.post("/documents", response_model=Document)
async def upload_document(
    file: UploadFile = File(...),
    doc_type: str = Form("notes"),
    exam_id: Optional[int] = Form(None),
    session: Session = Depends(get_session),
):
    ext = Path(file.filename or "").suffix.lower()
    if ext not in ALLOWED:
        raise HTTPException(400, "Only .pptx and .pdf files are supported.")
    if doc_type not in DOC_TYPES:
        raise HTTPException(400, f"doc_type must be one of {sorted(DOC_TYPES)}")
    if exam_id is not None and not session.get(Exam, exam_id):
        raise HTTPException(404, "Exam not found.")

    data = await file.read()
    if not data:
        raise HTTPException(400, "The file is empty.")
    if len(data) > MAX_UPLOAD_MB * 1024 * 1024:
        raise HTTPException(413, f"File is larger than {MAX_UPLOAD_MB} MB.")

    file_hash = hashlib.sha256(data).hexdigest()
    doc = Document(
        exam_id=exam_id,
        filename=Path(file.filename).name,
        file_hash=file_hash,
        kind=ALLOWED[ext],
        doc_type=doc_type,
    )
    try:
        # Only the extracted text is kept (in the database); the file itself is not stored.
        content = find_content(session, file_hash) or read_bytes(data, doc.kind)  # same file: reuse its text
        save_content(session, file_hash, doc.kind, content)  # no-op if already stored
        units = content.units
        doc.pages = len(units)
        if total_chars(units) < 20:
            doc.status = "failed"
            doc.error = ("No readable text found. The file may be scanned images; "
                         "scanned files are not supported yet.")
        else:
            doc.status = "parsed"
    except Exception as exc:  # corrupt or password-protected files
        doc.status = "failed"
        doc.error = f"Could not read this file: {exc.__class__.__name__}"
    session.add(doc)
    session.commit()
    session.refresh(doc)
    return doc


@app.get("/documents", response_model=list[Document])
def list_documents(session: Session = Depends(get_session)):
    return session.exec(select(Document).order_by(Document.id.desc())).all()


@app.get("/documents/{doc_id}", response_model=Document)
def get_document(doc_id: int, session: Session = Depends(get_session)):
    return _get_doc(session, doc_id)


@app.get("/documents/{doc_id}/text")
def get_document_text(doc_id: int, session: Session = Depends(get_session)):
    doc = _get_doc(session, doc_id)
    if doc.status != "parsed":
        raise HTTPException(409, doc.error or "Document is not parsed.")
    return {"document_id": doc.id, "units": load_units(session, doc)}


class SummaryRequest(BaseModel):
    words: int = Field(300, ge=50, le=3000)
    style: Literal["bullets", "simple", "story", "exam"] = "bullets"
    marks: Optional[Literal[2, 5, 10]] = None


@app.post("/documents/{doc_id}/summary", response_model=Summary)
def create_summary(doc_id: int, req: SummaryRequest, session: Session = Depends(get_session)):
    doc = _get_doc(session, doc_id)
    if doc.status != "parsed":
        raise HTTPException(409, doc.error or "Document is not parsed.")
    marks = req.marks if req.style == "exam" else None
    if req.style == "exam" and marks is None:
        raise HTTPException(422, "Choose 2, 5 or 10 marks for an exam answer.")

    # Same file + same options = reuse the saved summary (no AI cost).
    cached = session.exec(
        select(Summary).where(
            Summary.file_hash == doc.file_hash, Summary.words == req.words,
            Summary.style == req.style, Summary.marks == marks,
        )
    ).first()
    if cached:
        return cached

    label = "Slide" if doc.kind == "pptx" else "Page"
    try:
        content = ai.summarize(load_units(session, doc), label, req.words, req.style, marks)
    except ai.AIError as exc:
        raise HTTPException(502, str(exc)) from exc

    summary = Summary(document_id=doc.id, file_hash=doc.file_hash, words=req.words, style=req.style,
                      marks=marks, content=content, word_count=ai.word_count(content))
    session.add(summary)
    session.commit()
    session.refresh(summary)
    return summary


@app.get("/summaries", response_model=list[Summary])
def list_summaries(session: Session = Depends(get_session)):
    return session.exec(select(Summary).order_by(Summary.id.desc())).all()


def _get_doc(session: Session, doc_id: int) -> Document:
    doc = session.get(Document, doc_id)
    if not doc:
        raise HTTPException(404, "Document not found.")
    return doc
