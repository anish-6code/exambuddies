"""Split a document's pages into sentences and retrieval chunks."""
import re
from collections import Counter, defaultdict
from dataclasses import dataclass

from ..search import tokenize as _words  # the BM25 page search's tokens, before stemming

_BULLET = re.compile(r"^\s*(?:[-•▪●◦*]|\d{1,2}[.)]|[a-z][.)])\s+")
_SENTENCE_END = re.compile(r"(?<=[.!?])[\"')\]]?\s+(?=[A-Z0-9\"'(])")
_WORD = re.compile(r"[A-Za-z][A-Za-z0-9'-]*")

# Suffixes removed by the stemmer, longest first ("normalization" -> "normal", "indexing" -> "index")
_SUFFIXES = ("izations", "ization", "isation", "ations", "ation", "ements", "ement", "ments", "ment",
             "nesses", "ness", "ings", "ing", "edly", "ed", "ly")
CHUNK_WORDS = 90  # a chunk closes once it reaches this many words
CHUNK_MAX_WORDS = 140


def stem(word: str) -> str:
    """A light suffix-stripping stemmer, so "normalization" also finds "normal forms"."""
    if word.endswith("ie") and len(word) > 4:
        return word[:-2] + "y"  # "dependencie" (from "dependencies") -> "dependency"
    if word.endswith(("xe", "che", "she", "sse")) and len(word) > 4:
        return word[:-1]  # "indexe" (from "indexes") -> "index"
    for suffix in _SUFFIXES:
        if word.endswith(suffix) and len(word) - len(suffix) >= 4:
            word = word[: -len(suffix)]
            if word[-1] == word[-2] and word[-1] not in "lsz":
                word = word[:-1]  # "mapping" -> "mapp" -> "map"
            return word
    return word


def tokenize(text: str) -> list[str]:
    """Lower-case words without stop words, plurals folded and suffixes stemmed."""
    return [stem(w) for w in _words(text)]


@dataclass
class Sentence:
    text: str
    page: int  # slide or page number
    good: bool  # usable in a summary (not a heading, page number or fragment)


@dataclass
class Chunk:
    page: int
    text: str
    first: int  # index of its first sentence
    last: int  # index after its last sentence


def _blocks(text: str) -> list[str]:
    """Join a page's wrapped lines into paragraphs; bullets and headings stay separate."""
    blocks: list[str] = []
    current: list[str] = []

    def close():
        if current:
            blocks.append(" ".join(current))
            current.clear()

    lines = [ln.strip() for ln in text.splitlines()]
    for i, line in enumerate(lines):
        if not line:
            close()
            continue
        if _BULLET.match(line):
            close()
            line = _BULLET.sub("", line)
        if current and current[-1].endswith("-") and line[:1].islower():
            current[-1] = current[-1][:-1] + line  # "trans-" + "action"
            continue
        current.append(line)
        nxt = lines[i + 1] if i + 1 < len(lines) else ""
        is_heading = len(line.split()) <= 8 and not line.endswith((".", ",", ";", ":")) and nxt[:1].isupper()
        if is_heading or line.endswith(":"):
            close()
    close()
    return blocks


def is_good(sentence: str) -> bool:
    words = sentence.split()
    if not 5 <= len(words) <= 80:
        return False
    letters = sum(ch.isalpha() for ch in sentence)
    if letters < 0.55 * len(sentence.replace(" ", "")):
        return False  # tables, formulas, page furniture
    if sentence.isupper():
        return False
    return sentence[-1] in ".!?)\"'" or len(words) >= 8


def split_sentences(units: list[dict]) -> list[Sentence]:
    out: list[Sentence] = []
    for unit in units:
        for block in _blocks(unit.get("text") or ""):
            block = re.sub(r"\s+", " ", block).strip()
            for part in _SENTENCE_END.split(block):
                part = part.strip()
                if part:
                    out.append(Sentence(part, int(unit["number"]), is_good(part)))
    return out


def make_chunks(sentences: list[Sentence], titles: dict[int, str] | None = None) -> list[Chunk]:
    """Group consecutive sentences of the same page into chunks of about CHUNK_WORDS words."""
    titles = titles or {}
    chunks: list[Chunk] = []
    start = 0
    words = 0
    for i, s in enumerate(sentences):
        n = len(s.text.split())
        page_changed = i > start and s.page != sentences[start].page
        if i > start and (page_changed or words >= CHUNK_WORDS or words + n > CHUNK_MAX_WORDS):
            chunks.append(_chunk(sentences, start, i, titles))
            start, words = i, 0
        words += n
    if start < len(sentences):
        chunks.append(_chunk(sentences, start, len(sentences), titles))
    return [c for c in chunks if len(c.text.split()) >= 5]


def _chunk(sentences: list[Sentence], first: int, last: int, titles: dict[int, str]) -> Chunk:
    page = sentences[first].page
    text = " ".join(s.text for s in sentences[first:last])
    title = titles.get(page, "")
    if title and title not in text:
        text = f"{title}. {text}"  # slide titles help retrieval
    return Chunk(page, text, first, last)


def surface_forms(texts: list[str]) -> dict[str, str]:
    """Map each token to the way it is most often written ('dependencie' -> 'dependencies')."""
    seen: dict[str, Counter] = defaultdict(Counter)
    for text in texts:
        for raw in _WORD.findall(text):
            toks = tokenize(raw)
            if len(toks) == 1:
                seen[toks[0]][raw.lower().strip("'-")] += 1
    return {tok: forms.most_common(1)[0][0] for tok, forms in seen.items()}


__all__ = ["Chunk", "Sentence", "make_chunks", "split_sentences", "surface_forms", "tokenize", "is_good"]
