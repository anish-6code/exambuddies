"use client";

import { useEffect, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import LossChart from "@/components/LossChart";
import RagQuiz from "@/components/RagQuiz";
import {
  buildRagIndex, listRagDocuments, ragExplain, ragSimilar, ragSummary, uploadDocument,
  type ExplainDepth, type RagDoc, type RagExplanation, type RagNeighbours, type RagSummary,
} from "@/lib/api";

const LENGTHS = [
  { label: "Short", words: 120 },
  { label: "Medium", words: 250 },
  { label: "Detailed", words: 500 },
];

const STEPS = [
  { title: "Read", body: "Pages split into sentences and ~90-word passages" },
  { title: "Train", body: "A word2vec network learns your document's vocabulary" },
  { title: "Index", body: "Every passage becomes a vector in a local vector store" },
  { title: "Retrieve", body: "Vector + keyword (BM25) search, merged by rank fusion" },
  { title: "Summarize", body: "TextRank + MMR pick the key sentences, with page citations" },
  { title: "Explain", body: "Sentence roles, a glossary and a quiz turn the notes into a lesson" },
];

const DEPTHS: { value: ExplainDepth; label: string; hint: string }[] = [
  { value: "quick", label: "Quick", hint: "The idea and the essentials" },
  { value: "standard", label: "Standard", hint: "A full lesson" },
  { value: "deep", label: "Deep", hint: "Every term and type it finds" },
];

const ROLE_LABELS: Record<string, string> = {
  definition: "definitions", type: "types", example: "examples", comparison: "comparisons",
  purpose: "reasons", problem: "problems", process: "steps", other: "other",
};

function Stat({ label, value }: { label: string; value: React.ReactNode }) {
  return (
    <div className="rounded-2xl bg-canvas px-3 py-2">
      <div className="text-lg font-semibold leading-tight">{value}</div>
      <div className="text-xs text-muted">{label}</div>
    </div>
  );
}

function cleanTopic(t: string) {
  return t.replace(/\s+/g, " ").trim();
}

export default function RagPage() {
  const fileRef = useRef<HTMLInputElement>(null);
  const [docs, setDocs] = useState<RagDoc[] | null>(null);
  const [docId, setDocId] = useState<number | null>(null);
  const [busy, setBusy] = useState<null | "upload" | "train" | "summarize" | "explain" | "similar">(null);
  const [mode, setMode] = useState<"explain" | "summary">("explain");
  const [depth, setDepth] = useState<ExplainDepth>("standard");
  const [lesson, setLesson] = useState<RagExplanation | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [topic, setTopic] = useState("");
  const [words, setWords] = useState(250);
  const [style, setStyle] = useState<"bullets" | "paragraph">("bullets");
  const [summary, setSummary] = useState<RagSummary | null>(null);
  const [word, setWord] = useState("");
  const [similar, setSimilar] = useState<RagNeighbours | null>(null);
  const [similarError, setSimilarError] = useState<string | null>(null);

  useEffect(() => {
    listRagDocuments()
      .then((list) => { setDocs(list); setDocId((cur) => cur ?? list[0]?.document_id ?? null); })
      .catch((e: Error) => setError(e.message));
  }, []);

  const doc = docs?.find((d) => d.document_id === docId) ?? null;
  const stats = doc?.stats ?? null;
  const step = !doc ? 0 : !doc.indexed ? 1 : lesson ? 6 : summary ? 5 : 3;

  function choose(id: number | null) {
    setDocId(id);
    setSummary(null);
    setLesson(null);
    setSimilar(null);
    setError(null);
  }

  async function upload(file: File | undefined) {
    if (!file) return;
    if (!/\.(pdf|pptx)$/i.test(file.name)) return setError("Choose a .pdf or .pptx file.");
    setBusy("upload");
    setError(null);
    try {
      const d = await uploadDocument(file, file.name.toLowerCase().endsWith(".pptx") ? "slides" : "notes");
      if (d.status === "failed") throw new Error(d.error ?? "Could not read this file.");
      const list = await listRagDocuments();
      setDocs(list);
      choose(list.find((x) => x.filename === d.filename)?.document_id ?? d.id);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Upload failed.");
    } finally {
      setBusy(null);
      if (fileRef.current) fileRef.current.value = "";
    }
  }

  async function train(rebuild = false) {
    if (!doc) return;
    setBusy("train");
    setError(null);
    try {
      const updated = await buildRagIndex(doc.document_id, rebuild);
      setDocs((list) => list?.map((d) => (d.document_id === updated.document_id ? updated : d)) ?? null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Training failed.");
    } finally {
      setBusy(null);
    }
  }

  async function run(e: React.FormEvent) {
    e.preventDefault();
    if (!doc) return;
    const q = cleanTopic(topic);
    if (mode === "explain") {
      if (q.length < 2 || !/[A-Za-z0-9]/.test(q)) return setError("Type the topic you want explained, e.g. Normalization.");
      setBusy("explain");
      setError(null);
      try {
        setLesson(await ragExplain(doc.document_id, q, depth));
      } catch (err) {
        setLesson(null);
        setError(err instanceof Error ? err.message : "Could not explain this topic.");
      } finally {
        setBusy(null);
      }
      return;
    }
    if (q && (q.length < 2 || !/[A-Za-z0-9]/.test(q))) return setError("Type a topic of at least 2 letters, or leave it empty.");
    setBusy("summarize");
    setError(null);
    try {
      setSummary(await ragSummary(doc.document_id, { ...(q ? { query: q } : {}), words, style }));
    } catch (err) {
      setSummary(null);
      setError(err instanceof Error ? err.message : "Could not summarize.");
    } finally {
      setBusy(null);
    }
  }

  async function lookup(e: React.FormEvent) {
    e.preventDefault();
    const w = word.trim();
    if (!doc || w.length < 2) return setSimilarError("Type a word from the document.");
    setBusy("similar");
    setSimilarError(null);
    try {
      setSimilar(await ragSimilar(doc.document_id, w));
    } catch (err) {
      setSimilar(null);
      setSimilarError(err instanceof Error ? err.message : "Not found.");
    } finally {
      setBusy(null);
    }
  }

  function download(title: string, content: string) {
    const url = URL.createObjectURL(new Blob([`# ${title}\n\n${content}\n`], { type: "text/markdown" }));
    const a = document.createElement("a");
    a.href = url;
    a.download = `${title.replace(/[^\w-]+/g, "-").toLowerCase()}.md`;
    a.click();
    URL.revokeObjectURL(url);
  }

  const cite = stats?.label === "Slide" ? "Slide" : "Page";

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-3xl font-semibold tracking-tight sm:text-4xl">RAG Explainer</h1>
          <p className="mt-1 max-w-2xl text-sm text-muted">
            Our own retrieval-augmented explainer. It trains on your document, finds what it says about a topic
            and turns those notes into a lesson or a summary, all on this computer: no AI service, no API key,
            nothing leaves your machine.
          </p>
        </div>
        <span className="rounded-full bg-accent px-4 py-2 text-sm font-medium">Runs locally · built from scratch</span>
      </header>

      {/* The pipeline, lit up as the user moves through it */}
      <ol className="grid gap-2 sm:grid-cols-3 xl:grid-cols-6">
        {STEPS.map((s, i) => (
          <li key={s.title} className={`rounded-2xl p-3 ${i < step ? "bg-charcoal text-white" : "bg-surface"}`}>
            <div className="flex items-center gap-2 text-sm font-semibold">
              <span className={`grid h-6 w-6 place-items-center rounded-full text-xs ${
                i < step ? "bg-accent text-charcoal" : "bg-canvas text-muted"}`}>{i + 1}</span>
              {s.title}
            </div>
            <p className={`mt-1 text-xs ${i < step ? "text-white/70" : "text-muted"}`}>{s.body}</p>
          </li>
        ))}
      </ol>

      {error && (
        <p role="alert" className="rounded-2xl border border-red-500/40 bg-red-500/10 px-4 py-3 text-sm text-red-700">{error}</p>
      )}

      <div className="grid gap-6 xl:grid-cols-[minmax(0,24rem)_1fr]">
        <div className="min-w-0 space-y-6">
          {/* 1. Document */}
          <section className="rounded-3xl bg-surface p-5">
            <h2 className="text-lg font-semibold">1. Document</h2>
            <div className="mt-3 flex gap-2">
              <select value={docId ?? ""} onChange={(e) => choose(e.target.value ? Number(e.target.value) : null)}
                disabled={!docs?.length || !!busy} aria-label="Document"
                className="h-11 min-w-0 flex-1 rounded-full border border-border bg-canvas px-4 text-sm outline-none focus:border-lavender">
                {!docs?.length && <option value="">{docs ? "No documents yet" : "Loading..."}</option>}
                {docs?.map((d) => (
                  <option key={d.document_id} value={d.document_id}>{d.filename}{d.indexed ? "" : " (not trained)"}</option>
                ))}
              </select>
              <button type="button" onClick={() => fileRef.current?.click()} disabled={!!busy}
                className="h-11 shrink-0 rounded-full border border-border px-4 text-sm font-medium hover:border-lavender disabled:opacity-50">
                {busy === "upload" ? "Reading..." : "Upload"}
              </button>
              <input ref={fileRef} type="file" accept=".pdf,.pptx" className="hidden" onChange={(e) => upload(e.target.files?.[0])} />
            </div>

            {doc && !doc.indexed && (
              <div className="mt-4 rounded-2xl bg-canvas p-4 text-sm">
                <p>This document hasn&apos;t been trained on yet. Training takes a few seconds and only happens once.</p>
                <button type="button" onClick={() => train()} disabled={!!busy}
                  className="mt-3 w-full rounded-full bg-charcoal px-5 py-3 text-sm font-medium text-white hover:opacity-90 disabled:opacity-50">
                  {busy === "train" ? "Training word2vec and building the index..." : "Train & index"}
                </button>
              </div>
            )}

            {stats && (
              <div className="mt-4 space-y-4">
                <div className="grid grid-cols-3 gap-2">
                  <Stat label="words read" value={stats.words.toLocaleString()} />
                  <Stat label="passages" value={stats.chunks.toLocaleString()} />
                  <Stat label="vocabulary" value={stats.training.vocab.toLocaleString()} />
                  <Stat label="epochs" value={stats.training.epochs} />
                  <Stat label="vector size" value={stats.training.dims} />
                  <Stat label="build time" value={`${stats.build_seconds}s`} />
                </div>
                <div>
                  <div className="flex items-baseline justify-between text-sm">
                    <span className="font-medium">Training loss</span>
                    <span className="text-xs text-muted">{stats.training.pairs.toLocaleString()} word pairs</span>
                  </div>
                  <LossChart loss={stats.training.loss} />
                  <p className="text-xs text-muted">
                    Lower is better: the network got better at telling real neighbouring words from random ones.
                    Index: {stats.index}.
                  </p>
                </div>
                <button type="button" onClick={() => train(true)} disabled={!!busy}
                  className="text-xs text-lavender hover:underline disabled:opacity-50">
                  {busy === "train" ? "Retraining..." : "Retrain from scratch"}
                </button>
              </div>
            )}
          </section>

          {/* 3. Peek inside the model */}
          {stats && (
            <section className="rounded-3xl bg-surface p-5">
              <h2 className="text-lg font-semibold">What the model learned</h2>
              <p className="text-sm text-muted">Words it learned to use like yours, from this document alone.</p>
              <form onSubmit={lookup} noValidate className="mt-3 flex gap-2">
                <input value={word} onChange={(e) => { setWord(e.target.value); setSimilarError(null); }} maxLength={40}
                  placeholder="e.g. normalization" aria-label="Word" aria-invalid={!!similarError}
                  className="h-11 min-w-0 flex-1 rounded-full border border-border bg-canvas px-4 text-sm outline-none focus:border-lavender" />
                <button disabled={!!busy}
                  className="h-11 shrink-0 rounded-full bg-charcoal px-5 text-sm font-medium text-white hover:opacity-90 disabled:opacity-50">
                  Look up
                </button>
              </form>
              {similarError && <p role="alert" className="mt-2 text-sm text-red-600">{similarError}</p>}
              {similar && (
                <ul className="mt-3 flex flex-wrap gap-2" aria-label={`Words similar to ${similar.word}`}>
                  {similar.neighbours.map((n) => (
                    <li key={n.word} className="rounded-full border border-border px-3 py-1 text-sm">
                      {n.word} <span className="text-xs text-muted">{Math.round(n.score * 100)}%</span>
                    </li>
                  ))}
                </ul>
              )}
            </section>
          )}
        </div>

        <div className="min-w-0 space-y-6">
          {/* 2. Explain or summarize */}
          <form onSubmit={run} noValidate className="rounded-3xl bg-surface p-5">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h2 className="text-lg font-semibold">2. {mode === "explain" ? "Explain a topic" : "Summarize"}</h2>
              <div className="flex rounded-full bg-canvas p-1" role="tablist" aria-label="What to make">
                {(["explain", "summary"] as const).map((m) => (
                  <button key={m} type="button" role="tab" aria-selected={mode === m} onClick={() => { setMode(m); setError(null); }}
                    className={`rounded-full px-4 py-1.5 text-sm font-medium ${mode === m ? "bg-charcoal text-white" : "text-muted hover:text-foreground"}`}>
                    {m === "explain" ? "Explain" : "Summary"}
                  </button>
                ))}
              </div>
            </div>
            <p className="mt-1 text-sm text-muted">
              {mode === "explain"
                ? "A lesson built from your document's own notes: the idea in one line, how it works, key terms, an example and a quiz."
                : "Name a topic for a focused summary, or leave it empty to summarize the whole document."}
            </p>
            <div className="mt-3 grid gap-3 sm:grid-cols-[1fr_auto]">
              <input value={topic} onChange={(e) => { setTopic(e.target.value); setError(null); }} maxLength={150}
                placeholder={mode === "explain" ? "Topic, e.g. Normalization" : "Topic, e.g. Normalization (optional)"}
                aria-label="Topic"
                className="h-12 min-w-0 rounded-full border border-border bg-canvas px-5 text-sm outline-none focus:border-lavender" />
              <button disabled={!doc?.indexed || !!busy}
                className="h-12 rounded-full bg-charcoal px-6 text-sm font-medium text-white hover:opacity-90 disabled:opacity-40">
                {busy === "explain" ? "Explaining..." : busy === "summarize" ? "Summarizing..." : mode === "explain" ? "Explain" : "Summarize"}
              </button>
            </div>
            <div className="mt-3 flex flex-wrap gap-2">
              {mode === "explain" ? DEPTHS.map((d) => (
                <button key={d.value} type="button" onClick={() => setDepth(d.value)} aria-pressed={depth === d.value}
                  className={`rounded-full border px-3 py-1.5 text-sm ${
                    depth === d.value ? "border-lavender bg-lavender/10" : "border-border text-muted hover:text-foreground"}`}>
                  {d.label} <span className="text-xs text-muted">· {d.hint}</span>
                </button>
              )) : (
                <>
                  {LENGTHS.map((l) => (
                    <button key={l.words} type="button" onClick={() => setWords(l.words)} aria-pressed={words === l.words}
                      className={`rounded-full border px-3 py-1.5 text-sm ${
                        words === l.words ? "border-lavender bg-lavender/10" : "border-border text-muted hover:text-foreground"}`}>
                      {l.label} · {l.words} words
                    </button>
                  ))}
                  <span className="mx-1 w-px bg-border" aria-hidden />
                  {(["bullets", "paragraph"] as const).map((st) => (
                    <button key={st} type="button" onClick={() => setStyle(st)} aria-pressed={style === st}
                      className={`rounded-full border px-3 py-1.5 text-sm ${
                        style === st ? "border-lavender bg-lavender/10" : "border-border text-muted hover:text-foreground"}`}>
                      {st === "bullets" ? "Bullet notes" : "Paragraphs"}
                    </button>
                  ))}
                </>
              )}
            </div>
            {doc && !doc.indexed && <p className="mt-3 text-sm text-muted">Train the document first (step 1).</p>}
          </form>

          {mode === "explain" && lesson ? (
            <>
              <section className="rounded-3xl bg-surface p-5">
                <div className="flex flex-wrap items-start justify-between gap-3 border-b border-border pb-3">
                  <div className="min-w-0">
                    <h2 className="truncate text-xl font-semibold">{lesson.topic}</h2>
                    <p className="text-xs text-muted">
                      Built from {lesson.stats.sentences_read} sentences in {lesson.stats.passages} passages · {lesson.stats.ms} ms
                    </p>
                  </div>
                  <div className="flex gap-2">
                    <button type="button" onClick={() => navigator.clipboard.writeText(lesson.content)}
                      className="rounded-full border border-border px-3 py-1 text-sm hover:border-lavender">Copy</button>
                    <button type="button" onClick={() => download(lesson.topic, lesson.content)}
                      className="rounded-full border border-border px-3 py-1 text-sm hover:border-lavender">Download</button>
                  </div>
                </div>
                <div className="prose-summary mt-3">
                  <ReactMarkdown remarkPlugins={[remarkGfm]}>{lesson.content}</ReactMarkdown>
                </div>
              </section>

              <RagQuiz key={lesson.topic + lesson.stats.ms} questions={lesson.questions} label={cite === "Slide" ? "slide" : "page"} />

              <section className="rounded-3xl bg-surface p-5">
                <h2 className="text-lg font-semibold">How the explainer read it</h2>
                <p className="text-sm text-muted">
                  Every sentence was given a job. {lesson.roles.by_rules} were labelled by patterns and{" "}
                  {lesson.roles.by_model} by a classifier trained on {lesson.roles.model_trained_on} sentences of this document
                  {lesson.roles.model_accuracy !== null && ` (${Math.round(lesson.roles.model_accuracy * 100)}% agreement on sentences it hadn't seen)`}.
                </p>
                <ul className="mt-3 flex flex-wrap gap-2">
                  {Object.entries(lesson.roles.counts).filter(([, n]) => n > 0).map(([role, n]) => (
                    <li key={role} className="rounded-full bg-canvas px-3 py-1 text-sm">
                      <b>{n}</b> {ROLE_LABELS[role] ?? role}
                    </li>
                  ))}
                </ul>
              </section>
            </>
          ) : mode === "summary" && summary ? (
            <>
              <section className="rounded-3xl bg-surface p-5">
                <div className="flex flex-wrap items-start justify-between gap-3 border-b border-border pb-3">
                  <div className="min-w-0">
                    <h2 className="truncate text-xl font-semibold">{summary.title}</h2>
                    <p className="text-xs text-muted">
                      {summary.word_count} words from {summary.stats.source_words.toLocaleString()} ·{" "}
                      {summary.stats.sentences} sentences · {summary.stats.passages} passages · {summary.stats.ms} ms
                    </p>
                  </div>
                  <div className="flex gap-2">
                    <button type="button" onClick={() => navigator.clipboard.writeText(summary.content)}
                      className="rounded-full border border-border px-3 py-1 text-sm hover:border-lavender">Copy</button>
                    <button type="button" onClick={() => download(summary.title, summary.content)}
                      className="rounded-full border border-border px-3 py-1 text-sm hover:border-lavender">Download</button>
                  </div>
                </div>
                <div className="prose-summary mt-3">
                  <ReactMarkdown remarkPlugins={[remarkGfm]}>{summary.content}</ReactMarkdown>
                </div>
                {summary.key_terms.length > 0 && (
                  <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-border pt-3">
                    <span className="text-xs font-medium text-muted">Key terms</span>
                    {summary.key_terms.map((t) => (
                      <span key={t} className="rounded-full bg-accent px-2.5 py-0.5 text-xs">{t}</span>
                    ))}
                  </div>
                )}
              </section>

              <section className="rounded-3xl bg-surface p-5">
                <h2 className="text-lg font-semibold">Passages it retrieved</h2>
                <p className="text-sm text-muted">
                  What the summary was built from. Match combines meaning (vectors) and exact words (BM25).
                </p>
                <ul className="mt-3 space-y-2">
                  {summary.sources.map((s, i) => (
                    <li key={i} className="rounded-2xl bg-canvas p-3 text-sm">
                      <div className="flex flex-wrap items-center gap-2">
                        <b>{cite} {s.page}</b>
                        <span className="flex items-center gap-1.5 text-xs text-muted">
                          <span className="h-1.5 w-16 rounded-full bg-border">
                            <span className="block h-full rounded-full bg-lavender" style={{ width: `${Math.round(s.score * 100)}%` }} />
                          </span>
                          {Math.round(s.score * 100)}% match
                        </span>
                        {summary.stats.mode === "topic" && (
                          <span className="text-xs text-muted">meaning {s.dense.toFixed(2)} · keywords {s.lexical.toFixed(1)}</span>
                        )}
                        {s.used && <span className="ml-auto rounded-full bg-charcoal px-2 py-0.5 text-xs text-white">used</span>}
                      </div>
                      <p className="mt-1 line-clamp-2 text-muted">{s.preview}</p>
                    </li>
                  ))}
                </ul>
              </section>
            </>
          ) : (
            <section className="grid min-h-60 place-items-center rounded-3xl bg-surface p-6 text-center text-sm text-muted">
              {busy === "summarize" ? "Retrieving passages and ranking sentences..."
                : busy === "explain" ? "Reading the notes and building your lesson..."
                : !docs ? "Loading..."
                : !docs.length ? "Upload a PDF or PPTX to begin."
                : mode === "explain" ? "Type a topic and press Explain. Every line will show the page it came from."
                : "Your summary will appear here, with the page each point came from."}
            </section>
          )}
        </div>
      </div>
    </div>
  );
}
