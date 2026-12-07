"""Endpoints of the local RAG engine (no AI service, no API key)."""
import re
import threading
from dataclasses import asdict
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator
from sqlmodel import Session, select

from .content import load_units
from .db import Document, get_session
from .rag import engine
from .rag.explain import explain
from .rag.retrieve import hybrid_search
from .rag.summarize import NoMatch, summarize
from .rag.text import tokenize

router = APIRouter(prefix="/rag", tags=["rag"])
_build_lock = threading.Lock()  # one training run at a time: it uses all the CPU it gets


class IndexInfo(BaseModel):
    document_id: int
    filename: str
    kind: str
    pages: int
    indexed: bool
    stats: Optional[dict] = None


def _clean_query(v: Optional[str]) -> Optional[str]:
    if v is None:
        return None
    v = re.sub(r"\s+", " ", v).strip()
    if not v:
        return None
    if len(v) < 2 or not re.search(r"[A-Za-z0-9]", v):
        raise ValueError("Type a topic of at least 2 letters or numbers.")
    return v


class RagSummaryRequest(BaseModel):
    query: Optional[str] = Field(None, max_length=150, description="Topic to summarize; empty = whole document")
    words: int = Field(250, ge=50, le=1500)
    style: Literal["bullets", "paragraph"] = "bullets"

    @field_validator("query")
    @classmethod
    def _query(cls, v: Optional[str]) -> Optional[str]:
        return _clean_query(v)


class SearchRequest(BaseModel):
    query: str = Field(..., max_length=150)
    k: int = Field(6, ge=1, le=20)

    @field_validator("query")
    @classmethod
    def _required(cls, v: str) -> str:
        v = _clean_query(v)
        if v is None:
            raise ValueError("Type something to search for.")
        return v


class ExplainRequest(BaseModel):
    topic: str = Field(..., max_length=150)
    depth: Literal["quick", "standard", "deep"] = "standard"

    @field_validator("topic")
    @classmethod
    def _required(cls, v: str) -> str:
        v = _clean_query(v)
        if v is None:
            raise ValueError("Type the topic to explain.")
        return v


def _doc(session: Session, doc_id: int) -> Document:
    doc = session.get(Document, doc_id)
    if not doc:
        raise HTTPException(404, "Document not found.")
    if doc.status != "parsed":
        raise HTTPException(409, doc.error or "This document could not be read.")
    return doc


def _info(doc: Document) -> IndexInfo:
    stats = engine.stats_for(doc.file_hash)
    return IndexInfo(document_id=doc.id, filename=doc.filename, kind=doc.kind, pages=doc.pages,
                     indexed=stats is not None, stats=stats)


def _index(session: Session, doc: Document, rebuild: bool = False) -> engine.DocIndex:
    if not rebuild:
        try:
            return engine.load(doc.file_hash)
        except engine.NotIndexed:
            pass
    with _build_lock:
        if not rebuild:  # another request may have built it while this one waited
            try:
                return engine.load(doc.file_hash)
            except engine.NotIndexed:
                pass
        try:
            return engine.build(doc.file_hash, load_units(session, doc), "Slide" if doc.kind == "pptx" else "Page")
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc


@router.get("/documents", response_model=list[IndexInfo])
def list_documents(session: Session = Depends(get_session)):
    """Readable documents, newest first, each once (the same file uploaded twice shares an index)."""
    docs = session.exec(select(Document).where(Document.status == "parsed").order_by(Document.id.desc())).all()
    seen: set[str] = set()
    out = []
    for d in docs:
        if d.file_hash not in seen:
            seen.add(d.file_hash)
            out.append(_info(d))
    return out


@router.get("/documents/{doc_id}/index", response_model=IndexInfo)
def get_index(doc_id: int, session: Session = Depends(get_session)):
    return _info(_doc(session, doc_id))


@router.post("/documents/{doc_id}/index", response_model=IndexInfo)
def build_index(doc_id: int, rebuild: bool = False, session: Session = Depends(get_session)):
    """Train the word vectors on this document and build its vector index (a few seconds)."""
    doc = _doc(session, doc_id)
    _index(session, doc, rebuild=rebuild)
    return _info(doc)


@router.post("/documents/{doc_id}/summary")
def rag_summary(doc_id: int, req: RagSummaryRequest, session: Session = Depends(get_session)):
    doc = _doc(session, doc_id)
    index = _index(session, doc)
    try:
        result = summarize(index, req.query, req.words, req.style, name=doc.filename)
    except NoMatch as exc:
        raise HTTPException(404, str(exc)) from exc
    return {"document_id": doc.id, **asdict(result)}


@router.post("/documents/{doc_id}/explain")
def rag_explain(doc_id: int, req: ExplainRequest, session: Session = Depends(get_session)):
    """A structured lesson on the topic, built from the document by our own explainer."""
    doc = _doc(session, doc_id)
    index = _index(session, doc)
    try:
        result = explain(index, req.topic, req.depth)
    except NoMatch as exc:
        raise HTTPException(404, str(exc)) from exc
    return {"document_id": doc.id, **asdict(result)}


@router.post("/documents/{doc_id}/search")
def rag_search(doc_id: int, req: SearchRequest, session: Session = Depends(get_session)):
    """The passages the summarizer would read for this query, with both of their scores."""
    doc = _doc(session, doc_id)
    index = _index(session, doc)
    hits = hybrid_search(index, req.query, req.k)
    return {
        "query": req.query,
        "label": index.label,
        "results": [{**asdict(h), "page": index.chunks[h.chunk].page, "text": index.chunks[h.chunk].text}
                    for h in hits],
    }


@router.get("/documents/{doc_id}/similar")
def similar_words(doc_id: int, word: str = Query(..., min_length=2, max_length=40),
                  n: int = Query(8, ge=1, le=20), session: Session = Depends(get_session)):
    """Words the model learned to use like this one: a window into what it learned."""
    doc = _doc(session, doc_id)
    index = _index(session, doc)
    tokens = tokenize(word)
    if not tokens:
        raise HTTPException(422, "That word is too common to have a meaning of its own (like 'the').")
    token = tokens[0]
    neighbours = index.model.most_similar(token, n)
    if not neighbours:
        raise HTTPException(404, f"“{word}” does not appear in this document.")
    return {
        "word": word,
        "token": token,
        "count": int(index.model.counts[index.model.index[token]]),
        "neighbours": [{"word": index.show(w), "score": s} for w, s in neighbours],
    }
