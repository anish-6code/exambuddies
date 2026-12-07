"use client";

import { useEffect, useRef, useState } from "react";
import { answerQuestion, newQuiz, type Grade, type Quiz } from "@/lib/api";

interface Props {
  topicId: number;
  /** Shown above the first question, e.g. "25 focused minutes done." */
  intro?: string;
  onOpenPage?: (printed: number) => void;
  onClose: () => void;
}

function scoreColor(score: number) {
  if (score >= 7) return "text-emerald-700";
  if (score >= 4) return "text-amber-700";
  return "text-red-600";
}

/** A short recall check: one question at a time, graded right after each answer. */
export default function RecallCheck({ topicId, intro, onOpenPage, onClose }: Props) {
  const [quiz, setQuiz] = useState<Quiz | null>(null);
  const [index, setIndex] = useState(0);
  const [answer, setAnswer] = useState("");
  const [grade, setGrade] = useState<Grade | null>(null);
  const [grades, setGrades] = useState<Grade[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // State starts empty on mount (the parent re-mounts this with a new key), so the effect only fetches.
  // The ref keeps React's dev double-run from asking the AI for two quizzes.
  const firstQuiz = useRef<Promise<Quiz> | null>(null);
  const box = useRef<HTMLElement>(null);
  useEffect(() => box.current?.scrollIntoView({ behavior: "smooth", block: "nearest" }), []);
  useEffect(() => {
    let live = true;
    firstQuiz.current ??= newQuiz(topicId);
    firstQuiz.current
      .then((q) => live && setQuiz(q))
      .catch((e: Error) => live && setError(e.message || "Could not make questions."));
    return () => {
      live = false;
    };
  }, [topicId]);

  async function load() {
    setError(null);
    setQuiz(null);
    setIndex(0);
    setAnswer("");
    setGrade(null);
    setGrades([]);
    try {
      setQuiz(await newQuiz(topicId));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not make questions.");
    }
  }

  async function submit(given = answer) {
    if (!quiz) return;
    setBusy(true);
    setError(null);
    try {
      const g = await answerQuestion(quiz.questions[index].id, given);
      setGrade(g);
      setGrades((all) => [...all, g]);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not grade that answer.");
    } finally {
      setBusy(false);
    }
  }

  function next() {
    setIndex((i) => i + 1);
    setAnswer("");
    setGrade(null);
  }

  const q = quiz?.questions[index];
  const finished = quiz && index >= quiz.questions.length;
  const total = grades.reduce((s, g) => s + g.score, 0);
  const reviewPages = [...new Set(grades.filter((g) => g.score < 7 && g.page !== null).map((g) => g.page!))].sort(
    (a, b) => a - b,
  );

  return (
    <section ref={box} aria-label="Recall check" className="space-y-4 rounded-xl border border-lavender/40 bg-surface p-5">
      <div className="flex items-start justify-between gap-3">
        <div>
          <h2 className="font-semibold">Recall check</h2>
          {intro && <p className="text-sm text-muted">{intro}</p>}
        </div>
        <button onClick={onClose} className="text-sm text-muted hover:text-foreground" aria-label="Close recall check">
          Close
        </button>
      </div>

      {error && (
        <div role="alert" className="space-y-2 rounded-lg border border-red-500/40 bg-red-500/10 px-3 py-2 text-sm text-red-700">
          <p>{error}</p>
          {!quiz && (
            <button onClick={load} className="rounded border border-red-400/40 px-2 py-0.5 hover:bg-red-500/10">
              Try again
            </button>
          )}
        </div>
      )}

      {!quiz && !error && <p className="text-sm text-muted">Writing questions from your book pages...</p>}

      {q && !finished && (
        <div className="space-y-3">
          <div className="text-xs text-muted">
            Question {index + 1} of {quiz.questions.length} · {q.kind === "mcq" ? "Pick one" : "Explain in your own words"}
          </div>
          <p className="font-medium">{q.question}</p>

          {q.kind === "mcq" ? (
            <div className="space-y-1.5">
              {q.options.map((opt, i) => {
                const picked = answer === String(i);
                const isAnswer = grade && grade.answer_index === i;
                const wrongPick = grade && picked && !grade.correct;
                return (
                  <label key={i}
                    className={`flex cursor-pointer items-center gap-2 rounded-lg border px-3 py-2 text-sm ${
                      isAnswer ? "border-emerald-500/60 bg-emerald-500/10"
                        : wrongPick ? "border-red-500/60 bg-red-500/10"
                        : picked ? "border-lavender bg-lavender/10" : "border-border hover:border-muted"
                    }`}>
                    <input type="radio" name={`q-${q.id}`} value={i} checked={picked} disabled={!!grade}
                      onChange={() => setAnswer(String(i))} className="accent-[var(--color-lavender)]" />
                    {opt}
                  </label>
                );
              })}
            </div>
          ) : (
            <textarea value={answer} onChange={(e) => setAnswer(e.target.value)} disabled={!!grade} rows={5}
              placeholder="Write what you remember. Don't look at the book."
              className="w-full rounded-lg border border-border bg-background p-3 text-sm outline-none focus:border-lavender" />
          )}

          {!grade ? (
            <div className="flex gap-2">
              <button onClick={() => submit()} disabled={busy || (q.kind === "mcq" && answer === "")}
                className="rounded-lg bg-accent px-4 py-2 text-sm font-medium text-black hover:opacity-90 disabled:opacity-50">
                {busy ? "Checking..." : "Check answer"}
              </button>
              {q.kind === "concept" && (
                <button onClick={() => { setAnswer(""); submit(""); }} disabled={busy}
                  className="rounded-lg border border-border px-3 py-2 text-sm text-muted hover:text-foreground">
                  I don&apos;t know
                </button>
              )}
            </div>
          ) : (
            <div className="space-y-3 rounded-lg bg-background p-3 text-sm">
              <div className={`text-lg font-semibold ${scoreColor(grade.score)}`}>{grade.score}/10</div>
              <p>{grade.feedback}</p>
              {grade.correct_points.length > 0 && q.kind === "concept" && (
                <div>
                  <div className="text-xs font-medium text-emerald-700">You got</div>
                  <ul className="list-disc pl-5">{grade.correct_points.map((p) => <li key={p}>{p}</li>)}</ul>
                </div>
              )}
              {grade.missing_points.length > 0 && q.kind === "concept" && (
                <div>
                  <div className="text-xs font-medium text-amber-700">You missed</div>
                  <ul className="list-disc pl-5">{grade.missing_points.map((p) => <li key={p}>{p}</li>)}</ul>
                </div>
              )}
              <div>
                <div className="text-xs font-medium text-muted">Model answer</div>
                <p>{grade.model_answer}</p>
              </div>
              <div className="flex flex-wrap gap-2">
                {grade.page !== null && onOpenPage && (
                  <button onClick={() => onOpenPage(grade.page!)}
                    className="rounded bg-lavender/15 px-2 py-1 text-lavender hover:bg-lavender/25">
                    Review p. {grade.page}
                  </button>
                )}
                <button onClick={next}
                  className="rounded-lg bg-accent px-4 py-1.5 font-medium text-black hover:opacity-90">
                  {index + 1 < quiz.questions.length ? "Next question" : "See my score"}
                </button>
              </div>
            </div>
          )}
        </div>
      )}

      {finished && (
        <div className="space-y-3">
          <div className="text-3xl font-semibold">
            <span className={scoreColor(total / grades.length)}>{total}</span>
            <span className="text-muted"> / {grades.length * 10}</span>
          </div>
          <p className="text-sm text-muted">
            {total / grades.length >= 7
              ? "Strong recall. This topic counts towards your readiness."
              : "Some gaps. Re-read these pages, then try a new round."}
          </p>
          {reviewPages.length > 0 && onOpenPage && (
            <div className="flex flex-wrap gap-1.5">
              {reviewPages.map((n) => (
                <button key={n} onClick={() => onOpenPage(n)}
                  className="rounded bg-lavender/15 px-2 py-1 text-sm text-lavender hover:bg-lavender/25">
                  Review p. {n}
                </button>
              ))}
            </div>
          )}
          <div className="flex gap-2">
            <button onClick={load} className="rounded-lg bg-accent px-4 py-2 text-sm font-medium text-black hover:opacity-90">
              New questions
            </button>
            <button onClick={onClose} className="rounded-lg border border-border px-3 py-2 text-sm text-muted hover:text-foreground">
              Done
            </button>
          </div>
        </div>
      )}
    </section>
  );
}
