"use client";

import { useState } from "react";
import type { RagQuestion } from "@/lib/api";

/** Self-check questions written by the local explainer. Answers are checked on the spot. */
export default function RagQuiz({ questions, label }: { questions: RagQuestion[]; label: string }) {
  const [picked, setPicked] = useState<Record<number, number>>({});
  if (!questions.length) return null;
  const answered = Object.keys(picked).length;
  const right = questions.filter((q, i) => picked[i] === q.answer_index).length;

  return (
    <section className="rounded-3xl bg-surface p-5">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-lg font-semibold">Check yourself</h2>
        <span className="text-sm text-muted" aria-live="polite">
          {answered ? `${right} of ${answered} right` : `${questions.length} questions`}
        </span>
      </div>
      <ol className="mt-3 space-y-4">
        {questions.map((q, i) => {
          const choice = picked[i];
          const done = choice !== undefined;
          return (
            <li key={i}>
              <p className="text-sm font-medium">{i + 1}. {q.question}</p>
              <div className="mt-2 grid gap-2 sm:grid-cols-2">
                {q.options.map((opt, j) => {
                  const correct = j === q.answer_index;
                  const style = !done ? "border-border hover:border-lavender"
                    : correct ? "border-emerald-600 bg-emerald-50 text-emerald-900"
                    : j === choice ? "border-red-500 bg-red-50 text-red-800" : "border-border text-muted";
                  return (
                    <button key={opt} type="button" disabled={done} onClick={() => setPicked((p) => ({ ...p, [i]: j }))}
                      className={`rounded-2xl border px-3 py-2 text-left text-sm ${style}`}>
                      {done && correct && <span aria-hidden>✓ </span>}
                      {done && !correct && j === choice && <span aria-hidden>✗ </span>}
                      {opt}
                    </button>
                  );
                })}
              </div>
              {done && (
                <p className="mt-1 text-xs text-muted">
                  {choice === q.answer_index ? "Correct." : `The answer is ${q.options[q.answer_index]}.`} Review {label} {q.page}.
                </p>
              )}
            </li>
          );
        })}
      </ol>
      {answered > 0 && (
        <button type="button" onClick={() => setPicked({})} className="mt-4 text-xs text-lavender hover:underline">
          Try again
        </button>
      )}
    </section>
  );
}
