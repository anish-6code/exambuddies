"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import Meter from "@/components/Meter";
import { daysLabel, formatMinutes, getDashboard, type DashboardExam } from "@/lib/api";

/** Your exams, soonest first, each with its readiness meter. Hidden until you have an exam. */
export default function Dashboard() {
  const [exams, setExams] = useState<DashboardExam[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    getDashboard()
      .then(setExams)
      .catch((e: Error) => setError(e.message));
  }, []);

  if (error) return <p className="rounded-lg border border-border bg-surface px-4 py-3 text-sm text-muted">{error}</p>;
  if (!exams || exams.length === 0) return null;

  return (
    <section aria-label="Your exams" className="space-y-3">
      <h2 className="text-lg font-semibold">Your exams</h2>
      <div className="grid gap-4 md:grid-cols-2">
        {exams.map((e) => {
          const days = daysLabel(e.days_left);
          const urgent = e.days_left !== null && e.days_left >= 0 && e.days_left <= 7;
          return (
            <div key={e.exam.id} className="space-y-3 rounded-xl border border-border bg-surface p-5">
              <div className="flex items-start justify-between gap-3">
                <div className="min-w-0">
                  <Link href={`/exams/${e.exam.id}`} className="block truncate font-semibold hover:text-accent">
                    {e.exam.name}
                  </Link>
                  <div className="text-sm text-muted">{e.exam.subject || "No subject"}</div>
                </div>
                {days && (
                  <span className={`shrink-0 rounded-full px-2 py-0.5 text-xs ${
                    urgent ? "bg-red-500/15 text-red-200" : "bg-white/5 text-muted"}`}>
                    {days}
                  </span>
                )}
              </div>
              <div className="flex items-baseline justify-between text-sm">
                <span className="text-2xl font-semibold">{Math.round(e.readiness * 100)}%</span>
                <span className="text-muted">
                  {e.done}/{e.topics} topics · {formatMinutes(e.minutes)}
                  {e.weak > 0 && <span className="text-red-300"> · {e.weak} weak</span>}
                </span>
              </div>
              <Meter value={e.readiness} label={`${e.exam.name} readiness`} />
              {e.next_topic !== null ? (
                <Link href={`/exams/${e.exam.id}/topics/${e.next_topic}`}
                  className="inline-block rounded-lg bg-accent px-3 py-1.5 text-sm font-medium text-black hover:opacity-90">
                  Study next: {e.next_topic_title}
                </Link>
              ) : (
                <Link href={`/exams/${e.exam.id}`} className="inline-block text-sm text-accent hover:underline">
                  {e.topics === 0 ? "Add topics" : e.done === e.topics ? "All topics done. Review" : "Find topics in your book"} &rarr;
                </Link>
              )}
            </div>
          );
        })}
      </div>
    </section>
  );
}
