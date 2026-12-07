"use client";

import { useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import {
  createSummary,
  uploadDocument,
  type DocumentInfo,
  type Marks,
  type Style,
  type SummaryInfo,
} from "@/lib/api";

const LENGTHS = [
  { label: "Short", words: 100 },
  { label: "Medium", words: 300 },
  { label: "Detailed", words: 800 },
];

const STYLES: { value: Style; label: string; hint: string }[] = [
  { value: "bullets", label: "Bullet notes", hint: "Quick revision notes" },
  { value: "simple", label: "Simple explanation", hint: "Like a tutor explaining" },
  { value: "story", label: "Story-style", hint: "Ideas in order, with an analogy" },
  { value: "exam", label: "Exam answer", hint: "2, 5 or 10-mark format" },
];

const MARKS: Marks[] = [2, 5, 10];

function formatSize(bytes: number): string {
  return bytes < 1024 * 1024 ? `${Math.max(1, Math.round(bytes / 1024))} KB` : `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

export default function SummarizePage() {
  const inputRef = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [dragging, setDragging] = useState(false);
  const [doc, setDoc] = useState<DocumentInfo | null>(null);
  const [words, setWords] = useState(300);
  const [style, setStyle] = useState<Style>("bullets");
  const [marks, setMarks] = useState<Marks>(5);
  const [status, setStatus] = useState<"idle" | "uploading" | "summarizing">("idle");
  const [error, setError] = useState<string | null>(null);
  const [summary, setSummary] = useState<SummaryInfo | null>(null);
  const [copied, setCopied] = useState(false);

  function pickFile(f: File | undefined) {
    if (!f) return;
    const ok = /\.(pptx|pdf)$/i.test(f.name);
    setError(ok ? null : "Please choose a .pptx or .pdf file.");
    setFile(ok ? f : null);
    setDoc(null);
    setSummary(null);
  }

  async function handleSummarize() {
    if (!file) return;
    setError(null);
    setSummary(null);
    try {
      let current = doc;
      if (!current) {
        setStatus("uploading");
        current = await uploadDocument(file, file.name.toLowerCase().endsWith(".pptx") ? "slides" : "notes");
        setDoc(current);
      }
      if (current.status === "failed") throw new Error(current.error ?? "Could not read this file.");
      setStatus("summarizing");
      const result = await createSummary(current.id, {
        words,
        style,
        ...(style === "exam" ? { marks } : {}),
      });
      setSummary(result);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong.");
    } finally {
      setStatus("idle");
    }
  }

  function download() {
    if (!summary || !file) return;
    const blob = new Blob([summary.content], { type: "text/markdown" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${file.name.replace(/\.(pptx|pdf)$/i, "")}-summary.md`;
    a.click();
    URL.revokeObjectURL(url);
  }

  async function copy() {
    if (!summary) return;
    await navigator.clipboard.writeText(summary.content);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  }

  const busy = status !== "idle";

  return (
    <div className="space-y-8">
      <div>
        <h1 className="text-3xl font-semibold tracking-tight">Summarizer</h1>
        <p className="mt-2 text-muted">Upload a PPT or PDF and choose how you want it summarized.</p>
      </div>

      <div className="grid gap-6 lg:grid-cols-[1fr_1.1fr]">
        {/* Left: upload + options */}
        <div className="space-y-6 rounded-xl border border-border bg-surface p-5">
          <button
            type="button"
            onClick={() => inputRef.current?.click()}
            onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
            onDragLeave={() => setDragging(false)}
            onDrop={(e) => { e.preventDefault(); setDragging(false); pickFile(e.dataTransfer.files[0]); }}
            className={`flex w-full flex-col items-center justify-center rounded-lg border-2 border-dashed px-4 py-10 text-center transition ${
              dragging ? "border-lavender bg-lavender/10" : "border-border hover:border-lavender/60"
            }`}
          >
            <span className="font-medium">{file ? file.name : "Drop a .pptx or .pdf here"}</span>
            <span className="mt-1 text-sm text-muted">
              {file
                ? `${formatSize(file.size)}${doc ? ` · ${doc.pages} ${doc.kind === "pptx" ? "slides" : "pages"}` : ""}`
                : "or click to choose a file"}
            </span>
          </button>
          <input
            ref={inputRef}
            type="file"
            accept=".pptx,.pdf"
            className="hidden"
            onChange={(e) => pickFile(e.target.files?.[0])}
          />

          <fieldset className="space-y-2">
            <legend className="mb-2 text-sm font-medium">Length</legend>
            <div className="flex flex-wrap items-center gap-2">
              {LENGTHS.map((l) => (
                <button
                  key={l.words}
                  type="button"
                  onClick={() => setWords(l.words)}
                  className={`rounded-lg border px-3 py-1.5 text-sm ${
                    words === l.words ? "border-lavender bg-lavender/15 text-foreground" : "border-border text-muted hover:text-foreground"
                  }`}
                >
                  {l.label} · {l.words}
                </button>
              ))}
              <label className="flex items-center gap-2 text-sm text-muted">
                Custom
                <input
                  type="number"
                  min={50}
                  max={3000}
                  step={50}
                  value={words}
                  onChange={(e) => setWords(Math.max(50, Math.min(3000, Number(e.target.value) || 50)))}
                  className="w-20 rounded-md border border-border bg-background px-2 py-1 text-foreground"
                />
                words
              </label>
            </div>
          </fieldset>

          <fieldset>
            <legend className="mb-2 text-sm font-medium">Style</legend>
            <div className="grid gap-2 sm:grid-cols-2">
              {STYLES.map((s) => (
                <button
                  key={s.value}
                  type="button"
                  onClick={() => setStyle(s.value)}
                  className={`rounded-lg border px-3 py-2 text-left ${
                    style === s.value ? "border-lavender bg-lavender/15" : "border-border hover:border-lavender/50"
                  }`}
                >
                  <div className="text-sm font-medium">{s.label}</div>
                  <div className="text-xs text-muted">{s.hint}</div>
                </button>
              ))}
            </div>
          </fieldset>

          {style === "exam" && (
            <fieldset>
              <legend className="mb-2 text-sm font-medium">Marks</legend>
              <div className="flex gap-2">
                {MARKS.map((m) => (
                  <button
                    key={m}
                    type="button"
                    onClick={() => setMarks(m)}
                    className={`rounded-lg border px-4 py-1.5 text-sm ${
                      marks === m ? "border-lavender bg-lavender/15" : "border-border text-muted hover:text-foreground"
                    }`}
                  >
                    {m} marks
                  </button>
                ))}
              </div>
            </fieldset>
          )}

          <button
            type="button"
            disabled={!file || busy}
            onClick={handleSummarize}
            className="w-full rounded-lg bg-accent px-4 py-3 font-medium text-black transition hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-40"
          >
            {status === "uploading" ? "Reading file..." : status === "summarizing" ? "Summarizing..." : "Summarize"}
          </button>

          {error && (
            <p role="alert" className="rounded-lg border border-red-500/40 bg-red-500/10 px-3 py-2 text-sm text-red-700">
              {error}
            </p>
          )}
        </div>

        {/* Right: result */}
        <div className="min-h-[320px] rounded-xl border border-border bg-surface p-5">
          {summary ? (
            <div>
              <div className="mb-3 flex flex-wrap items-center justify-between gap-2 border-b border-border pb-3">
                <span className="text-sm text-muted">
                  {summary.word_count} words · {STYLES.find((s) => s.value === summary.style)?.label}
                  {summary.marks ? ` · ${summary.marks} marks` : ""}
                </span>
                <div className="flex gap-2">
                  <button onClick={copy} className="rounded-md border border-border px-3 py-1 text-sm hover:border-lavender">
                    {copied ? "Copied" : "Copy"}
                  </button>
                  <button onClick={download} className="rounded-md border border-border px-3 py-1 text-sm hover:border-lavender">
                    Download
                  </button>
                </div>
              </div>
              <div className="prose-summary">
                <ReactMarkdown remarkPlugins={[remarkGfm]}>{summary.content}</ReactMarkdown>
              </div>
            </div>
          ) : (
            <div className="flex h-full min-h-[280px] items-center justify-center text-center text-muted">
              {status === "summarizing"
                ? "Reading every slide and writing your summary. Big decks can take a minute."
                : "Your summary will appear here."}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
