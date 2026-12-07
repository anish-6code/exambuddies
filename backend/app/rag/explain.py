"""Explain a topic from the RAG notes: our own explainer, no language model.

It does what a tutor does with a textbook, step by step:
1. retrieve the passages about the topic (hybrid search)
2. label what each sentence does: definition, type, example, reason, problem, step, comparison
   (rules + a classifier trained on the document, see roles.py)
3. pull out a glossary of terms and their meanings
4. simplify sentences (drop long asides, split long sentences, plain verbs)
5. arrange everything as a lesson: one-line idea, why it matters, how it works, types, terms,
   example, "don't mix up" pairs, a memory hook for acronyms, related topics
6. write a self-check quiz from the glossary
Every line keeps the page it came from, so nothing is made up.
"""
import re
import time
from dataclasses import dataclass, field

import numpy as np

from .engine import DocIndex
from .retrieve import hybrid_search
from .roles import ROLES, RoleModel, definition, rule_role
from .summarize import DUPLICATE, NoMatch, _cite, _on_topic, _score
from .text import tokenize

DEPTHS = {  # how many items each section may hold
    "quick": {"why": 1, "how": 3, "types": 6, "terms": 3, "examples": 1, "compare": 1, "related": 3},
    "standard": {"why": 2, "how": 5, "types": 8, "terms": 6, "examples": 2, "compare": 2, "related": 4},
    "deep": {"why": 3, "how": 8, "types": 12, "terms": 10, "examples": 3, "compare": 3, "related": 6},
}
_ACRONYM = re.compile(r"\b([A-Z]{3,6})\b")


@dataclass
class Explanation:
    topic: str
    content: str  # Markdown
    glossary: list[dict]
    questions: list[dict]
    related: list[dict]
    roles: dict
    sources: list[dict]
    stats: dict = field(default_factory=dict)


# ---------- sentence roles ----------

def role_model(index: DocIndex) -> RoleModel:
    """Trained once per document, on its rule-labelled sentences, and kept with the index."""
    model = getattr(index, "_role_model", None)
    if model is None:
        good = [i for i, s in enumerate(index.sentences) if s.good]
        labels = [rule_role(index.sentences[i].text) for i in good]
        model = RoleModel.train(index.sentence_vectors[good], labels)
        index._role_model = model
    return model


def label_roles(index: DocIndex, cands: list[int]) -> dict[int, tuple[str, str]]:
    """sentence -> (role, 'rule' | 'model' | 'none')."""
    model = role_model(index)
    guesses = model.predict(index.sentence_vectors[cands])
    out = {}
    for i, (guess, _) in zip(cands, guesses):
        rule = rule_role(index.sentences[i].text)
        if rule:
            out[i] = (rule, "rule")
        elif guess:
            out[i] = (guess, "model")
        else:
            out[i] = ("other", "none")
    return out


# ---------- rewriting ----------

def simplify(text: str, topic: str = "", capital: bool = True) -> str:
    """Plainer wording without changing the facts."""
    t = re.sub(r"\s*\((?=[^()]*\s[^()]*\s)[^()]{12,}\)", "", text)  # long asides in brackets
    t = re.sub(r"\b(is|are) defined as\b", r"\1", t)
    t = re.sub(r"\butili[sz]e(s|d)?\b", lambda m: "use" + (m.group(1) or ""), t)
    t = re.sub(r"^(?:However|Thus|Therefore|Hence|In other words|Moreover|Furthermore|Also),\s+", "", t)
    if topic and re.match(r"^It\s", t):
        t = topic[0].upper() + topic[1:] + t[2:]
    if capital and t:
        t = t[0].upper() + t[1:]
    if len(t.split()) > 35:  # split very long sentences at a natural joint
        t = re.sub(r",\s+which\s+", ". This ", t, count=1)
        t = re.sub(r";\s+", ". ", t, count=1)
        t = re.sub(r"\.\s+([a-z])", lambda m: ". " + m.group(1).upper(), t)
    return t.strip()


def _line(index: DocIndex, i: int, topic: str) -> str:
    return f"{simplify(index.sentences[i].text, topic)} *({_cite(index, [index.sentences[i].page])})*"


