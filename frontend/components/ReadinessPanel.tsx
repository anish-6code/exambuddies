import Link from "next/link";
import Meter from "@/components/Meter";
import { daysLabel, formatMinutes, type ExamProgress } from "@/lib/api";

const pct = (v: number) => `${Math.round(v * 100)}%`;

/** The exam's "completed box": overall readiness, each unit, and what to fix first. */
export default function ReadinessPanel({ examId, progress }: { examId: number; progress: ExamProgress }) {
  const titles = new Map(progress.topic_progress.map((t) => [t.topic_id, t]));
  const next = progress.next_topic !== null ? titles.get(progress.next_topic) : undefined;
  const days = daysLabel(progress.days_left);

  return (
    <section aria-label="Readiness" className="space-y-5 rounded-xl border border-border bg-surface p-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 className="text-sm font-medium text-muted">Exam readiness</h2>
          <div className="text-4xl font-semibold tracking-tight">{pct(progress.readiness)}</div>
        </div>
        <div className="flex flex-wrap gap-x-5 gap-y-1 text-sm text-muted">
          <span><b className="text-foreground">{progress.done}</b> of {progress.topics} topics done</span>
          <span><b className="text-foreground">{formatMinutes(progress.minutes)}</b> focused</span>
          {days && <span><b className="text-foreground">{days}</b></span>}
        </div>
      </div>
      <Meter value={progress.readiness} size="lg" label="Exam readiness" />

      {progress.units.length > 1 && (
        <div className="grid gap-3 sm:grid-cols-2">
          {progress.units.map((u) => (
            <div key={u.unit} className="space-y-1">
              <div className="flex justify-between gap-2 text-sm">
                <span className="truncate">{u.unit}</span>
                <span className="shrink-0 text-muted">{u.done}/{u.topics} · {pct(u.readiness)}</span>
              </div>
              <Meter value={u.readiness} size="sm" label={`${u.unit} readiness`} />
            </div>
          ))}
        </div>
      )}

      {(progress.weak.length > 0 || next) && (
        <div className="flex flex-wrap items-start gap-4 border-t border-border pt-4 text-sm">
          {next && (
            <Link href={`/exams/${examId}/topics/${next.topic_id}`}
              className="rounded-lg bg-accent px-4 py-2 font-medium text-black hover:opacity-90">
              Study next: {next.title}
            </Link>
          )}
          {progress.weak.length > 0 && (
            <div className="min-w-0 flex-1">
              <div className="text-xs font-medium uppercase tracking-wide text-red-600">Weak topics</div>
              <div className="mt-1 flex flex-wrap gap-1.5">
                {progress.weak.map((id) => {
                  const t = titles.get(id)!;
                  return (
                    <Link key={id} href={`/exams/${examId}/topics/${id}`}
                      className="rounded-md border border-red-500/40 bg-red-500/10 px-2 py-0.5 text-red-700 hover:bg-red-500/20">
                      {t.title} · {pct(t.recall ?? 0)} recall
                    </Link>
                  );
                })}
              </div>
            </div>
          )}
        </div>
      )}
    </section>
  );
}
