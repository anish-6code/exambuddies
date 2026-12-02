import hashlib
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

from fastapi import Depends, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from sqlmodel import Session, select

from .config import FRONTEND_ORIGIN, MAX_UPLOAD_MB, UPLOAD_DIR
from .db import Document, get_session, init_db
from .parsing import load_units, parse_and_cache, total_chars

ALLOWED = {".pptx": "pptx", ".pdf": "pdf"}
DOC_TYPES = {"book", "slides", "notes", "past_paper"}


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(title="ExamBuddies API", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[FRONTEND_ORIGIN],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health():
    return {"status": "ok"}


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

    data = await file.read()
    if not data:
        raise HTTPException(400, "The file is empty.")
    if len(data) > MAX_UPLOAD_MB * 1024 * 1024:
        raise HTTPException(413, f"File is larger than {MAX_UPLOAD_MB} MB.")

    file_hash = hashlib.sha256(data).hexdigest()
    stored = UPLOAD_DIR / f"{file_hash}{ext}"
    if not stored.exists():  # same file uploaded twice is stored once
        stored.write_bytes(data)

    doc = Document(
        exam_id=exam_id,
        filename=Path(file.filename).name,
        stored_path=str(stored),
        file_hash=file_hash,
        kind=ALLOWED[ext],
        doc_type=doc_type,
    )
    try:
        units = parse_and_cache(doc.stored_path, doc.kind)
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
    return {"document_id": doc.id, "units": load_units(doc.stored_path)}


def _get_doc(session: Session, doc_id: int) -> Document:
    doc = session.get(Document, doc_id)
    if not doc:
        raise HTTPException(404, "Document not found.")
    return doc
