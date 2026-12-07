import { STAGES, type Stage } from "@/lib/api";

/** The five steps of a topic, with the current one highlighted. */
export default function StageTracker({ stage }: { stage: Stage }) {
  const current = STAGES.findIndex((s) => s.value === stage);
  return (
    <ol className="grid grid-cols-5 gap-2" aria-label="Topic steps">
      {STAGES.map((s, i) => {
        const done = i < current || stage === "done";
        const now = i === current && stage !== "done";
        return (
          <li key={s.value} aria-current={now ? "step" : undefined}
            className={`rounded-2xl p-3 ${now ? "bg-charcoal text-white" : done ? "bg-lavender-soft/50" : "bg-surface"}`}>
            <div className="flex items-center gap-2">
              <span className={`grid h-6 w-6 shrink-0 place-items-center rounded-full text-xs font-semibold ${
                now ? "bg-accent text-charcoal" : done ? "bg-lavender text-white" : "bg-canvas text-muted"}`}>
                {done ? "✓" : i + 1}
              </span>
              <span className="truncate text-sm font-medium">{s.label}</span>
            </div>
            <p className={`mt-1 hidden text-xs sm:block ${now ? "text-white/70" : "text-muted"}`}>{s.hint}</p>
          </li>
        );
      })}
    </ol>
  );
}
