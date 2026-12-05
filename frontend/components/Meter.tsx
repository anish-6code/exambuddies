/** A progress bar like a usage meter: fills up as the student gets ready. */
export function meterColor(value: number): string {
  if (value >= 0.7) return "bg-emerald-400";
  if (value >= 0.4) return "bg-amber-400";
  return "bg-red-400";
}

export default function Meter({
  value,
  label,
  size = "md",
}: {
  value: number; // 0-1
  label?: string;
  size?: "sm" | "md" | "lg";
}) {
  const pct = Math.round(Math.max(0, Math.min(1, value)) * 100);
  const height = size === "lg" ? "h-3" : size === "sm" ? "h-1.5" : "h-2";
  return (
    <div
      role="meter"
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={pct}
      aria-label={label ?? "Readiness"}
      className={`w-full overflow-hidden rounded-full bg-white/10 ${height}`}
    >
      <div className={`${height} rounded-full transition-[width] duration-500 ${meterColor(value)}`} style={{ width: `${pct}%` }} />
    </div>
  );
}
