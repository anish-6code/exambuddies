"""Word2vec (skip-gram with negative sampling), trained from scratch with NumPy.

A shallow neural network with one hidden layer: for each word in the text it learns to tell the
words that really appear near it (its context) from randomly drawn "negative" words. After
training, words used in similar contexts ("normalization", "1nf", "redundancy") end up with
similar vectors. Reference: Mikolov et al., 2013, "Distributed Representations of Words and
Phrases and their Compositionality".
"""
import math
import time
from collections import Counter
from dataclasses import dataclass, field

import numpy as np

TARGET_PAIRS = 800_000  # training examples to aim for across all epochs
MIN_EPOCHS, MAX_EPOCHS = 3, 400


@dataclass
class TrainingReport:
    tokens: int = 0
    vocab: int = 0
    dims: int = 0
    window: int = 0
    negative: int = 0
    epochs: int = 0
    pairs: int = 0
    seconds: float = 0.0
    loss: list[float] = field(default_factory=list)  # mean loss per epoch, should go down


def _scatter_add(target: np.ndarray, rows: np.ndarray, values: np.ndarray) -> None:
    """target[rows] += values, adding up repeated rows (a much faster np.add.at)."""
    order = np.argsort(rows, kind="stable")
    rows = rows[order]
    starts = np.flatnonzero(np.r_[True, rows[1:] != rows[:-1]])
    target[rows[starts]] += np.add.reduceat(values[order], starts, axis=0)


def _sigmoid(x: np.ndarray) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-np.clip(x, -30, 30)))


