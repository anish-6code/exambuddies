"""Extractive RAG summary: retrieve passages, then pick the sentences that best cover them.

Each candidate sentence gets a score from three signals:
- relevance:  how close its vector is to the topic, and how many topic words it contains
- centrality: TextRank (PageRank over a sentence-similarity graph), so sentences that many
              other sentences agree with rank higher (Mihalcea & Tarau, 2004)
- retrieval:  how well its passage ranked in the hybrid search
Sentences are then chosen with MMR (maximal marginal relevance, Carbonell & Goldstein, 1998),
which trades score against repeating what is already chosen, until the word budget is used.
Every sentence keeps its page number, so the summary cites where each point came from.
"""
import math
import re
import time
from collections import Counter
from dataclasses import dataclass, field

import numpy as np

from .engine import DocIndex
from .retrieve import Hit, hybrid_search
from .text import tokenize

MMR_LAMBDA = 0.7
MIN_SCORE = 0.3  # stop adding sentences once the best one left scores below this share of the top
FILLER = set("""should must may might could would also each every many much more most other others such only
one two three four first second new well like make made makes using given called means mean happen happens
way ways part parts example examples case cases different same several various within without between both
because however therefore thus whether while although very just still even""".split())
DUPLICATE = 0.9  # cosine above which two sentences say the same thing


class NoMatch(Exception):
    pass


@dataclass
class RagSummary:
    title: str
    content: str  # Markdown
    word_count: int
    key_terms: list[str]
    sources: list[dict]
    stats: dict = field(default_factory=dict)


def _minmax(x: np.ndarray) -> np.ndarray:
    if not len(x):
        return x
    lo, hi = float(x.min()), float(x.max())
    return np.zeros_like(x) if hi - lo < 1e-9 else (x - lo) / (hi - lo)


def textrank(vectors: np.ndarray, damping: float = 0.85, iters: int = 60) -> np.ndarray:
    n = len(vectors)
    if n == 0:
        return np.zeros(0)
    sim = np.clip(vectors @ vectors.T, 0, None)
    np.fill_diagonal(sim, 0)
    rows = sim.sum(axis=1, keepdims=True)
    trans = np.where(rows > 0, sim / np.maximum(rows, 1e-9), 1.0 / n)
    rank = np.full(n, 1.0 / n)
    for _ in range(iters):
        new = (1 - damping) / n + damping * trans.T @ rank
        if np.abs(new - rank).sum() < 1e-8:
            break
        rank = new
    return rank


def _defines(sentence: str, terms: set[str]) -> bool:
    """'Normalization is ...', 'A transaction refers to ...': definitions are worth a boost."""
    m = re.match(r"^(?:an?\s+|the\s+)?([\w\s()-]{2,60}?)\s+(?:is|are|refers to|means|is defined as)\s", sentence, re.I)
    return bool(m and terms & set(tokenize(m.group(1))))


def _select(index: DocIndex, cands: list[int], scores: np.ndarray, budget: int) -> list[int]:
    """MMR: highest score first, penalised by similarity to what is already chosen."""
    vecs = index.sentence_vectors[cands]
    chosen: list[int] = []
    used = 0
    max_sim = np.zeros(len(cands))
    alive = np.ones(len(cands), dtype=bool)
    floor = MIN_SCORE * float(scores.max()) if len(scores) else 0.0
    while alive.any() and used < budget:
        mmr = np.where(alive, MMR_LAMBDA * scores - (1 - MMR_LAMBDA) * max_sim, -np.inf)
        j = int(np.argmax(mmr))
        alive[j] = False
        if chosen and scores[j] < floor:
            break  # what is left is off the topic: a shorter summary is better
        if chosen and max_sim[j] > DUPLICATE:
            continue
        n = len(index.sentences[cands[j]].text.split())
        if chosen and used + n > budget * 1.15:
            continue  # too long for what is left: try a shorter one
        chosen.append(cands[j])
        used += n
        max_sim = np.maximum(max_sim, vecs @ vecs[j])
    return chosen


def _score(index: DocIndex, cands: list[int], target: np.ndarray, terms: set[str],
           prior: dict[int, float]) -> np.ndarray:
    vecs = index.sentence_vectors[cands]
    meaning = _minmax(vecs @ target) if np.any(target) else np.zeros(len(cands))
    lexical = np.array([len(terms & set(tokenize(index.sentences[i].text))) / max(1, len(terms)) for i in cands])
    central = _minmax(textrank(vecs))
    retrieval = np.array([prior.get(int(index.chunk_of[i]), 0.0) for i in cands])
    defines = np.array([0.15 if _defines(index.sentences[i].text, terms) else 0.0 for i in cands])
    return 0.3 * meaning + 0.2 * lexical + 0.3 * central + 0.2 * retrieval + defines


