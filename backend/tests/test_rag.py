"""The local RAG engine: word2vec, vector store, retrieval, summaries and its endpoints."""
import numpy as np
import pytest

from app.rag import engine
from app.rag.retrieve import hybrid_search
from app.rag.store import IVF_MIN, VectorStore, kmeans
from app.rag.summarize import NoMatch, segment, summarize, textrank
from app.rag.text import make_chunks, split_sentences, stem, tokenize
from app.rag.word2vec import Word2Vec

from .rag_corpus import make_pdf, units


@pytest.fixture(scope="module")
def index():
    return engine.build("test-corpus", units(), "Page")


@pytest.fixture(scope="module")
def pdf_bytes(tmp_path_factory):
    path = tmp_path_factory.mktemp("rag") / "dbms.pdf"
    make_pdf(path)
    return path.read_bytes()


# ---------- text ----------

def test_stemmer_joins_word_forms():
    assert stem("normalization") == "normal"
    assert tokenize("indexes indexing index") == ["index", "index", "index"]
    assert tokenize("dependencies dependency") == ["dependency", "dependency"]
    assert stem("mapping") == "map"


def test_sentences_join_wrapped_lines_and_split_bullets():
    page = {"number": 3, "title": "Keys",
            "text": "Keys\nA primary key identifies each row in a\ntable. A foreign key refers to an-\nother table.\n"
                    "- First bullet point is here\n- Second bullet point is here"}
    sents = [s.text for s in split_sentences([page])]
    assert sents == ["Keys", "A primary key identifies each row in a table.", "A foreign key refers to another table.",
                     "First bullet point is here", "Second bullet point is here"]
    assert all(s.page == 3 for s in split_sentences([page]))


def test_chunks_stay_on_one_page():
    chunks = make_chunks(split_sentences(units()))
    assert chunks and all(len(c.text.split()) <= 160 for c in chunks)
    sents = split_sentences(units())
    for c in chunks:
        assert {s.page for s in sents[c.first:c.last]} == {c.page}


# ---------- model ----------

def test_word2vec_learns_from_the_document(index):
    report = index.model.report
    assert report.loss[-1] < report.loss[0] * 0.5  # the loss really goes down
    assert report.vocab > 100 and report.epochs >= 3
    near = [w for w, _ in index.model.most_similar("deadlock", 5)]
    assert {"wait", "lock"} & set(near)


def test_word2vec_handles_tiny_input():
    model = Word2Vec().fit([["one"]])
    assert model.vectors.shape[0] <= 1
    assert model.most_similar("missing") == []


# ---------- vector store ----------

def _clustered(n=2000, dims=32, seed=0):
    rng = np.random.default_rng(seed)
    centres = rng.normal(size=(20, dims))
    x = centres[rng.integers(20, size=n)] + 0.3 * rng.normal(size=(n, dims))
    return (x / np.linalg.norm(x, axis=1, keepdims=True)).astype(np.float32)


def test_ivf_index_finds_nearly_what_exact_search_finds(tmp_path):
    x = _clustered()
    ivf = VectorStore.build(x)
    assert len(x) >= IVF_MIN and ivf.kind.startswith("IVF")
    flat = VectorStore(x)
    queries = _clustered(50, seed=1)
    recall = np.mean([
        len({r for r, _ in ivf.search(q, 10)} & {r for r, _ in flat.search(q, 10)}) / 10 for q in queries
    ])
    assert recall >= 0.9
    ivf.save(tmp_path / "store.npz")
    again = VectorStore.load(tmp_path / "store.npz")
    assert again.search(queries[0], 5) == ivf.search(queries[0], 5)


def test_kmeans_separates_clear_groups():
    a = np.tile([1, 0, 0], (10, 1)).astype(np.float32)
    b = np.tile([0, 1, 0], (10, 1)).astype(np.float32)
    _, labels = kmeans(np.vstack([a, b]), 2)
    assert len(set(labels[:10])) == 1 and len(set(labels[10:])) == 1 and labels[0] != labels[10]


def test_small_store_is_exact_and_handles_empty_queries():
    store = VectorStore.build(_clustered(50))
    assert store.kind == "exact (flat)"
    assert store.search(np.zeros(32, dtype=np.float32)) == []


# ---------- retrieval and summaries ----------

