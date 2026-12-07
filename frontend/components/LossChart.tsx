"use client";

import { useState } from "react";

const W = 320;
const H = 120;
const PAD = { top: 18, right: 12, bottom: 22, left: 12 };

/** Training loss per epoch: one line, with a crosshair that snaps to the nearest epoch. */
export default function LossChart({ loss }: { loss: number[] }) {
  const [hover, setHover] = useState<number | null>(null);
  if (loss.length < 2) return null;

  const max = Math.max(...loss);
  const min = Math.min(...loss, 0);
  const x = (i: number) => PAD.left + (i / (loss.length - 1)) * (W - PAD.left - PAD.right);
  const y = (v: number) => PAD.top + (1 - (v - min) / (max - min || 1)) * (H - PAD.top - PAD.bottom);
  const path = loss.map((v, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(v).toFixed(1)}`).join("");
  const last = loss.length - 1;

  function move(e: React.PointerEvent<SVGRectElement>) {
    const box = e.currentTarget.getBoundingClientRect();
    const rel = ((e.clientX - box.left) / box.width) * W;
    const i = Math.round(((rel - PAD.left) / (W - PAD.left - PAD.right)) * last);
    setHover(Math.max(0, Math.min(last, i)));
  }

  return (
    <figure className="relative">
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img"
        aria-label={`Training loss fell from ${loss[0]} in epoch 1 to ${loss[last]} in epoch ${loss.length}`}>
        <line x1={PAD.left} x2={W - PAD.right} y1={H - PAD.bottom} y2={H - PAD.bottom} stroke="var(--border)" />
        <path d={path} fill="none" stroke="var(--lavender)" strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" />
        <circle cx={x(0)} cy={y(loss[0])} r={4} fill="var(--lavender)" stroke="var(--surface)" strokeWidth={2} />
        <circle cx={x(last)} cy={y(loss[last])} r={4} fill="var(--lavender)" stroke="var(--surface)" strokeWidth={2} />
        <text x={x(0) + 8} y={y(loss[0]) - 6} fontSize={10} fill="var(--foreground)">{loss[0].toFixed(2)}</text>
        <text x={x(last)} y={y(loss[last]) - 8} fontSize={10} textAnchor="end" fill="var(--foreground)">
          {loss[last].toFixed(2)}
        </text>
        <text x={PAD.left} y={H - 6} fontSize={10} fill="var(--muted)">Epoch 1</text>
        <text x={W - PAD.right} y={H - 6} fontSize={10} textAnchor="end" fill="var(--muted)">Epoch {loss.length}</text>
        {hover !== null && (
          <>
            <line x1={x(hover)} x2={x(hover)} y1={PAD.top - 6} y2={H - PAD.bottom} stroke="var(--muted)" strokeWidth={1} />
            <circle cx={x(hover)} cy={y(loss[hover])} r={4} fill="var(--lavender)" stroke="var(--surface)" strokeWidth={2} />
          </>
        )}
        <rect x={0} y={0} width={W} height={H} fill="transparent"
          onPointerMove={move} onPointerLeave={() => setHover(null)} />
      </svg>
      {hover !== null && (
        <div className="pointer-events-none absolute top-0 rounded-lg border border-border bg-surface px-2 py-1 text-xs shadow-sm"
          style={{ left: `${Math.min(70, (x(hover) / W) * 100)}%` }}>
          <b>{loss[hover].toFixed(3)}</b> <span className="text-muted">loss · epoch {hover + 1}</span>
        </div>
      )}
    </figure>
  );
}
