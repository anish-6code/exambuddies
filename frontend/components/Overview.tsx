"use client";

import Link from "next/link";
import { formatMinutes, topicHref, type DashboardExam, type Overview as OverviewData } from "@/lib/api";
import { stageLabel } from "./ContinueTopic";

const BAR_COLORS = ["bg-lavender-soft", "bg-charcoal", "bg-accent"];
const BAR_PX = 150;
const WEEKDAY = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];

function Card({ title, icon, children, className = "" }: {
  title: string; icon: React.ReactNode; children: React.ReactNode; className?: string;
}) {
  return (
    <section className={`flex min-w-0 flex-col rounded-3xl bg-surface p-5 ${className}`}>
      <h2 className="mb-4 flex items-center gap-3 text-sm font-medium">
        <span className="grid h-9 w-9 place-items-center rounded-full border border-border">{icon}</span>
        {title}
      </h2>
      {children}
    </section>
  );
}

const pct = (v: number) => Math.round(v * 100);

/** A circle sized by its share of the topics, like the bubbles in a fitness app. */
function Bubble({ count, total, label, className, style }: {
  count: number; total: number; label: string; className: string; style?: React.CSSProperties;
}) {
  const size = 84 + Math.round((count / Math.max(1, total)) * 76);
  return (
    <div className={`absolute grid place-items-center rounded-full text-center ${className}`}
      style={{ width: size, height: size, ...style }}>
      <div>
        <div className="text-2xl font-semibold leading-none">{count}</div>
        <div className="mt-1 text-[11px] opacity-75">{label}</div>
      </div>
    </div>
  );
}