def _on_topic(index: DocIndex, cands: list[int], hits: list[Hit], target: np.ndarray,
              terms: set[str]) -> list[int]:
    """Keep sentences that mention the topic, are close to it in meaning, or sit in the passages
    around the best match (which explain the topic even without naming it)."""
    top = hits[0].score if hits else 0.0
    best_pages = {index.chunks[h.chunk].page for h in hits if h.score >= 0.75 * top}
    keep = []
    for i in cands:
        s = index.sentences[i]
        if terms & set(tokenize(s.text)) or s.page in best_pages:
            keep.append(i)
        elif np.any(target) and float(index.sentence_vectors[i] @ target) >= 0.45:
            keep.append(i)
    return keep


def _key_terms(index: DocIndex, chunk_ids: list[int], n: int = 8) -> list[str]:
    tf: Counter = Counter()
    for c in chunk_ids:
        tf.update(t for t in tokenize(index.chunks[c].text)
                  if (len(t) > 3 or any(ch.isdigit() for ch in t)) and not t.isdigit() and index.show(t) not in FILLER and t not in FILLER)
    ranked = sorted(tf, key=lambda t: -(1 + math.log(tf[t])) * index.bm25.idf.get(t, 0))
    return [index.show(t) for t in ranked[:n]]


def _cite(index: DocIndex, pages: list[int]) -> str:
    pages = sorted(set(pages))
    short = "p." if index.label == "Page" else "slide"
    if len(pages) == 1:
        return f"{short} {pages[0]}"
    plural = "pp." if index.label == "Page" else "slides"
    if pages == list(range(pages[0], pages[-1] + 1)):
        return f"{plural} {pages[0]}–{pages[-1]}"
    return f"{plural} {', '.join(map(str, pages))}"


def _write(index: DocIndex, groups: list[tuple[str, list[int]]], style: str) -> str:
    lines: list[str] = []
    for heading, sents in groups:
        if not sents:
            continue
        if heading:
            lines += [f"### {heading}", ""]
        if style == "bullets":
            lines += [f"- {index.sentences[i].text} *({_cite(index, [index.sentences[i].page])})*" for i in sents]
        else:
            para: list[int] = []
            for i in sents + [-1]:
                if para and (i == -1 or len(para) == 4 or index.sentences[i].page - index.sentences[para[-1]].page > 1):
                    text = " ".join(index.sentences[j].text for j in para)
                    lines += [f"{text} *({_cite(index, [index.sentences[j].page for j in para])})*", ""]
                    para = []
                if i != -1:
                    para.append(i)
        lines.append("")
    return "\n".join(lines).strip()


def summarize(index: DocIndex, query: str | None, words: int = 250, style: str = "bullets",
              name: str = "") -> RagSummary:
    started = time.perf_counter()
    query = (query or "").strip()
    if query:
        k = int(np.clip(round(words / 30), 5, 25))
        hits = hybrid_search(index, query, k)
        if not hits:
            raise NoMatch(f"Nothing in this document matches “{query}”. Try another word for the topic.")
        groups_in = [("", hits, index.encoder.encode([query])[0], set(tokenize(query)), words)]
        title = query
    else:
        hits, groups_in = _whole_document(index, words)
        title = f"Summary of {name}" if name else "Summary"

    groups: list[tuple[str, list[int]]] = []
    for heading, group_hits, target, terms, budget in groups_in:
        prior = {h.chunk: h.score for h in group_hits}
        cands = [i for h in group_hits for i in range(index.chunks[h.chunk].first, index.chunks[h.chunk].last)
                 if index.sentences[i].good]
        if terms:
            cands = _on_topic(index, cands, group_hits, target, terms)
        if not cands:
            continue
        scores = _score(index, cands, target, terms, prior)
        chosen = sorted(_select(index, cands, scores, budget))  # back in reading order
        groups.append((heading, chosen))

    chosen_all = [i for _, g in groups for i in g]
    if not chosen_all:
        raise NoMatch("No complete sentences were found to summarize. The text may be mostly tables or headings.")
    content = _write(index, groups, style)
    hit_chunks = [h.chunk for h in hits]
    used_chunks = {int(index.chunk_of[i]) for i in chosen_all}
    key_terms = _key_terms(index, sorted(used_chunks))
    summary_text = " ".join(index.sentences[i].text for i in chosen_all)
    summary_words = len(summary_text.split())
    source_words = sum(len(index.chunks[c].text.split()) for c in hit_chunks)
    summary_tokens = set(tokenize(summary_text))
    covered = sum(1 for t in key_terms if set(tokenize(t)) <= summary_tokens)

    sources = [{
        "page": index.chunks[h.chunk].page,
        "preview": index.chunks[h.chunk].text[:280],
        "score": h.score, "dense": h.dense, "lexical": h.lexical,
        "dense_rank": h.dense_rank, "lexical_rank": h.lexical_rank,
        "used": h.chunk in used_chunks,
    } for h in hits]
    return RagSummary(
        title=title, content=content, word_count=summary_words, key_terms=key_terms, sources=sources,
        stats={
            "mode": "topic" if query else "whole document",
            "passages": len(hits),
            "sentences": len(chosen_all),
            "source_words": source_words,
            "compression": round(summary_words / max(1, source_words), 3),
            "key_term_coverage": round(covered / max(1, len(key_terms)), 2),
            "ms": round((time.perf_counter() - started) * 1000),
        },
    )


