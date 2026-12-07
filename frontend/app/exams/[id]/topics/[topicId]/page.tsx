"use client";

import Link from "next/link";
import { useParams, useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import FocusTimer from "@/components/FocusTimer";
import RecallCheck from "@/components/RecallCheck";
import StageTracker from "@/components/StageTracker";
import {
  getBookPage,
  getStudyInfo,
  getTopicProgress,
  STAGES,
  streamExplanation,
  type BookPage,
  type Depth,
  type StudyInfo,
  type TopicProgress,
} from "@/lib/api";

const DEPTHS: { value: Depth; label: string; hint: string }[] = [
  { value: "quick", label: "Quick", hint: "5-minute read" },
  { value: "standard", label: "Standard", hint: "All key ideas" },
  { value: "deep", label: "Deep", hint: "Everything in the pages" },
];

/** Turn "(p. 112)" and "(pp. 112-114)" into links the page viewer understands. */
function linkCitations(markdown: string): string {
  return markdown.replace(/\((pp?)\.\s*(\d+)(?:\s*[-–]\s*(\d+))?\)/g, (_m, _p, a: string, b?: string) =>
    b ? `([pp. ${a}–${b}](#page-${a}))` : `([p. ${a}](#page-${a}))`,
  );
}

export default function StudyPageRoute() {
  return (
    <Suspense fallback={<p className="text-muted">Loading...</p>}>
      <StudyPage />
    </Suspense>
  );
}

function StudyPage() {
  const { id, topicId } = useParams<{ id: string; topicId: string }>();
  const [info, setInfo] = useState<StudyInfo | null>(null);
  const [depth, setDepth] = useState<Depth>("standard");
  const [text, setText] = useState("");
  const [status, setStatus] = useState<"idle" | "streaming" | "done">("idle");
  const [error, setError] = useState<string | null>(null);
  const [page, setPage] = useState<BookPage | null>(null);
  const [pageError, setPageError] = useState<string | null>(null);
  const abortRef = useRef<AbortController | null>(null);
  const bookRef = useRef<HTMLElement>(null);
  const [recall, setRecall] = useState<{ intro?: string; key: number } | null>(null);
  const [progress, setProgress] = useState<TopicProgress | null>(null);
  const isNew = useSearchParams().get("new") === "1";

  const refreshProgress = useCallback(() => {
    getTopicProgress(Number(topicId)).then(setProgress).catch(() => undefined);
  }, [topicId]);

  useEffect(() => {
    refreshProgress();
  }, [refreshProgress]);

  useEffect(() => {
    getStudyInfo(Number(topicId))
      .then((data) => {
        setInfo(data);
        if (data.saved_explanation) {
          setText(data.saved_explanation.content);
          setDepth(data.saved_explanation.depth);
          setStatus("done");
        }
      })
      .catch((e: Error) => setError(e.message));
    return () => abortRef.current?.abort();
  }, [topicId]);

  async function explain(fresh: boolean) {
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;
    setText("");
    setError(null);
    setStatus("streaming");
    try {
      await streamExplanation(Number(topicId), depth, setText, { fresh, signal: controller.signal });
      setStatus("done");
      refreshProgress();
    } catch (e) {
      if (e instanceof DOMException && e.name === "AbortError") return;
      setError(e instanceof Error ? e.message : "Could not explain this topic.");
      setStatus("idle");
    }
  }

  async function openPage(printed: number) {
    if (!info?.document) return;
    setPageError(null);
    try {
      setPage(await getBookPage(info.document.id, printed));
      bookRef.current?.scrollIntoView({ behavior: "smooth", block: "nearest" });
    } catch (e) {
      setPageError(e instanceof Error ? e.message : "Could not open that page.");
    }
  }

  if (error && !info) return <p className="text-red-600">{error}</p>;
  if (!info) return <p className="text-muted">Loading...</p>;

  const pages =
    info.printed_start !== null && info.printed_end !== null
      ? Array.from({ length: info.printed_end - info.printed_start + 1 }, (_, i) => info.printed_start! + i)
      : [];

  return (
    <div className="space-y-6">
      <div>
        <Link href={`/exams/${id}`} className="text-sm text-muted hover:text-foreground">&larr; {info.exam.name}</Link>
        <h1 className="mt-1 text-3xl font-semibold tracking-tight">{info.topic.title}</h1>
        <p className="text-muted">
          {info.document
            ? `${info.document.filename} · pages ${info.printed_start}–${info.printed_end}`
            : "This topic has no pages yet. Set them on the exam page."}
        </p>
      </div>

      {progress && (
        <div className="space-y-3">
          <div className={`rounded-2xl px-4 py-3 text-sm ${isNew || !progress.last_activity ? "bg-accent" : "bg-lavender-soft/40"}`}>
            {isNew || !progress.last_activity ? (
              <><b>New topic.</b> You&apos;re starting from step 1{progress.stage === "pages" ? "" : ` (${STAGES.find((s) => s.value === progress.stage)?.label})`}.</>
            ) : progress.stage === "done" ? (
              <><b>Welcome back.</b> You&apos;ve finished this topic. Take another quiz any time to keep it fresh.</>
            ) : (
              <><b>Welcome back.</b> Continue from <b>{STAGES.find((s) => s.value === progress.stage)?.label}</b>: {STAGES.find((s) => s.value === progress.stage)?.hint.toLowerCase()}.</>
            )}
          </div>
          <StageTracker stage={progress.stage} />
          {progress.stage === "pages" && (
            <Link href={`/exams/${id}`} className="inline-block rounded-full bg-charcoal px-5 py-2.5 text-sm font-medium text-white hover:opacity-90">
              Upload your textbook and find this topic&apos;s pages
            </Link>
          )}
        </div>
      )}

      {info.mapping && (
        <div className="flex flex-wrap items-center gap-2">
          {DEPTHS.map((d) => (
            <button key={d.value} onClick={() => setDepth(d.value)}
              className={`rounded-lg border px-3 py-1.5 text-left text-sm ${
                depth === d.value ? "border-lavender bg-lavender/15" : "border-border text-muted hover:text-foreground"
              }`}>
              <span className="font-medium">{d.label}</span> <span className="text-xs text-muted">· {d.hint}</span>
            </button>
          ))}
          <button onClick={() => explain(false)} disabled={status === "streaming"}
            className="rounded-lg bg-accent px-4 py-2 font-medium text-black hover:opacity-90 disabled:opacity-50">
            {status === "streaming" ? "Explaining..." : "Explain this topic"}
          </button>
          {status === "done" && (
            <button onClick={() => explain(true)}
              className="rounded-lg border border-border px-3 py-2 text-sm text-muted hover:text-foreground">
              Write a new explanation
            </button>
          )}
        </div>
      )}

      {error && (
        <p role="alert" className="rounded-lg border border-red-500/40 bg-red-500/10 px-3 py-2 text-sm text-red-700">{error}</p>
      )}

      <div className="grid gap-6 lg:grid-cols-[1.6fr_1fr]">
        <article className="min-h-[300px] rounded-xl border border-border bg-surface p-5">
          {text ? (
            <div className="prose-summary">
              <ReactMarkdown
                remarkPlugins={[remarkGfm]}
                components={{
                  a: ({ href, children }) =>
                    href?.startsWith("#page-") ? (
                      <button onClick={() => openPage(Number(href.slice(6)))}
                        className="rounded bg-lavender/15 px-1 text-lavender hover:bg-lavender/25">
                        {children}
                      </button>
                    ) : (
                      <a href={href} target="_blank" rel="noreferrer" className="text-lavender underline">{children}</a>
                    ),
                }}
              >
                {linkCitations(text)}
              </ReactMarkdown>
              {status === "streaming" && <span className="inline-block h-4 w-2 animate-pulse bg-accent align-middle" />}
            </div>
          ) : (
            <div className="flex h-full min-h-[260px] items-center justify-center text-center text-muted">
              {status === "streaming"
                ? "Reading your book pages..."
                : "Choose a depth and press Explain. Page numbers in the explanation open that page of your book."}
            </div>
          )}
        </article>

        <div className="space-y-6">
        <FocusTimer topicId={Number(topicId)} onFinish={(mins) => {
          refreshProgress();
          if (info.mapping) setRecall({ key: Date.now(), intro: `${mins} focused minute${mins === 1 ? "" : "s"} done. Let's see what stuck.` });
        }} />
        {info.mapping && !recall && (
          <button onClick={() => setRecall({ key: Date.now() })}
            className="w-full rounded-xl border border-border bg-surface px-4 py-3 text-left hover:border-lavender">
            <span className="font-medium">Quiz me on this topic</span>
            <span className="block text-sm text-muted">5 questions from your book pages, graded with feedback.</span>
          </button>
        )}
        {recall && (
          <RecallCheck key={recall.key} topicId={Number(topicId)} intro={recall.intro}
            onOpenPage={openPage} onClose={() => { setRecall(null); refreshProgress(); }} />
        )}
        <aside ref={bookRef} className="space-y-3 rounded-xl border border-border bg-surface p-5">
          <h2 className="font-semibold">Your book</h2>
          <div className="flex flex-wrap gap-1.5">
            {pages.map((n) => (
              <button key={n} onClick={() => openPage(n)}
                className={`rounded-md border px-2 py-0.5 text-sm ${
                  page?.printed === n ? "border-lavender bg-lavender/15" : "border-border text-muted hover:text-foreground"
                }`}>
                p. {n}
              </button>
            ))}
          </div>
          {pageError && <p className="text-sm text-red-600">{pageError}</p>}
          {page ? (
            <div>
              <div className="mb-2 text-xs text-muted">Page {page.printed} (PDF page {page.pdf_page})</div>
              <pre className="max-h-[60vh] overflow-auto whitespace-pre-wrap rounded-lg bg-background p-3 font-sans text-sm leading-relaxed">
                {page.text || "(No text on this page)"}
              </pre>
            </div>
          ) : (
            <p className="text-sm text-muted">Pick a page to read it here.</p>
          )}
        </aside>
        </div>
      </div>
    </div>
  );
}
