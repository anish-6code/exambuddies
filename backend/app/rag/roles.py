"""What job each sentence does: a definition, an example, a reason, a step, a comparison...

Two layers, both ours:
1. Rules: high-precision patterns ("for example", "X is defined as", "is in ... form when").
2. A classifier trained on the document itself (weak supervision): the sentences the rules
   label become training data for a softmax regression over the sentence vectors, which then
   labels sentences the rules missed, e.g. an example that never says "for example".
"""
import re
from dataclasses import dataclass, field

import numpy as np

ROLES = ["definition", "type", "example", "comparison", "purpose", "problem", "process"]

_PRONOUN_START = re.compile(r"^(?:it|this|these|those|they|there|here|each|every|when|if|without|before|after|"
                            r"such|both|all|some|one|we|you|he|she)\b", re.I)
_DEFINITION = re.compile(
    r"^(?:(?:an?|the)\s+)?(?P<term>[A-Za-z0-9][\w+/'\- ]{0,48}?(?:\s\([A-Za-z0-9+\-/ ]{1,15}\))?)\s+"
    r"(?P<verb>is defined as|is called|is known as|refers to|means|happens when|occurs when|"
    r"is an?|is the|are the|are|is)\s+(?P<rest>.+)$", re.I)
_APPOSITIVE = re.compile(r"^((?:an?|the)\s+)?([\w\- ]{3,40}?),\s+or\s+([\w\- ]{2,20}?),\s+", re.I)
# Words that show the "term" is really the start of a clause ("Cardinality states whether...")
_VERBISH = set("""states describes uses has have makes stores keeps returns sits draws combines maps holds takes
gives shows lets allows needs works runs reads writes finds""".split())
_TYPE_ITEM = re.compile(
    r"\bis in (?P<name>[\w\- ]{3,40}?)(?:\s\((?P<abbr>[A-Za-z0-9+\-]{1,10})\))?\s+when\s+(?P<cond>.+)$", re.I)

_RULES = [
    ("type", re.compile(r"\b(?:types? of|kinds? of|categories of|classified|there are (?:two|three|four|five|several)|"
                        r"is in [\w\- ]+ form(?: \([^)]*\))? when|levels? of)\b", re.I)),
    ("example", re.compile(r"\b(?:for example|for instance|e\.g\.|classic example|is an example|consider|suppose|"
                           r"imagine)\b", re.I)),
    ("comparison", re.compile(r"\b(?:whereas|unlike|in contrast|compared (?:to|with)|stronger than|weaker than|"
                              r"differs? from|on the other hand|better than|faster than|slower than)\b", re.I)),
    ("purpose", re.compile(r"\b(?:so that|in order to|to (?:reduce|avoid|prevent|improve|ensure|speed|allow|enable|"
                           r"remove|protect)|because|the (?:goal|purpose|aim) of|(?:is|are) used to|solves?|"
                           r"guarantees?)\b", re.I)),
    ("problem", re.compile(r"\b(?:problems?|anomal\w*|issues?|fails?|failures?|cannot|can't|lost|inconsistent|"
                           r"redundan\w*|conflicts?|errors?|crash\w*)\b", re.I)),
    ("process", re.compile(r"\b(?:first|then|next|finally|steps?|works by|is done by|phases?|acquires?|releases?|"
                           r"splits?|splitting|combines?|maps?|stores?|keeps?)\b", re.I)),
]


