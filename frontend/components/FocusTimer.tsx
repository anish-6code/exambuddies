"use client";

import { useEffect, useRef, useState } from "react";
import { endSession, startSession } from "@/lib/api";

const PRESETS = [
  { minutes: 25, label: "25 min" },
  { minutes: 50, label: "50 min" },
  { minutes: 90, label: "90 min" },
  { minutes: 120, label: "2 hours" },
];

function beep() {
  try {
    const ctx = new AudioContext();
    [0, 0.35, 0.7].forEach((t) => {
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.frequency.value = 880;
      gain.gain.setValueAtTime(0.2, ctx.currentTime + t);
      gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + t + 0.3);
      osc.connect(gain).connect(ctx.destination);
      osc.start(ctx.currentTime + t);
      osc.stop(ctx.currentTime + t + 0.3);
    });
  } catch {
    /* sound is optional */
  }
}

function fmt(ms: number) {
  const total = Math.max(0, Math.ceil(ms / 1000));
  const h = Math.floor(total / 3600);
  const m = Math.floor((total % 3600) / 60);
  const s = total % 60;
  const mm = String(m).padStart(2, "0");
  const ss = String(s).padStart(2, "0");
  return h ? `${h}:${mm}:${ss}` : `${mm}:${ss}`;
}

type Phase = "idle" | "running" | "paused";

/**
 * Focus timer. Time is measured from timestamps, so it stays correct even when the
 * browser slows down timers in a background tab. Calls onFinish when the block ends
 * (or the student stops early) with the minutes actually focused.
 */
export default function FocusTimer({ topicId, onFinish }: { topicId: number; onFinish: (minutes: number) => void }) {
  const [minutes, setMinutes] = useState(25);
  const [phase, setPhase] = useState<Phase>("idle");
  const [remaining, setRemaining] = useState(25 * 60_000);
  const [error, setError] = useState<string | null>(null);
  const endAt = useRef(0); // when the block ends, while running
  const focused = useRef(0); // ms focused before the current run
  const runStart = useRef(0); // when the current run started
  const sessionId = useRef<number | null>(null);

  const focusedMs = () => focused.current + (phase === "running" ? Date.now() - runStart.current : 0);

  async function finish(early: boolean) {
    const ms = early ? focusedMs() : minutes * 60_000;
    const mins = Math.round(ms / 60_000);
    setPhase("idle");
    setRemaining(minutes * 60_000);
    focused.current = 0;
    document.title = "ExamBuddies";
    if (!early) beep();
    if (sessionId.current !== null) {
      await endSession(sessionId.current, mins).catch(() => undefined);
      sessionId.current = null;
    }
    onFinish(mins);
  }

  useEffect(() => {
    if (phase !== "running") return;
    const id = setInterval(() => {
      const left = endAt.current - Date.now();
      setRemaining(left);
      document.title = `${fmt(left)} · ExamBuddies`;
      if (left <= 0) {
        clearInterval(id);
        void finish(false);
      }
    }, 500);
    return () => clearInterval(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- finish reads refs; restarting the interval each render is not wanted
  }, [phase]);

  useEffect(() => () => { document.title = "ExamBuddies"; }, []);

  async function start() {
    setError(null);
    try {
      const s = await startSession(topicId, minutes);
      sessionId.current = s.id;
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not start the session.");
      return;
    }
    focused.current = 0;
    runStart.current = Date.now();
    endAt.current = Date.now() + minutes * 60_000;
    setRemaining(minutes * 60_000);
    setPhase("running");
  }

  function pause() {
    focused.current += Date.now() - runStart.current;
    setRemaining(endAt.current - Date.now());
    setPhase("paused");
  }

  function resume() {
    runStart.current = Date.now();
    endAt.current = Date.now() + remaining;
    setPhase("running");
  }

  const total = minutes * 60_000;
  const progress = phase === "idle" ? 0 : 1 - remaining / total;

  return (
    <section className="space-y-4 rounded-xl border border-border bg-surface p-5" aria-label="Focus timer">
      <div className="flex items-center justify-between">
        <h2 className="font-semibold">Focus timer</h2>
        {phase !== "idle" && <span className="text-xs text-muted">{phase === "paused" ? "Paused" : "Focusing"}</span>}
      </div>

      <div className="text-center">
        <div className="font-mono text-5xl font-semibold tabular-nums" role="timer" aria-live="off">
          {fmt(phase === "idle" ? total : remaining)}
        </div>
        <div className="mt-3 h-1.5 overflow-hidden rounded-full bg-background">
          <div className="h-full rounded-full bg-accent transition-[width] duration-500" style={{ width: `${progress * 100}%` }} />
        </div>
      </div>

      {phase === "idle" && (
        <div className="flex flex-wrap justify-center gap-1.5">
          {PRESETS.map((p) => (
            <button key={p.minutes} onClick={() => { setMinutes(p.minutes); setRemaining(p.minutes * 60_000); }}
              className={`rounded-md border px-2.5 py-1 text-sm ${
                minutes === p.minutes ? "border-lavender bg-lavender/15" : "border-border text-muted hover:text-foreground"
              }`}>
              {p.label}
            </button>
          ))}
        </div>
      )}

      <div className="flex gap-2">
        {phase === "idle" && (
          <button onClick={start} className="flex-1 rounded-lg bg-accent px-4 py-2 font-medium text-black hover:opacity-90">
            Start focusing
          </button>
        )}
        {phase === "running" && (
          <button onClick={pause} className="flex-1 rounded-lg border border-border px-4 py-2 hover:border-lavender">Pause</button>
        )}
        {phase === "paused" && (
          <button onClick={resume} className="flex-1 rounded-lg bg-accent px-4 py-2 font-medium text-black hover:opacity-90">Resume</button>
        )}
        {phase !== "idle" && (
          <button onClick={() => finish(true)} className="flex-1 rounded-lg border border-border px-4 py-2 text-sm hover:border-lavender">
            Done, quiz me
          </button>
        )}
      </div>
      <p className="text-xs text-muted">When the time is up you get a short recall quiz on this topic.</p>
      {error && <p role="alert" className="text-sm text-red-600">{error}</p>}
    </section>
  );
}
