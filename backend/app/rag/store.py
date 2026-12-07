"""A small vector database: stores unit vectors and finds the nearest ones to a query.

Up to IVF_MIN vectors it compares the query with every vector (exact search). Above that it
builds an IVF index ("inverted file", the idea behind FAISS's IndexIVFFlat): k-means splits the
vectors into clusters, and a search only scans the clusters whose centres are nearest the query.
"""
import math
from pathlib import Path

import numpy as np

IVF_MIN = 512


def kmeans(x: np.ndarray, k: int, iters: int = 30, seed: int = 0) -> tuple[np.ndarray, np.ndarray]:
    """Spherical k-means with k-means++ starting centres. Returns (centres, label of each row)."""
    rng = np.random.default_rng(seed)
    n = len(x)
    k = max(1, min(k, n))
    centres = np.empty((k, x.shape[1]), dtype=np.float32)
    centres[0] = x[rng.integers(n)]
    dist = 1 - x @ centres[0]
    for j in range(1, k):  # k-means++: pick far-away points as new centres
        p = np.maximum(dist, 0) ** 2
        idx = rng.choice(n, p=p / p.sum()) if p.sum() > 0 else rng.integers(n)
        centres[j] = x[idx]
        dist = np.minimum(dist, 1 - x @ centres[j])
    labels = np.zeros(n, dtype=np.int64)
    for it in range(iters):
        new = np.argmax(x @ centres.T, axis=1)
        if it and np.array_equal(new, labels):
            break
        labels = new
        for j in range(k):
            members = x[labels == j]
            if len(members):
                c = members.sum(axis=0)
                centres[j] = c / max(np.linalg.norm(c), 1e-9)
            else:  # an empty cluster restarts on a random point
                centres[j] = x[rng.integers(n)]
    return centres, labels


class VectorStore:
    def __init__(self, vectors: np.ndarray, centres: np.ndarray | None = None, labels: np.ndarray | None = None):
        self.vectors = vectors.astype(np.float32)
        self.centres = centres
        self.labels = labels
        self.lists: list[np.ndarray] = []
        if centres is not None and labels is not None:
            self.lists = [np.where(labels == j)[0] for j in range(len(centres))]

    @classmethod
    def build(cls, vectors: np.ndarray) -> "VectorStore":
        if len(vectors) < IVF_MIN:
            return cls(vectors)
        centres, labels = kmeans(vectors, int(math.sqrt(len(vectors))))
        return cls(vectors, centres, labels)

    @property
    def kind(self) -> str:
        return f"IVF ({len(self.lists)} clusters)" if self.lists else "exact (flat)"

    def __len__(self) -> int:
        return len(self.vectors)

    def search(self, query: np.ndarray, k: int = 10, nprobe: int | None = None) -> list[tuple[int, float]]:
        """The k nearest vectors as (row, cosine similarity), best first."""
        if not len(self.vectors) or not np.any(query):
            return []
        if self.lists:
            nprobe = nprobe or max(2, math.ceil(len(self.lists) * 0.2))
            near = np.argsort(-(self.centres @ query))[:nprobe]
            rows = np.concatenate([self.lists[j] for j in near])
        else:
            rows = np.arange(len(self.vectors))
        scores = self.vectors[rows] @ query
        k = min(k, len(rows))
        top = np.argpartition(-scores, k - 1)[:k]
        top = top[np.argsort(-scores[top])]
        return [(int(rows[i]), float(scores[i])) for i in top]

    def arrays(self) -> dict[str, np.ndarray]:
        out = {"vectors": self.vectors}
        if self.lists:
            out["centres"] = self.centres
            out["labels"] = self.labels
        return out

    @classmethod
    def from_arrays(cls, data) -> "VectorStore":
        return cls(data["vectors"], data.get("centres"), data.get("labels"))

    def save(self, path: Path) -> None:
        np.savez(path, **self.arrays())

    @classmethod
    def load(cls, path: Path) -> "VectorStore":
        with np.load(path) as data:
            return cls.from_arrays({k: data[k] for k in data.files})