def definition(sentence: str) -> tuple[str, str] | None:
    """'A foreign key is an attribute that refers to...' -> ('Foreign key', 'an attribute that refers to...')."""
    text = sentence.strip().rstrip(".")
    m = _TYPE_ITEM.search(text)
    if m:
        name = m.group("name").strip()
        term = f"{m.group('abbr')} ({name})" if m.group("abbr") else name
        return term[0].upper() + term[1:], "when " + m.group("cond").strip()
    if _PRONOUN_START.match(text):
        return None
    text = _APPOSITIVE.sub(r"\1\2 (\3) ", text)  # "A DB system, or DBMS, is" -> "A DB system (DBMS) is"
    m = _DEFINITION.match(text)
    if not m:
        return None
    term = m.group("term").strip()
    words = term.lower().split()
    if (len(words) > 5 or term.lower() in {"data", "a", "the"} or not re.search(r"[A-Za-z]", term)
            or _VERBISH & set(words)):
        return None
    verb = m.group("verb").lower()
    rest = m.group("rest").strip()
    if verb in {"is a", "is an", "is the", "are the"}:
        rest = verb.split(" ", 1)[1] + " " + rest
    elif verb in {"means", "refers to"}:
        rest = re.sub(r"^that\s+", "", rest)  # "Durability means that once..." -> "once..."
    elif verb in {"happens when", "occurs when"}:
        rest = verb + " " + rest
    elif verb in {"is", "are"}:
        # "X is stored..." is not a definition; "X is fast..." is not either. Keep noun-phrase meanings only.
        first = rest.split()[0].lower() if rest.split() else ""
        if not re.match(r"^(?:an?|the|one|any|some|a set|software|data|process)\b", rest, re.I) and first not in {
                "any", "every", "one"}:
            return None
    return term[0].upper() + term[1:], rest


def rule_role(sentence: str) -> str | None:
    for role, pattern in _RULES[:1]:
        if pattern.search(sentence):
            return role
    if definition(sentence):
        return "definition"
    for role, pattern in _RULES[1:]:
        if pattern.search(sentence):
            return role
    return None


@dataclass
class RoleModel:
    """Softmax regression over sentence vectors, trained on the rule-labelled sentences."""
    classes: list[str] = field(default_factory=list)
    weights: np.ndarray | None = None
    trained_on: int = 0
    accuracy: float | None = None  # 5-fold cross-validated, when there is enough data

    @staticmethod
    def _fit(x: np.ndarray, y: np.ndarray, k: int, iters: int = 400, lr: float = 0.5, l2: float = 1e-3) -> np.ndarray:
        x = np.hstack([x, np.ones((len(x), 1), dtype=np.float32)])  # bias
        w = np.zeros((x.shape[1], k))
        counts = np.bincount(y, minlength=k)
        sample_w = (len(y) / (k * np.maximum(counts, 1)))[y]  # balance rare roles
        onehot = np.eye(k)[y]
        for _ in range(iters):
            z = x @ w
            z -= z.max(axis=1, keepdims=True)
            p = np.exp(z)
            p /= p.sum(axis=1, keepdims=True)
            grad = x.T @ ((p - onehot) * sample_w[:, None]) / len(y) + l2 * w
            w -= lr * grad
        return w

    @staticmethod
    def _probs(w: np.ndarray, x: np.ndarray) -> np.ndarray:
        z = np.hstack([x, np.ones((len(x), 1), dtype=np.float32)]) @ w
        z -= z.max(axis=1, keepdims=True)
        p = np.exp(z)
        return p / p.sum(axis=1, keepdims=True)

    @classmethod
    def train(cls, vectors: np.ndarray, labels: list[str | None], seed: int = 0) -> "RoleModel":
        rows = [i for i, lab in enumerate(labels) if lab and np.any(vectors[i])]
        classes = sorted({labels[i] for i in rows})
        keep = [c for c in classes if sum(labels[i] == c for i in rows) >= 3]
        rows = [i for i in rows if labels[i] in keep]
        if len(keep) < 2:
            return cls()
        y = np.array([keep.index(labels[i]) for i in rows])
        x = vectors[rows]
        model = cls(keep, cls._fit(x, y, len(keep)), len(rows))
        if len(rows) >= 25:  # cross-validate: how often it agrees with the rules on sentences it didn't see
            order = np.random.default_rng(seed).permutation(len(rows))
            right = 0
            for fold in np.array_split(order, 5):
                train = np.setdiff1d(order, fold)
                w = cls._fit(x[train], y[train], len(keep))
                right += int((cls._probs(w, x[fold]).argmax(axis=1) == y[fold]).sum())
            model.accuracy = round(right / len(rows), 3)
        return model

    def predict(self, vectors: np.ndarray, threshold: float = 0.6) -> list[tuple[str | None, float]]:
        if self.weights is None or not len(vectors):
            return [(None, 0.0)] * len(vectors)
        p = self._probs(self.weights, vectors)
        best = p.argmax(axis=1)
        return [(self.classes[b] if p[i, b] >= threshold and np.any(vectors[i]) else None, float(p[i, b]))
                for i, b in enumerate(best)]
