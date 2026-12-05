"""Store and load a file's extracted text in the database instead of on disk."""
import json
from collections import OrderedDict
from pathlib import Path

from fastapi import HTTPException
from sqlmodel import Session

from .db import Document, DocumentContent
from .parsing import Content, Unit, read_file

_CACHE_SIZE = 8  # a few books' text, to avoid re-reading big rows on every request
_cache: "OrderedDict[str, Content]" = OrderedDict()


def _remember(file_hash: str, content: Content) -> Content:
    _cache[file_hash] = content
    _cache.move_to_end(file_hash)
    while len(_cache) > _CACHE_SIZE:
        _cache.popitem(last=False)
    return content


def save_content(session: Session, file_hash: str, kind: str, content: Content) -> None:
    """Store a file's text once (identical uploads share it). The caller commits."""
    if session.get(DocumentContent, file_hash) is None:
        session.add(DocumentContent(
            file_hash=file_hash, kind=kind,
            units_json=json.dumps(content.units, ensure_ascii=False),
            bookmarks_json=json.dumps(content.bookmarks, ensure_ascii=False),
            page_labels_json=json.dumps(content.labels, ensure_ascii=False),
        ))
    _remember(file_hash, content)


def find_content(session: Session, file_hash: str) -> Content | None:
    if file_hash in _cache:
        _cache.move_to_end(file_hash)
        return _cache[file_hash]
    row = session.get(DocumentContent, file_hash)
    if row is None:
        return None
    return _remember(file_hash, Content(json.loads(row.units_json), json.loads(row.bookmarks_json),
                                        json.loads(row.page_labels_json)))


def get_content(session: Session, doc: Document) -> Content:
    content = find_content(session, doc.file_hash)
    if content is not None:
        return content
    # Files uploaded before this change were kept on disk: move their text into the database.
    if doc.stored_path and Path(doc.stored_path).exists():
        content = read_file(Path(doc.stored_path), doc.kind)
        save_content(session, doc.file_hash, doc.kind, content)
        session.commit()
        return content
    raise HTTPException(410, f"The text of {doc.filename} is missing. Please upload it again.")


def load_units(session: Session, doc: Document) -> list[Unit]:
    return get_content(session, doc).units