@pytest.mark.parametrize("query,page", [
    ("normalization", {4, 5}), ("ACID properties", {7}), ("B+ tree", {9}), ("foreign key", {3}), ("deadlock", {8}),
])
def test_hybrid_search_puts_the_right_page_first(index, query, page):
    hits = hybrid_search(index, query, 5)
    assert index.chunks[hits[0].chunk].page in page


def test_index_is_saved_and_loaded(index):
    engine.forget_all()
    loaded = engine.load("test-corpus")
    assert loaded is not index
    assert loaded.stats == index.stats
    assert [h.chunk for h in hybrid_search(loaded, "transactions")] == [h.chunk for h in hybrid_search(index, "transactions")]


def test_topic_summary_stays_on_topic_and_cites_pages(index):
    result = summarize(index, "Normalization", 150)
    assert result.content.startswith("- ")
    assert "Normalization is the process" in result.content
    cited = {int(p) for p in __import__("re").findall(r"\(p\. (\d+)\)", result.content)}
    assert cited <= {3, 4, 5}
    assert 50 <= result.word_count <= 190
    assert result.stats["mode"] == "topic"
    assert any(s["used"] for s in result.sources)


def test_whole_document_summary_follows_the_document(index):
    result = summarize(index, None, 300, "paragraph", name="dbms.pdf")
    headings = [ln[4:] for ln in result.content.splitlines() if ln.startswith("### ")]
    assert len(headings) >= 4 and len(set(headings)) == len(headings)
    assert headings[0] == "Introduction to Databases"
    assert result.title == "Summary of dbms.pdf"


def test_unrelated_topic_has_no_match(index):
    with pytest.raises(NoMatch):
        summarize(index, "photosynthesis chlorophyll", 150)


def test_textrank_and_segment():
    v = np.eye(3, dtype=np.float32)
    assert textrank(v).sum() == pytest.approx(1.0)
    rep = np.vstack([np.tile([1, 0], (4, 1)), np.tile([0, 1], (4, 1))]).astype(np.float32)
    assert segment(rep, list(range(8)), set(), 2) == [[0, 1, 2, 3], [4, 5, 6, 7]]


# ---------- endpoints ----------

def _upload(client, data):
    return client.post("/documents", files={"file": ("dbms.pdf", data, "application/pdf")},
                       data={"doc_type": "book"}).json()


def test_rag_endpoints(client, pdf_bytes):
    doc = _upload(client, pdf_bytes)
    listed = client.get("/rag/documents").json()
    assert listed[0]["document_id"] == doc["id"]

    info = client.post(f"/rag/documents/{doc['id']}/index").json()
    assert info["indexed"] and info["stats"]["chunks"] > 5
    assert info["stats"]["training"]["loss"][-1] < info["stats"]["training"]["loss"][0]
    assert client.get(f"/rag/documents/{doc['id']}/index").json()["indexed"]

    res = client.post(f"/rag/documents/{doc['id']}/summary", json={"query": "transactions", "words": 120})
    assert res.status_code == 200, res.text
    body = res.json()
    assert "transaction" in body["content"].lower() and body["sources"] and body["key_terms"]

    whole = client.post(f"/rag/documents/{doc['id']}/summary", json={"words": 200, "style": "paragraph"})
    assert whole.status_code == 200 and "### " in whole.json()["content"]

    found = client.post(f"/rag/documents/{doc['id']}/search", json={"query": "B+ tree", "k": 3}).json()
    assert found["results"][0]["page"] == 9

    sim = client.get(f"/rag/documents/{doc['id']}/similar", params={"word": "deadlock"}).json()
    assert sim["neighbours"] and sim["count"] >= 1


def test_rag_validation(client, pdf_bytes):
    doc = _upload(client, pdf_bytes)
    url = f"/rag/documents/{doc['id']}"
    assert client.post(f"{url}/summary", json={"query": "!!"}).status_code == 422
    assert client.post(f"{url}/summary", json={"words": 10}).status_code == 422
    assert client.post(f"{url}/summary", json={"style": "poem"}).status_code == 422
    assert client.post(f"{url}/summary", json={"query": "x" * 151}).status_code == 422
    assert client.post(f"{url}/search", json={"query": "   "}).status_code == 422
    assert client.post(f"{url}/summary", json={"query": "photosynthesis"}).status_code == 404
    assert client.get(f"{url}/similar", params={"word": "the"}).status_code == 422
    assert client.get(f"{url}/similar", params={"word": "zebra"}).status_code == 404
    assert client.post("/rag/documents/999/index").status_code == 404


