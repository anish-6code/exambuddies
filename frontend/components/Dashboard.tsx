"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import {
  daysLabel, formatMinutes, getDashboard, getOverview, listExams, topicHref,
  type DashboardExam, type Exam, type Overview as OverviewData,
} from "@/lib/api";
import ContinueTopic, { stageLabel } from "./ContinueTopic";
import Overview from "./Overview";

const FEATURES = [
  { title: "Add your exam", body: "Name it, pick the date (within 2 years) and paste your syllabus topics." },
  { title: "Upload your textbook", body: "ExamBuddies reads the index and finds each topic's pages." },
  { title: "Study topic by topic", body: "Read an AI explanation, do a focus block, then pass a recall quiz." },
];

function longDate(isoDay: string) {
  return new Date(`${isoDay}T00:00:00Z`).toLocaleDateString(undefined, {
    weekday: "long", day: "numeric", month: "long", year: "numeric", timeZone: "UTC",
  });
}

/** The home page: what to study next and how well it's going. */
export default function Dashboard() {
  const [data, setData] = useState<{ overview: OverviewData; exams: DashboardExam[]; list: Exam[] } | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([getOverview(), getDashboard(), listExams()])
      .then(([overview, exams, list]) => setData({ overview, exams, list }))
      .catch((e: Error) => setError(e.message));
  }, []);

  const today = data?.overview.week.at(-1)?.day;

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-3xl font-semibold tracking-tight sm:text-4xl">Study Overview</h1>
          <p className="mt-1 text-sm text-muted">Take control of your exam prep today.</p>
        </div>
        {today && <span className="rounded-full bg-surface px-4 py-2 text-sm">{longDate(today)}</span>}
      </header>

      {error && (
        <p role="alert" className="rounded-2xl border border-red-500/40 bg-red-500/10 px-4 py-3 text-sm text-red-700">{error}</p>
      )}
      {!data && !error && <div className="h-64 animate-pulse rounded-3xl bg-surface" aria-label="Loading" />}

      {data && data.overview.exams === 0 && (
        <section className="rounded-3xl bg-surface p-6 sm:p-8">
          <h2 className="text-2xl font-semibold">Welcome! Let&apos;s set up your first exam.</h2>
          <ol className="mt-5 grid gap-3 sm:grid-cols-3">
            {FEATURES.map((f, i) => (
              <li key={f.title} className="rounded-2xl bg-canvas p-4">
                <span className="grid h-8 w-8 place-items-center rounded-full bg-accent text-sm font-semibold">{i + 1}</span>
                <h3 className="mt-3 font-medium">{f.title}</h3>
                <p className="mt-1 text-sm text-muted">{f.body}</p>
              </li>
            ))}
          </ol>
          <div className="mt-6 flex flex-wrap gap-3">
            <Link href="/exams" className="rounded-full bg-charcoal px-6 py-3 text-sm font-medium text-white hover:opacity-90">Create an exam</Link>
            <Link href="/summarize" className="rounded-full border border-border px-6 py-3 text-sm font-medium hover:border-lavender">Summarize a PPT or PDF</Link>
          </div>
        </section>
      )}

      {data && data.overview.exams > 0 && (
        <>
          <div className="grid gap-4 lg:grid-cols-[1fr_20rem]">
            <ContinueTopic exams={data.list} />
            <section className="flex flex-col justify-between rounded-3xl bg-accent p-5 sm:p-6">
              {data.overview.continue_topic ? (
                <>
                  <div>
                    <div className="text-xs font-medium uppercase tracking-wider text-charcoal/60">Pick up where you left off</div>
                    <div className="mt-2 truncate text-lg font-semibold">{data.overview.continue_topic.title}</div>
                    <div className="truncate text-sm text-charcoal/70">
                      {data.overview.continue_topic.exam_name} · next: {stageLabel(data.overview.continue_topic.stage)}
                    </div>
                  </div>
                  <Link href={topicHref(data.overview.continue_topic)}
                    className="mt-4 rounded-full bg-charcoal px-5 py-3 text-center text-sm font-medium text-white hover:opacity-90">
                    Continue studying
                  </Link>
                </>
              ) : (
                <>
                  <div>
                    <div className="text-xs font-medium uppercase tracking-wider text-charcoal/60">Ready when you are</div>
                    <p className="mt-2 text-sm">Type your first topic on the left. Each topic goes: find pages → read → focus → quiz.</p>
                  </div>
                  <Link href="/exams" className="mt-4 rounded-full bg-charcoal px-5 py-3 text-center text-sm font-medium text-white hover:opacity-90">
                    Manage exams
                  </Link>
                </>
              )}
            </section>
          </div>

          <Overview data={data.overview} exams={data.exams} />

          <section aria-label="Your exams" className="space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="text-lg font-semibold">Your exams</h2>
              <Link href="/exams" className="text-sm text-lavender hover:underline">Add exam</Link>
            </div>
            <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
              {data.exams.map((e) => {
                const pct = Math.round(e.readiness * 100);
                const urgent = e.days_left !== null && e.days_left >= 0 && e.days_left <= 7;
                return (
                  <Link key={e.exam.id} href={`/exams/${e.exam.id}`}
                    className="flex min-w-0 flex-col gap-3 rounded-3xl bg-surface p-5 hover:ring-2 hover:ring-lavender-soft">
                    <div className="flex items-start justify-between gap-3">
                      <div className="min-w-0">
                        <div className="truncate font-semibold">{e.exam.name}</div>
                        <div className="truncate text-sm text-muted">{e.exam.subject || "No subject"}</div>
                      </div>
                      {e.days_left !== null && (
                        <span className={`shrink-0 rounded-full px-3 py-1 text-xs font-medium ${
                          urgent ? "bg-accent text-charcoal" : e.days_left < 0 ? "bg-canvas text-muted" : "bg-lavender-soft/40 text-charcoal"}`}>
                          {daysLabel(e.days_left)}
                        </span>
                      )}
                    </div>
                    <div className="flex items-baseline gap-1">
                      <span className="text-3xl font-semibold">{pct}</span><span className="text-sm text-muted">% ready</span>
                    </div>
                    <div className="h-2 rounded-full bg-canvas">
                      <div className="h-full rounded-full bg-lavender" style={{ width: `${Math.max(2, pct)}%` }} />
                    </div>
                    <div className="flex justify-between text-xs text-muted">
                      <span>{e.done}/{e.topics} topics done</span>
                      <span>{formatMinutes(e.minutes)} focused{e.weak ? ` · ${e.weak} weak` : ""}</span>
                    </div>
                  </Link>
                );
              })}
            </div>
          </section>
        </>
      )}
    </div>
  );
}