export default function Overview({ data, exams }: { data: OverviewData; exams: DashboardExam[] }) {
  const maxMinutes = Math.max(25, ...data.week.map((d) => d.minutes));
  const maxAnswered = Math.max(5, ...data.week.map((d) => d.answered));
  const dots = data.topics > 72 ? 72 : data.topics;
  const scale = data.topics ? dots / data.topics : 0;
  const doneDots = Math.round(data.done * scale);
  const studyingDots = Math.round(data.studying * scale);

  return (
    <div className="grid grid-flow-dense gap-4 md:grid-cols-2 lg:grid-cols-3">
      {/* Readiness: bubbles by topic status, bars per exam */}
      <Card title="Exam readiness" className="md:row-span-3"
        icon={<svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth={2}><path d="M13 2 4 14h7l-1 8 9-12h-7z" /></svg>}>
        <div className="flex items-baseline gap-2">
          <span className="text-4xl font-semibold">{pct(data.readiness)}%</span>
          <span className="rounded-full bg-accent px-2 py-0.5 text-xs font-medium">{data.done}/{data.topics} done</span>
        </div>
        <div className="relative mx-auto my-4 h-60 w-full max-w-[300px]" aria-label="Topics by status">
          <Bubble count={data.done} total={data.topics} label="done" className="bg-lavender-soft text-charcoal" style={{ left: 0, top: 10 }} />
          <Bubble count={data.studying} total={data.topics} label="studying" className="bg-charcoal text-white" style={{ right: 0, top: 30 }} />
          <Bubble count={data.not_started} total={data.topics} label="not started"
            className="border-4 border-white bg-accent text-charcoal" style={{ left: "32%", bottom: 0 }} />
        </div>
        <div className="mt-auto space-y-4">
          {exams.slice(0, 3).map((e, i) => (
            <Link key={e.exam.id} href={`/exams/${e.exam.id}`} className="block">
              <div className="flex items-baseline justify-between gap-3 text-sm">
                <span><b className="text-2xl font-semibold">{pct(e.readiness)}</b> %</span>
                <span className="truncate text-muted">{e.exam.name}</span>
              </div>
              <div className="mt-1 h-2.5 rounded-full bg-canvas">
                <div className={`h-full rounded-full ${BAR_COLORS[i % 3]}`} style={{ width: `${Math.max(2, pct(e.readiness))}%` }} />
              </div>
            </Link>
          ))}
        </div>
      </Card>

      <Card title="Focus time"
        icon={<svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth={2}><circle cx="12" cy="13" r="8" /><path d="M12 9v4l2 2M9 2h6" /></svg>}>
        <div className="flex items-end justify-between gap-3">
          <span className="text-4xl font-semibold">{formatMinutes(data.minutes_total)}</span>
          <span className="text-right text-xs text-muted">This week<br /><b className="text-foreground">{formatMinutes(data.minutes_week)}</b></span>
        </div>
      </Card>

      {/* Topic map: one dot per topic */}
      <Card title="Topic map" className="md:row-span-2"
        icon={<span className="text-sm font-semibold">%</span>}>
        <div className="flex items-baseline gap-2">
          <span className="text-4xl font-semibold">{data.topics}</span>
          <span className="text-sm text-muted">topics</span>
        </div>
        <div className="mt-4 grid grid-cols-9 gap-1.5" aria-hidden>
          {Array.from({ length: dots }, (_, i) => (
            <span key={i} className={`aspect-square rounded-full ${
              i < doneDots ? "bg-lavender" : i < doneDots + studyingDots ? "bg-lavender-soft" : "bg-canvas"}`} />
          ))}
        </div>
        <div className="mt-auto flex flex-wrap gap-x-4 gap-y-1 pt-4 text-xs text-muted">
          <span><i className="mr-1 inline-block h-2 w-2 rounded-full bg-lavender" />Done</span>
          <span><i className="mr-1 inline-block h-2 w-2 rounded-full bg-lavender-soft" />Studying</span>
          <span><i className="mr-1 inline-block h-2 w-2 rounded-full bg-canvas ring-1 ring-border" />Not started</span>
        </div>
      </Card>

      <Card title="Recall score"
        icon={<svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth={2}><path d="M9 18h6M10 22h4M12 2a7 7 0 0 0-4 12.7V17h8v-2.3A7 7 0 0 0 12 2z" /></svg>}>
        <div className="flex items-end justify-between gap-3">
          <span className="text-4xl font-semibold">{data.recall === null ? "–" : `${pct(data.recall)}%`}</span>
          <span className="text-right text-xs text-muted">Answers<br /><b className="text-foreground">{data.answered}</b></span>
        </div>
      </Card>

      {/* Last 7 days, dark card */}
      <section className="flex min-w-0 flex-col rounded-3xl bg-charcoal p-5 text-white md:col-span-2">
        <h2 className="mb-4 flex items-center gap-3 text-sm font-medium">
          <span className="grid h-9 w-9 place-items-center rounded-full bg-white/10">
            <svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth={2}><path d="M4 20V10M10 20V4M16 20v-7M22 20H2" /></svg>
          </span>
          Study activity
          <span className="ml-auto rounded-full border border-white/20 px-3 py-1 text-xs text-white/70">Last 7 days</span>
        </h2>
        <div className="flex gap-8">
          <div className="flex items-center gap-2">
            <span className="h-8 w-1.5 rounded-full bg-accent" />
            <div><div className="text-2xl font-semibold">{formatMinutes(data.minutes_week)}</div><div className="text-xs text-white/60">Focused</div></div>
          </div>
          <div className="flex items-center gap-2">
            <span className="h-8 w-1.5 rounded-full bg-lavender-soft" />
            <div><div className="text-2xl font-semibold">{data.week.reduce((s, d) => s + d.answered, 0)}</div><div className="text-xs text-white/60">Answers</div></div>
          </div>
        </div>
        <div className="mt-5 grid grid-cols-7 items-end gap-2 sm:gap-4">
          {data.week.map((d, i) => {
            const today = i === data.week.length - 1;
            const stripes = { backgroundImage: "repeating-linear-gradient(135deg, rgba(255,255,255,.18) 0 2px, transparent 2px 6px)" };
            return (
              <div key={d.day} className="flex flex-col items-center gap-2">
                <div className="flex w-full items-end justify-center gap-1" style={{ height: BAR_PX }}
                  title={`${d.minutes} min focused, ${d.answered} answers`}>
                  <div className={`w-1/2 max-w-5 rounded-full ${d.minutes ? "bg-accent" : ""}`}
                    style={{ height: Math.max(18, (d.minutes / maxMinutes) * BAR_PX), ...(d.minutes ? {} : stripes) }} />
                  <div className={`w-1/2 max-w-5 rounded-full ${d.answered ? "bg-lavender-soft" : ""}`}
                    style={{ height: Math.max(18, (d.answered / maxAnswered) * BAR_PX), ...(d.answered ? {} : stripes) }} />
                </div>
                <span className={`text-xs ${today ? "font-semibold text-white" : "text-white/50"}`}>
                  {today ? "Today" : WEEKDAY[new Date(`${d.day}T00:00:00Z`).getUTCDay()]}
                </span>
              </div>
            );
          })}
        </div>
      </section>

      {/* Weak topics to revise */}
      <Card title="Needs revision" className="md:col-span-2 lg:col-span-3"
        icon={<svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth={2}><path d="M12 9v4M12 17h.01M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z" /></svg>}>
        {data.weak_topics.length === 0 ? (
          <p className="text-sm text-muted">No weak topics. Topics scoring under 50% in a quiz show up here.</p>
        ) : (
          <ul className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
            {data.weak_topics.map((t) => (
              <li key={t.topic_id}>
                <Link href={topicHref(t)} className="flex items-center justify-between gap-3 rounded-2xl bg-canvas px-3 py-2 text-sm hover:ring-1 hover:ring-lavender">
                  <span className="min-w-0"><span className="block truncate font-medium">{t.title}</span>
                    <span className="block truncate text-xs text-muted">{t.exam_name}</span></span>
                  <span className="shrink-0 rounded-full bg-accent px-2 py-0.5 text-xs">{stageLabel(t.stage)}</span>
                </Link>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}
