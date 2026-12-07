"""Turn a sentence or chunk into one vector from the trained word vectors.

SIF ("smooth inverse frequency", Arora et al., 2017): a weighted average of the word vectors in
which common words count less (weight a / (a + p(word))), then the direction shared by all
sentences (mostly grammar, not meaning) is removed. Simple, and strong for short texts.
"""
import numpy as np

from .text import tokenize
from .word2vec import Word2Vec


class SentenceEncoder:
    def __init__(self, words: list[str], vectors: np.ndarray, counts: np.ndarray, a: float = 1e-3,
                 common: np.ndarray | None = None):
        self.index = {w: i for i, w in enumerate(words)}
        self.vectors = vectors.astype(np.float32)
        p = counts / max(1, counts.sum())
        self.weights = (a / (a + p)).astype(np.float32)
        self.common = common  # the shared direction, removed from every vector

    @classmethod
    def from_model(cls, model: Word2Vec) -> "SentenceEncoder":
        return cls(model.words, model.vectors, model.counts)

    def _raw(self, texts: list[str]) -> np.ndarray:
        out = np.zeros((len(texts), self.vectors.shape[1]), dtype=np.float32)
        for row, text in enumerate(texts):
            ids = [self.index[t] for t in tokenize(text) if t in self.index]
            if ids:
                w = self.weights[ids]
                out[row] = (w[:, None] * self.vectors[ids]).sum(axis=0) / w.sum()
        return out

    def fit(self, texts: list[str]) -> "SentenceEncoder":
        """Find the shared direction from the document's own chunks."""
        raw = self._raw(texts)
        raw = raw[np.linalg.norm(raw, axis=1) > 0]
        if len(raw) >= 2:
            _, _, vt = np.linalg.svd(raw, full_matrices=False)
            self.common = vt[0].astype(np.float32)
        return self

    def encode(self, texts: list[str]) -> np.ndarray:
        """Unit-length vectors, one row per text (all zeros if no word is known)."""
        raw = self._raw(texts)
        if self.common is not None:
            raw -= np.outer(raw @ self.common, self.common)
        norms = np.linalg.norm(raw, axis=1, keepdims=True)
        return np.where(norms > 1e-9, raw / np.maximum(norms, 1e-9), 0).astype(np.float32)
