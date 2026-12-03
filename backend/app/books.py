"""Book index (table of contents) endpoints."""
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlmodel import Session, delete, select

from . import toc
from .db import Document, TocEntry, get_session

router = APIRouter()


class TocResponse(BaseModel):
    document_id: int
    source: Optional[str]
    page_offset: int
    entries: list[TocEntry]


def read_toc(session: Session, doc: Document, rebuild: bool = False) -> list[TocEntry]:
    """Find the book's sections once and store them."""
    existing = session.exec(
        select(TocEntry).where(TocEntry.document_id == doc.id).order_by(TocEntry.position)
    ).all()
    if doc.toc_source and not rebuild:
        return list(existing)

    session.exec(delete(TocEntry).where(TocEntry.document_id == doc.id))
    entries = toc.from_bookmarks(Path(doc.stored_path))
    source = "bookmarks" if entries else "none"
    sections = toc.build_sections(entries, doc.pages)

    rows = [
        TocEntry(document_id=doc.id, position=i, title=s.title, level=s.level,
                 printed_page=s.printed_page, pdf_start=s.pdf_start, pdf_end=s.pdf_end)
        for i, s in enumerate(sections)
    ]
    session.add_all(rows)
    doc.toc_source = source if rows else "none"
    session.add(doc)
    session.commit()
    for r in rows:
        session.refresh(r)
    return rows


def _get_book(session: Session, doc_id: int) -> Document:
    doc = session.get(Document, doc_id)
    if not doc:
        raise HTTPException(404, "Document not found.")
    if doc.kind != "pdf":
        raise HTTPException(400, "Only PDF books have a table of contents.")
    if doc.status != "parsed":
        raise HTTPException(409, doc.error or "Document is not parsed.")
    return doc


@router.get("/documents/{doc_id}/toc", response_model=TocResponse)
def get_toc(doc_id: int, rebuild: bool = False, session: Session = Depends(get_session)):
    doc = _get_book(session, doc_id)
    entries = read_toc(session, doc, rebuild=rebuild)
    return TocResponse(document_id=doc.id, source=doc.toc_source, page_offset=doc.page_offset, entries=entries)
