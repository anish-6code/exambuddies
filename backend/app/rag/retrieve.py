"""Hybrid retrieval: meaning (vector search) + exact words (BM25), merged by reciprocal rank fusion.

Vectors find passages that talk about the same idea in other words; BM25 catches exact terms
such as "3NF" that a small model may not have learned well. RRF (Cormack et al., 2009) merges the
two ranked lists without having to compare their very different scores.
"""
from dataclasses import dataclass

import numpy as np

from .engine import DocIndex

RRF_K = 60


@dataclass
class Hit:
    chunk: int
    score: float  # fused, 0..1
    dense: float  # cosine similarity of meaning, -1..1
    lexical: float  # BM25 keyword score, 0..
    dense_rank: int | None
    lexical_rank: int | None


def hybrid_search(index: DocIndex, query: str, k: int = 8) -> list[Hit]:
    pool = max(3 * k, 30)
    qv = index.encoder.encode([query])[0]
    dense = index.store.search(qv, pool)
    lexical_scores = np.array(index.bm25.scores(query))
    order = np.argsort(-lexical_scores)[:pool]
    lexical = [(int(i), float(lexical_scores[i])) for i in order if lexical_scores[i] > 0]

    fused: dict[int, float] = {}
    d_rank = {c: r for r, (c, _) in enumerate(dense)}
    l_rank = {c: r for r, (c, _) in enumerate(lexical)}
    for ranks in (d_rank, l_rank):
        for c, r in ranks.items():
            fused[c] = fused.get(c, 0.0) + 1.0 / (RRF_K + r + 1)
    if not lexical:
        # No query word appears in the document: only trust vectors that are clearly close.
        fused = {c: s for c, s in fused.items() if dict(dense).get(c, 0) >= 0.35}
    best = sorted(fused.items(), key=lambda kv: -kv[1])[:k]
    top = 2.0 / (RRF_K + 1)  # first place in both lists
    dense_score = dict(dense)
    return [
        Hit(c, round(s / top, 3), round(float(dense_score.get(c, float(index.store.vectors[c] @ qv))), 3),
            round(float(lexical_scores[c]), 3), d_rank.get(c), l_rank.get(c))
        for c, s in best
    ]