# ---------- picking ----------

class _Picker:
    """Hands out the best sentences for each section, never the same idea twice."""

    def __init__(self, index: DocIndex, cands: list[int], scores: np.ndarray):
        self.index = index
        self.rank = {i: float(s) for i, s in zip(cands, scores)}
        self.used: list[int] = []

    def fresh(self, i: int) -> bool:
        if i in self.used:
            return False
        v = self.index.sentence_vectors
        return not any(float(v[i] @ v[j]) > DUPLICATE for j in self.used)

    def take(self, pool: list[int], n: int) -> list[int]:
        chosen = []
        for i in sorted(pool, key=lambda i: -self.rank.get(i, 0)):
            if len(chosen) >= n:
                break
            if self.fresh(i):
                chosen.append(i)
                self.used.append(i)
        return chosen


def _glossary(index: DocIndex, cands: list[int], roles: dict[int, tuple[str, str]]) -> list[dict]:
    seen: set[str] = set()
    out = []
    for i in cands:
        if roles[i][0] not in {"definition", "type"}:
            continue
        d = definition(index.sentences[i].text)
        if not d:
            continue
        term, meaning = d
        key = term.lower()
        if key in seen:
            continue
        seen.add(key)
        out.append({"term": term, "meaning": simplify(meaning, capital=False), "page": index.sentences[i].page, "sentence": i})
    return out


def _memory_hook(index: DocIndex, cands: list[int], glossary: list[dict]) -> str | None:
    """'ACID' + glossary terms Atomicity, Consistency, Isolation, Durability -> a memory hook."""
    terms = [g["term"] for g in glossary]
    for i in cands:
        for acro in _ACRONYM.findall(index.sentences[i].text):
            words = []
            for letter in acro:
                match = next((t for t in terms if t[0].upper() == letter and t not in words
                              and len(t.split()) <= 3), None)
                if not match:
                    break
                words.append(match)
            if len(words) == len(acro):
                letters = ", ".join(f"**{w[0]}**{w[1:]}" for w in words)
                return f"**{acro}** = {letters}"
    return None


def _contrast(index: DocIndex, glossary: list[dict], topic_terms: set[str], n: int) -> list[str]:
    """The pairs of terms most easily confused: similar meaning vectors, different definitions."""
    if len(glossary) < 2 or n <= 0:
        return []
    vecs = index.encoder.encode([g["term"] + " " + g["meaning"] for g in glossary])
    pairs = []
    for a in range(len(glossary)):
        for b in range(a + 1, len(glossary)):
            ta, tb = glossary[a]["term"].lower(), glossary[b]["term"].lower()
            if ta in tb or tb in ta:
                continue
            pairs.append((float(vecs[a] @ vecs[b]), a, b))
    pairs.sort(reverse=True)
    out, used = [], set()
    for sim, a, b in pairs:
        if len(out) >= n or sim < 0.35:
            break
        if a in used or b in used:
            continue
        used |= {a, b}
        ga, gb = glossary[a], glossary[b]
        out.append(f"**{ga['term']}** vs **{gb['term']}**: {ga['term']}: {ga['meaning'].rstrip('.')} "
                   f"*({_cite(index, [ga['page']])})*. {gb['term']}: {gb['meaning'].rstrip('.')} "
                   f"*({_cite(index, [gb['page']])})*.")
    return out


def doc_terms(index: DocIndex) -> list[str]:
    """Every term the document defines anywhere, kept with the index: the pool of quiz options."""
    terms = getattr(index, "_doc_terms", None)
    if terms is None:
        found: dict[str, str] = {}
        for sent in index.sentences:
            if sent.good:
                d = definition(sent.text)
                if d and len(d[0].split()) <= 4:
                    found.setdefault(d[0].lower(), d[0])
        terms = list(found.values())
        index._doc_terms = terms
    return terms


def _distractors(index: DocIndex, answer: str, pool: list[str], n: int = 3) -> list[str]:
    """The wrong answers most like the right one in meaning (harder, fairer questions)."""
    pool = [t for t in dict.fromkeys(pool) if t.lower() != answer.lower()
            and t.lower() not in answer.lower() and answer.lower() not in t.lower()]
    if not pool:
        return []
    vecs = index.encoder.encode([answer] + pool)
    order = np.argsort(-(vecs[1:] @ vecs[0]))
    return [pool[j] for j in order[:n]]


