"""Build, save and load the RAG index of one document (shared by identical uploads)."""
import json
import re
import shutil
import time
from collections import Counter, OrderedDict
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np

from ..config import RAG_DIR
from ..search import PageIndex
from .encoder import SentenceEncoder
from .store import VectorStore
from .text import Chunk, Sentence, make_chunks, split_sentences, surface_forms, tokenize
from .word2vec import TrainingReport, Word2Vec

VERSION = 3  # bump when the saved format or the training changes; old indexes are rebuilt
_CACHE_SIZE = 4
_cache: "OrderedDict[str, DocIndex]" = OrderedDict()


class NotIndexed(Exception):
    pass


@dataclass
class DocIndex:
    file_hash: str
    label: str  # "Page" or "Slide"
    sentences: list[Sentence]
    chunks: list[Chunk]
    model: Word2Vec
    encoder: SentenceEncoder
    store: VectorStore
    sentence_vectors: np.ndarray
    surface: dict[str, str]
    stats: dict
    headings: dict[int, str]  # page -> its heading, where the page has a real one

    def __post_init__(self):
        self.bm25 = PageIndex([c.text for c in self.chunks], tokenizer=tokenize)
        self.chunk_of = np.zeros(len(self.sentences), dtype=np.int64)
        for i, c in enumerate(self.chunks):
            self.chunk_of[c.first:c.last] = i

    def show(self, token: str) -> str:
        return self.surface.get(token, token)


def build(file_hash: str, units: list[dict], label: str, dims: int = 64, epochs: int | None = None) -> DocIndex:
    """Train the word vectors on this document, embed every chunk and sentence, and save it all."""
    started = time.perf_counter()
    sentences = split_sentences(units)
    titles = {int(u["number"]): (u.get("title") or "").strip() for u in units}
    chunks = make_chunks(sentences, titles if label == "Slide" else None)
    if not chunks:
        raise ValueError("This document has too little text to index.")

    corpus = [tokenize(s.text) for s in sentences] + [tokenize(t) for t in titles.values() if t]
    model = Word2Vec(dims=dims).fit(corpus, epochs=epochs)
    encoder = SentenceEncoder.from_model(model).fit([c.text for c in chunks])
    store = VectorStore.build(encoder.encode([c.text for c in chunks]))
    sentence_vectors = encoder.encode([s.text for s in sentences])
    surface = surface_forms([s.text for s in sentences])
    headings = page_headings(titles)

    stats = {
        "version": VERSION,
        "label": label,
        "pages": len(units),
        "words": sum(len(s.text.split()) for s in sentences),
        "sentences": len(sentences),
        "chunks": len(chunks),
        "index": store.kind,
        "training": asdict(model.report),
        "build_seconds": round(time.perf_counter() - started, 2),
    }
    index = DocIndex(file_hash, label, sentences, chunks, model, encoder, store, sentence_vectors, surface, stats,
                     headings)
    save(index)
    _remember(index)
    return index


def page_headings(titles: dict[int, str]) -> dict[int, str]:
    """Page titles that read like headings ("Chapter 3 Normalization" -> "Normalization").

    A title repeated on many pages is a running header, not a heading, and is ignored.
    """
    cleaned = {}
    for page, title in titles.items():
        t = re.sub(r"^(?:chapter|unit|section|part)\s+[\divxlc]+[.:]?\s*", "", title.strip(), flags=re.I)
        t = re.sub(r"^\d+(?:\.\d+)*\s+", "", t).strip(" .:-")
        words = t.split()
        if 1 <= len(words) <= 8 and t[:1].isupper() and not title.rstrip().endswith((".", ",", ";")) and sum(ch.isalpha() for ch in t) >= 0.6 * len(t.replace(" ", "")):
            cleaned[page] = t
    repeats = Counter(cleaned.values())
    limit = max(2, 0.3 * len(titles))
    return {p: t for p, t in cleaned.items() if repeats[t] < limit}


def _dir(file_hash: str) -> Path:
    return Path(RAG_DIR) / file_hash


def save(index: DocIndex) -> None:
    folder = _dir(index.file_hash)
    tmp = folder.with_suffix(".tmp")
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    meta = {
        "stats": index.stats,
        "words": index.model.words,
        "sentences": [asdict(s) for s in index.sentences],
        "chunks": [asdict(c) for c in index.chunks],
        "surface": index.surface,
        "headings": index.headings,
    }
    (tmp / "meta.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    arrays = {f"store_{k}": v for k, v in index.store.arrays().items()}
    arrays.update(word_vectors=index.model.vectors, counts=index.model.counts,
                  sentence_vectors=index.sentence_vectors)
    if index.encoder.common is not None:
        arrays["common"] = index.encoder.common
    np.savez(tmp / "arrays.npz", **arrays)
    shutil.rmtree(folder, ignore_errors=True)
    tmp.rename(folder)


def load(file_hash: str) -> DocIndex:
    if file_hash in _cache:
        _cache.move_to_end(file_hash)
        return _cache[file_hash]
    folder = _dir(file_hash)
    try:
        meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
        with np.load(folder / "arrays.npz") as data:
            arrays = {k: data[k] for k in data.files}
    except (OSError, ValueError) as exc:
        raise NotIndexed(file_hash) from exc
    stats = meta["stats"]
    if stats.get("version") != VERSION:
        raise NotIndexed(file_hash)

    model = Word2Vec(dims=arrays["word_vectors"].shape[1])
    model.words = meta["words"]
    model.index = {w: i for i, w in enumerate(model.words)}
    model.counts = arrays["counts"]
    model.vectors = arrays["word_vectors"]
    model.report = TrainingReport(**stats["training"])
    encoder = SentenceEncoder(model.words, model.vectors, model.counts, common=arrays.get("common"))
    store = VectorStore.from_arrays({k[6:]: v for k, v in arrays.items() if k.startswith("store_")})
    index = DocIndex(
        file_hash, stats["label"],
        [Sentence(**s) for s in meta["sentences"]],
        [Chunk(**c) for c in meta["chunks"]],
        model, encoder, store, arrays["sentence_vectors"], meta["surface"], stats,
        {int(k): v for k, v in meta["headings"].items()},
    )
    return _remember(index)


def stats_for(file_hash: str) -> dict | None:
    try:
        return load(file_hash).stats
    except NotIndexed:
        return None


def _remember(index: DocIndex) -> DocIndex:
    _cache[index.file_hash] = index
    _cache.move_to_end(index.file_hash)
    while len(_cache) > _CACHE_SIZE:
        _cache.popitem(last=False)
    return index


def forget_all() -> None:
    """Drop the in-memory copies (used by tests)."""
    _cache.clear()