class Word2Vec:
    def __init__(self, dims: int = 64, window: int = 5, negative: int = 5, min_count: int = 2,
                 lr: float = 0.025, batch: int = 1024, sample: float = 1e-3, seed: int = 0):
        self.dims, self.window, self.negative, self.min_count = dims, window, negative, min_count
        self.lr, self.batch, self.sample, self.seed = lr, batch, sample, seed
        self.words: list[str] = []
        self.index: dict[str, int] = {}
        self.counts = np.zeros(0, dtype=np.int64)
        self.vectors = np.zeros((0, dims), dtype=np.float32)
        self.report = TrainingReport()

    # ---------- training ----------

    def fit(self, sentences: list[list[str]], epochs: int | None = None) -> "Word2Vec":
        started = time.perf_counter()
        rng = np.random.default_rng(self.seed)
        freq = Counter(w for s in sentences for w in s)
        # Short documents keep every word: there is too little text to drop the rare ones.
        min_count = self.min_count if sum(freq.values()) >= 20_000 else 1
        self.words = [w for w, c in sorted(freq.items(), key=lambda kv: (-kv[1], kv[0])) if c >= min_count]
        self.index = {w: i for i, w in enumerate(self.words)}
        self.counts = np.array([freq[w] for w in self.words], dtype=np.int64)
        vocab, dims = len(self.words), self.dims

        ids = [np.array([self.index[w] for w in s if w in self.index], dtype=np.int64) for s in sentences]
        ids = [s for s in ids if len(s) > 1]
        total = int(self.counts.sum())
        self.report = TrainingReport(tokens=total, vocab=vocab, dims=dims, window=self.window,
                                     negative=self.negative)
        if vocab < 2 or not ids:
            self.vectors = np.zeros((vocab, dims), dtype=np.float32)
            return self

        # Input vectors start small and random, output vectors at zero (as in the original C code).
        w_in = ((rng.random((vocab, dims)) - 0.5) / dims).astype(np.float32)
        w_out = np.zeros((vocab, dims), dtype=np.float32)

        # Frequent words are skipped some of the time so rare, informative words get more updates.
        # (In a short document every word is "frequent", so the threshold grows with 1/length.)
        sample = max(self.sample, 10 / total)
        f = self.counts / total
        keep = np.minimum(1.0, (np.sqrt(f / sample) + 1) * sample / f)
        # Negatives are drawn in proportion to count^0.75.
        noise = self.counts.astype(np.float64) ** 0.75
        noise_cdf = np.cumsum(noise / noise.sum())

        flat = np.concatenate(ids)
        sent_of = np.concatenate([np.full(len(s), i) for i, s in enumerate(ids)])
        per_epoch = len(flat) * self.window  # rough number of pairs per epoch
        if epochs is None:
            epochs = int(np.clip(math.ceil(TARGET_PAIRS / max(per_epoch, 1)), MIN_EPOCHS, MAX_EPOCHS))
        total_steps = None
        step = 0
        for epoch in range(epochs):
            centers, contexts = self._pairs(flat, sent_of, keep, rng)
            order = rng.permutation(len(centers))
            centers, contexts = centers[order], contexts[order]
            steps = math.ceil(len(centers) / self.batch)
            if total_steps is None:
                total_steps = max(1, steps * epochs)
            losses = []
            for b in range(steps):
                lr = max(self.lr * 1e-4, self.lr * (1 - step / total_steps))  # linear decay
                c = centers[b * self.batch:(b + 1) * self.batch]
                o = contexts[b * self.batch:(b + 1) * self.batch]
                neg = np.searchsorted(noise_cdf, rng.random((len(c), self.negative)))
                neg = np.minimum(neg, vocab - 1)
                losses.append(self._step(w_in, w_out, c, o, neg, lr))
                step += 1
            self.report.pairs += len(centers)
            self.report.loss.append(round(float(np.mean(losses)), 4) if losses else 0.0)
        self.report.epochs = epochs
        self.vectors = w_in
        self.report.seconds = round(time.perf_counter() - started, 2)
        return self

    def _pairs(self, flat: np.ndarray, sent_of: np.ndarray, keep: np.ndarray, rng) -> tuple[np.ndarray, np.ndarray]:
        """(center, context) word pairs within a window, in the same sentence, after subsampling."""
        kept = rng.random(len(flat)) < keep[flat]
        words, sents = flat[kept], sent_of[kept]
        centers, contexts = [], []
        for d in range(1, self.window + 1):
            if d >= len(words):
                break
            same = sents[:-d] == sents[d:]
            # A shrinking window: nearer words are used more often (probability (window-d+1)/window).
            near = rng.random(len(same)) < (self.window - d + 1) / self.window
            m = same & near
            a, b = words[:-d][m], words[d:][m]
            centers += [a, b]
            contexts += [b, a]
        if not centers:
            return np.zeros(0, dtype=np.int64), np.zeros(0, dtype=np.int64)
        return np.concatenate(centers), np.concatenate(contexts)

    @staticmethod
    def _step(w_in, w_out, c, o, neg, lr) -> float:
        """One mini-batch of stochastic gradient descent on the negative-sampling loss."""
        v = w_in[c]  # (B, d) hidden layer = the center word's input vector
        u_pos = w_out[o]  # (B, d)
        u_neg = w_out[neg]  # (B, k, d)
        s_pos = _sigmoid(np.einsum("bd,bd->b", v, u_pos))
        s_neg = _sigmoid(np.einsum("bd,bkd->bk", v, u_neg))
        loss = -np.log(s_pos + 1e-7) - np.log(1 - s_neg + 1e-7).sum(axis=1)

        g_pos = (s_pos - 1)[:, None]  # d loss / d score for the true context
        g_neg = s_neg[:, :, None]  # ... and for each negative
        grad_v = g_pos * u_pos + (g_neg * u_neg).sum(axis=1)
        _scatter_add(w_in, c, -lr * grad_v)
        _scatter_add(w_out, np.concatenate([o, neg.ravel()]),
                     np.concatenate([-lr * g_pos * v, (-lr * g_neg * v[:, None, :]).reshape(-1, v.shape[1])]))
        return float(loss.mean())

    # ---------- using the vectors ----------

    def unit_vectors(self) -> np.ndarray:
        norms = np.linalg.norm(self.vectors, axis=1, keepdims=True)
        return self.vectors / np.maximum(norms, 1e-9)

    def most_similar(self, word: str, n: int = 8) -> list[tuple[str, float]]:
        i = self.index.get(word)
        if i is None:
            return []
        unit = self.unit_vectors()
        sims = unit @ unit[i]
        sims[i] = -np.inf
        best = np.argsort(-sims)[:n]
        return [(self.words[j], round(float(sims[j]), 3)) for j in best if np.isfinite(sims[j])]
