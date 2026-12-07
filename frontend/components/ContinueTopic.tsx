"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { openTopic, searchTopics, STAGES, topicHref, type Exam, type TopicRef } from "@/lib/api";

const MIN = 2;
const MAX = 150;

export function stageLabel(stage: TopicRef["stage"]) {
  return STAGES.find((s) => s.value === stage)?.label ?? stage;
}

function validate(title: string, examId: number | null): string | null {
  const t = title.replace(/\s+/g, " ").trim();
  if (!examId) return "Choose the exam this topic belongs to.";
  if (t.length < MIN) return `Type at least ${MIN} characters.`;
  if (t.length > MAX) return `Keep the topic under ${MAX} characters.`;
  if (!/[A-Za-z0-9]/.test(t)) return "The topic needs some letters or numbers.";
  return null;
}

/**
 * Type the topic you want to study. A topic you've started continues from the step you
 * reached; a new one is added to the exam and starts from the first step.
 */
export default function ContinueTopic({ exams }: { exams: Exam[] }) {
  const router = useRouter();
  const [examId, setExamId] = useState<number | null>(exams.length === 1 ? exams[0].id : null);
  const [title, setTitle] = useState("");
  const [hits, setHits] = useState<{ q: string; list: TopicRef[] }>({ q: "", list: [] });
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const query = title.replace(/\s+/g, " ").trim();

  useEffect(() => {
    if (query.length < MIN || !examId) return;
    const timer = setTimeout(() => {
      searchTopics(query, examId)
        .then((list) => setHits({ q: query, list }))
        .catch(() => setHits({ q: query, list: [] }));
    }, 200);
    return () => clearTimeout(timer);
  }, [query, examId]);

  const suggestions = hits.q === query && query.length >= MIN ? hits.list : [];
  const exact = suggestions.find((t) => t.title.toLowerCase() === query.toLowerCase());

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    const problem = validate(title, examId);
    setError(problem);
    if (problem || !examId) return;
    setBusy(true);
    try {
      const { topic, created } = await openTopic(examId, query);
      router.push(topicHref(topic, created));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not open that topic.");
      setBusy(false);
    }
  }

  if (exams.length === 0) return null;

  return (
    <form onSubmit={submit} noValidate className="rounded-3xl bg-surface p-5 sm:p-6">
      <div className="flex flex-wrap items-end justify-between gap-2">
        <div>
          <h2 className="text-lg font-semibold">What are you studying now?</h2>
          <p className="text-sm text-muted">Type a topic to continue where you left off. A new topic starts from step 1.</p>
        </div>
      </div>

      <div className="mt-4 grid gap-3 sm:grid-cols-[minmax(0,14rem)_1fr_auto]">
        <label className="block">
          <span className="sr-only">Exam</span>
          <select value={examId ?? ""} onChange={(e) => { setExamId(e.target.value ? Number(e.target.value) : null); setError(null); }}
            className="h-12 w-full rounded-full border border-border bg-canvas px-4 text-sm outline-none focus:border-lavender">
            <option value="">Choose exam...</option>
            {exams.map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}
          </select>
        </label>
        <label className="relative block">
          <span className="sr-only">Topic</span>
          <input value={title} maxLength={MAX} onChange={(e) => { setTitle(e.target.value); setError(null); }}
            placeholder="e.g. Normalization" aria-invalid={!!error} autoComplete="off"
            className={`h-12 w-full rounded-full border bg-canvas px-5 text-sm outline-none focus:border-lavender ${
              error ? "border-red-500" : "border-border"}`} />
        </label>
        <button disabled={busy}
          className="h-12 rounded-full bg-charcoal px-6 text-sm font-medium text-white hover:opacity-90 disabled:opacity-50">
          {busy ? "Opening..." : exact ? "Continue" : "Start topic"}
        </button>
      </div>

      {error ? (
        <p role="alert" className="mt-2 text-sm text-red-600">{error}</p>
      ) : query.length >= MIN && examId ? (
        <p className="mt-2 text-sm text-muted">
          {exact
            ? <>You&apos;ve started this. You&apos;ll continue from <b className="text-foreground">{stageLabel(exact.stage)}</b>.</>
            : <>New topic: it will be added to this exam and start from <b className="text-foreground">step 1</b>.</>}
        </p>
      ) : null}

      {suggestions.length > 0 && (
        <ul className="mt-3 flex flex-wrap gap-2">
          {suggestions.map((t) => (
            <li key={t.topic_id}>
              <Link href={topicHref(t)}
                className="flex items-center gap-2 rounded-full border border-border px-3 py-1.5 text-sm hover:border-lavender">
                {t.title}
                <span className={`rounded-full px-2 py-0.5 text-xs ${
                  t.stage === "done" ? "bg-lavender-soft/50 text-charcoal" : "bg-accent text-charcoal"}`}>
                  {stageLabel(t.stage)}
                </span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </form>
  );
}