# ---------- explainer ----------

from app.rag.explain import explain, simplify  # noqa: E402
from app.rag.roles import RoleModel, definition, rule_role  # noqa: E402


def test_definitions_are_pulled_out():
    assert definition("A foreign key is an attribute that refers to another table.") == (
        "Foreign key", "an attribute that refers to another table")
    assert definition("A database management system, or DBMS, is the software that stores data.")[0] == \
        "Database management system (DBMS)"
    assert definition("A relation is in first normal form (1NF) when values are atomic.") == (
        "1NF (first normal form)", "when values are atomic")
    assert definition("Durability means that once a transaction commits, it stays.") == (
        "Durability", "once a transaction commits, it stays")
    assert definition("It is a structure that speeds up reads.") is None
    assert definition("Cardinality states whether a relationship is one-to-one.") is None


def test_rule_roles():
    assert rule_role("For example, a bank transfer moves money.") == "example"
    assert rule_role("A relation is in third normal form (3NF) when it has no transitive dependency.") == "type"
    assert rule_role("Unlike a hash index, a B+ tree answers range queries.") == "comparison"
    assert rule_role("Indexes are used to speed up searches.") == "purpose"


def test_role_model_learns_from_rule_labels():
    rng = np.random.default_rng(0)
    a, b = rng.normal(size=8), rng.normal(size=8)
    x = np.vstack([a + 0.1 * rng.normal(size=8) for _ in range(20)] + [b + 0.1 * rng.normal(size=8) for _ in range(20)])
    x = (x / np.linalg.norm(x, axis=1, keepdims=True)).astype(np.float32)
    model = RoleModel.train(x, ["example"] * 20 + ["purpose"] * 20)
    assert model.accuracy is not None and model.accuracy >= 0.9
    assert [r for r, _ in model.predict(x[[0, 39]])] == ["example", "purpose"]
    assert RoleModel.train(x, [None] * 40).weights is None  # nothing to learn from


def test_simplify_keeps_facts_in_plainer_words():
    assert simplify("However, normalization is defined as splitting tables.") == "Normalization is splitting tables."
    assert simplify("It removes redundancy.", "normalization") == "Normalization removes redundancy."
    long = "SQL (which was first designed at IBM in the early seventies by two researchers) is a language."
    assert simplify(long) == "SQL is a language."


def test_explanation_of_transactions(index):
    e = explain(index, "Transactions")
    assert e.content.startswith("> **In one line:** A transaction is a sequence")
    assert "### Key terms" in e.content and "**Atomicity**" in e.content
    assert "**ACID** = **A**tomicity, **C**onsistency, **I**solation, **D**urability" in e.content
    assert "### Example" in e.content and "bank accounts" in e.content
    assert e.questions and all(len(q["options"]) >= 3 for q in e.questions)
    for q in e.questions:
        assert 0 <= q["answer_index"] < len(q["options"]) and len(set(q["options"])) == len(q["options"])
    assert e.roles["by_rules"] > 0 and e.roles["model_trained_on"] > 0


def test_explanation_of_normalization_lists_the_normal_forms(index):
    e = explain(index, "Normalization", "deep")
    assert e.content.startswith("> **In one line:** Normalization is the process")
    types = e.content.split("### Types")[1].split("###")[0]
    assert "1NF" in types and "2NF" in types and "3NF" in types
    assert {r["title"] for r in e.related} & {"Keys and the Entity-Relationship Model", "Structured Query Language"}


def test_explanation_never_repeats_a_sentence(index):
    e = explain(index, "Normalization")
    bullets = [ln for ln in e.content.splitlines() if ln.startswith("- ") and "vs" not in ln]
    assert len(bullets) == len(set(bullets))


def test_explain_endpoint(client, pdf_bytes):
    doc = _upload(client, pdf_bytes)
    url = f"/rag/documents/{doc['id']}/explain"
    res = client.post(url, json={"topic": "transactions", "depth": "quick"})
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["content"].startswith("> **In one line:**") and body["glossary"]
    assert client.post(url, json={"topic": "  "}).status_code == 422
    assert client.post(url, json={"topic": "transactions", "depth": "huge"}).status_code == 422
    assert client.post(url, json={"topic": "photosynthesis"}).status_code == 404
