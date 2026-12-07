"""Keyword search over book pages (BM25), used when the index can't place a topic."""
import math
import re
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache

STOPWORDS = set("""a an and are as at be by for from has have in into is it its of on or that the
their this to was were which with what how why when where who will can its also than then there these
those using use used""".split())


def tokenize(text: str) -> list[str]:
    words = re.findall(r"[a-z0-9]+", text.lower())
    out = []
    for w in words:
        if len(w) < 2 or w in STOPWORDS:
            continue
        if len(w) > 3 and w.endswith("s") and not w.endswith(("ss", "us", "is")):
            w = w[:-1]  # crude plural folding: "dependencies" ~ "dependencie", "keys" ~ "key"
        out.append(w)
    return out


@dataclass
class Hit:
    start: int  # 1-based PDF page
    end: int
    score: float


class PageIndex:
    def __init__(self, pages: list[str], k1: float = 1.5, b: float = 0.75, tokenizer=tokenize):
        self.tokenize = tokenizer
        self.docs = [Counter(tokenizer(p)) for p in pages]
        self.lengths = [sum(d.values()) for d in self.docs]
        self.avg = (sum(self.lengths) / len(self.lengths)) if self.lengths else 0
        df: Counter = Counter()
        for d in self.docs:
            df.update(d.keys())
        n = len(self.docs)
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}
        self.k1, self.b = k1, b

    def scores(self, query: str) -> list[float]:
        terms = self.tokenize(query)
        out = []
        for d, length in zip(self.docs, self.lengths):
            s = 0.0
            for t in terms:
                tf = d.get(t, 0)
                if tf:
                    norm = tf + self.k1 * (1 - self.b + self.b * length / (self.avg or 1))
                    s += self.idf[t] * tf * (self.k1 + 1) / norm
            out.append(s)
        return out

    def best_window(self, query: str, max_pages: int = 6, skip: int = 0) -> Hit | None:
        """The best-scoring page, widened to nearby pages that also score well."""
        scores = self.scores(query)
        for i in range(min(skip, len(scores))):
            scores[i] = 0.0  # ignore title/contents pages
        if not scores or max(scores) <= 0:
            return None
        best = max(range(len(scores)), key=scores.__getitem__)
        cutoff = scores[best] * 0.5
        start = end = best
        while end - start + 1 < max_pages:
            grew = False
            if end + 1 < len(scores) and scores[end + 1] >= cutoff:
                end += 1
                grew = True
            if end - start + 1 < max_pages and start - 1 >= skip and scores[start - 1] >= cutoff:
                start -= 1
                grew = True
            if not grew:
                break
        return Hit(start + 1, end + 1, scores[best])


@lru_cache(maxsize=8)
def index_for(file_hash: str, pages: tuple[str, ...]) -> PageIndex:
    """One index per book, kept in memory for repeat searches."""
    return PageIndex(list(pages))