def _ask(index: DocIndex, question: str, answer: str, pool: list[str], page: int,
         rng: np.random.Generator) -> dict | None:
    wrong = _distractors(index, answer, pool)
    if len(wrong) < 2:
        return None  # a question with one wrong answer is a coin toss
    options = wrong + [answer]
    rng.shuffle(options)
    return {"question": question, "options": options, "answer_index": options.index(answer), "page": page}


def _questions(index: DocIndex, glossary: list[dict], rng: np.random.Generator, n: int) -> list[dict]:
    """'Which term is: <meaning>?' for the lesson's terms."""
    out = []
    pool = doc_terms(index)
    for g in glossary:
        if len(out) >= n:
            break
        meaning = g["meaning"].rstrip(".")
        verb = "describes" if meaning.startswith(("when", "happens", "occurs")) else "is"
        q = _ask(index, f"Which term {verb}: “{meaning}”?", g["term"], pool, g["page"], rng)
        if q:
            out.append(q)
    return out


def _cloze(index: DocIndex, sentences: list[int], answers: list[str], rng: np.random.Generator,
           n: int) -> list[dict]:
    """Fill-in-the-blank from the lesson's own sentences."""
    out = []
    asked: set[str] = set()
    pool = doc_terms(index)
    for i in sentences:
        if len(out) >= n:
            break
        text = simplify(index.sentences[i].text)
        hit = next((t for t in answers if t.lower() not in asked
                    and re.search(rf"\b{re.escape(t)}\b", text, re.I)), None)
        if not hit:
            continue
        blank = re.sub(rf"\b{re.escape(hit)}\b", "_____", text, count=1, flags=re.I)
        q = _ask(index, f"Fill the blank: {blank}", hit, pool, index.sentences[i].page, rng)
        if q:
            asked.add(hit.lower())
            out.append(q)
    return out


# ---------- the lesson ----------