def _theme_vectors(index: DocIndex) -> np.ndarray:
    """Each passage as meaning (word vectors) + exact words (TF-IDF), for grouping into themes.

    TF-IDF keeps the grouping sound in short documents, where the word vectors have had little
    text to learn from; the vectors join passages that use different words for one idea.
    """
    tokens = [tokenize(c.text) for c in index.chunks]
    df = Counter(t for toks in tokens for t in set(toks))
    n = len(tokens)
    vocab = [t for t, f in df.most_common() if f >= 2 and f <= 0.5 * n and t not in FILLER][:2000]
    col = {t: j for j, t in enumerate(vocab)}
    tfidf = np.zeros((n, len(vocab)), dtype=np.float32)
    for r, toks in enumerate(tokens):
        for t, c in Counter(toks).items():
            if t in col:
                tfidf[r, col[t]] = (1 + math.log(c)) * math.log(n / df[t])
    norms = np.linalg.norm(tfidf, axis=1, keepdims=True)
    tfidf = tfidf / np.maximum(norms, 1e-9)
    both = np.hstack([index.store.vectors * math.sqrt(0.5), tfidf * math.sqrt(0.5)])
    return both / np.maximum(np.linalg.norm(both, axis=1, keepdims=True), 1e-9)


def _heading(index: DocIndex, members: list[int], central: int, used: set[str]) -> str:
    """A section's heading: the first real page heading in it, else its two key terms."""
    pages = sorted({index.chunks[c].page for c in members})
    for p in pages + [index.chunks[central].page]:
        h = index.headings.get(p)
        if h and h not in used:
            return h
    return " · ".join(_key_terms(index, members, 2)).capitalize()


def segment(rep: np.ndarray, pages: list[int], headed: set[int], parts: int) -> list[list[int]]:
    """Split the passages, in reading order, into `parts` sections where the subject changes.

    Like TextTiling (Hearst, 1997): compare each passage with the next one, and cut where they
    are least alike. A cut just before a page with its own heading is preferred.
    """
    n = len(rep)
    parts = max(1, min(parts, n))
    if parts == 1:
        return [list(range(n))]
    sims = np.einsum("ij,ij->i", rep[:-1], rep[1:])
    for i in range(n - 1):
        if pages[i + 1] != pages[i] and pages[i + 1] in headed:
            sims[i] -= 0.25
    min_len = max(1, n // (parts * 3))
    cuts: list[int] = []
    for i in np.argsort(sims):
        cut = int(i) + 1
        if cut < min_len or n - cut < min_len or any(abs(cut - c) < min_len for c in cuts):
            continue
        cuts.append(cut)
        if len(cuts) == parts - 1:
            break
    bounds = [0] + sorted(cuts) + [n]
    return [list(range(a, b)) for a, b in zip(bounds, bounds[1:])]


def _whole_document(index: DocIndex, words: int):
    """Split the document into sections where the subject changes and summarize each one,
    so the summary covers the whole document in its own order."""
    rep = _theme_vectors(index)
    m = int(np.clip(round(words / 60), 2, 10))
    sections = segment(rep, [c.page for c in index.chunks], set(index.headings), m)
    total = sum(len(s) for s in sections)
    hits_all: list[Hit] = []
    groups = []
    used: set[str] = set()
    for members in sections:
        centre = rep[members].sum(axis=0)
        centre /= max(float(np.linalg.norm(centre)), 1e-9)
        sims = rep[members] @ centre
        order = np.argsort(-sims)[:6]  # the passages most typical of this section
        group_hits = [Hit(members[o], round(float(sims[o]), 3), round(float(sims[o]), 3), 0.0, r, None)
                      for r, o in enumerate(order)]
        hits_all += group_hits
        target = index.store.vectors[members].sum(axis=0)
        target = target / max(float(np.linalg.norm(target)), 1e-9)
        heading = _heading(index, members, members[order[0]], used)
        used.add(heading)
        budget = max(25, round(words * len(members) / total))
        groups.append((heading, group_hits, target, set(), budget))
    return hits_all, groups