def explain(index: DocIndex, topic: str, depth: str = "standard") -> Explanation:
    started = time.perf_counter()
    limits = DEPTHS[depth]
    hits = hybrid_search(index, topic, 10)
    if not hits:
        raise NoMatch(f"Nothing in this document matches \u201c{topic}\u201d. Try another word for the topic.")
    target = index.encoder.encode([topic])[0]
    terms = set(tokenize(topic))
    cands = [i for h in hits for i in range(index.chunks[h.chunk].first, index.chunks[h.chunk].last)
             if index.sentences[i].good]
    cands = list(dict.fromkeys(_on_topic(index, cands, hits, target, terms)))
    if not cands:
        raise NoMatch("No complete sentences about this topic were found.")
    scores = _score(index, cands, target, terms, {h.chunk: h.score for h in hits})
    roles = label_roles(index, cands)
    pick = _Picker(index, cands, scores)
    by_role = {r: [i for i in cands if roles[i][0] == r] for r in ROLES + ["other"]}
    # Terms belong in this lesson if they name the topic or sit on its best-matching pages.
    top = hits[0].score
    best_pages = {index.chunks[h.chunk].page for h in hits[:2] if h.score >= 0.75 * top}
    glossary = [g for g in _glossary(index, cands, roles)
                if terms & set(tokenize(g["term"])) or g["page"] in best_pages]

    # 1. The one-line idea: the topic's own definition, else the best definition, else the best sentence.
    exact = [g for g in glossary if set(tokenize(g["term"])) == terms]
    near = [g for g in glossary if terms & set(tokenize(g["term"])) and roles[g["sentence"]][0] == "definition"]
    lead = (exact or near or [None])[0]
    lead_i = lead["sentence"] if lead else (pick.take(by_role["definition"], 1) or [None])[0]
    if lead_i is None:
        lead_i = max(cands, key=lambda i: pick.rank[i])
    if lead_i not in pick.used:
        pick.used.append(lead_i)

    # 2. Types and key terms first, so the other sections don't repeat them.
    rest = [g for g in glossary if g["sentence"] != lead_i]
    type_items = [g for g in rest if roles[g["sentence"]][0] == "type"][:limits["types"]]
    term_items = [g for g in rest if g not in type_items][:limits["terms"]]
    for g in type_items + term_items:
        pick.used.append(g["sentence"])

    # 3. The explanation around them.
    why = pick.take(by_role["purpose"], limits["why"])
    problems = pick.take(by_role["problem"], limits["why"])
    how = sorted(pick.take(by_role["process"] + by_role["other"] + by_role["definition"], limits["how"]))
    examples = pick.take(by_role["example"], limits["examples"])
    compare = [_line(index, i, topic) for i in pick.take(by_role["comparison"], limits["compare"])]
    compare += _contrast(index, term_items, terms, limits["compare"] - len(compare))  # types sit side by side already

    def gloss(g):
        return f"**{g['term']}**: {g['meaning']} *({_cite(index, [g['page']])})*"

    sections = [
        ("Why it matters", [_line(index, i, topic) for i in why]),
        ("How it works", [_line(index, i, topic) for i in how]),
        ("Types", [gloss(g) for g in type_items]),
        ("Key terms", [gloss(g) for g in term_items]),
        ("Problems and limits", [_line(index, i, topic) for i in problems]),
        ("Example", [_line(index, i, topic) for i in examples]),
        ("Don't mix up", compare),
    ]
    hook = _memory_hook(index, cands, glossary)
    related = _related(index, hits, cands, limits["related"])

    lines = [f"> **In one line:** {_line(index, lead_i, topic)}", ""]
    for title, items in sections:
        if items:
            lines += [f"### {title}", ""] + [f"- {x}" for x in items] + [""]
    if hook:
        lines += ["### Memory hook", "", hook, ""]
    if related:
        lines += ["### Related topics", "",
                  " \u00b7 ".join(f"{r['title']} *({_cite(index, [r['page']])})*" for r in related), ""]

    # 4. Self-check: "which term is..." from the glossary, then fill-in-the-blank from the lesson.
    rng = np.random.default_rng(len(topic))
    questions = _questions(index, type_items + term_items, rng, 3)
    if len(questions) < 4:
        # Only real concepts as answers: the terms this document defines, not everyday words.
        answers = list(dict.fromkeys([g["term"] for g in glossary] + doc_terms(index)))
        questions += _cloze(index, [lead_i] + how + why + examples, answers, rng, 4 - len(questions))

    model = role_model(index)
    counted = [roles[i] for i in cands]
    return Explanation(
        topic=topic,
        content="\n".join(lines).strip(),
        glossary=[{k: v for k, v in g.items() if k != "sentence"} for g in glossary],
        questions=questions,
        related=related,
        roles={
            "counts": {r: sum(1 for role, _ in counted if role == r) for r in ROLES + ["other"]},
            "by_rules": sum(1 for _, src in counted if src == "rule"),
            "by_model": sum(1 for _, src in counted if src == "model"),
            "model_trained_on": model.trained_on,
            "model_accuracy": model.accuracy,
        },
        sources=[{"page": index.chunks[h.chunk].page, "preview": index.chunks[h.chunk].text[:280], "score": h.score}
                 for h in hits[:6]],
        stats={"sentences_read": len(cands), "passages": len(hits),
               "ms": round((time.perf_counter() - started) * 1000)},
    )


def _related(index: DocIndex, hits, cands: list[int], n: int) -> list[dict]:
    """Nearby topics: the sections just before and after the lesson in the book, then other
    sections the search found that the lesson itself didn't draw on."""
    lesson_pages = sorted({index.sentences[i].page for i in cands})
    out, seen = [], set()

    def add(page):
        title = index.headings.get(page)
        if title and page not in lesson_pages and title not in seen:
            seen.add(title)
            out.append({"title": title, "page": page})

    if lesson_pages:
        add(lesson_pages[0] - 1)
        add(lesson_pages[-1] + 1)
    top = hits[0].score if hits else 0
    for h in hits:
        if h.score >= 0.6 * top:
            add(index.chunks[h.chunk].page)
    return out[:n]
