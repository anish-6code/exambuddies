"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { createExam, daysLabel, daysUntil, listExams, type Exam } from "@/lib/api";

/** yyyy-mm-dd in local time */
function isoLocal(d: Date): string {
  const p = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
}

/** Allowed exam dates: from today up to 2 years ahead (same rule as the API). */
function dateBounds() {
  const today = new Date();
  const max = new Date(today);
  max.setFullYear(today.getFullYear() + 2);
  if (max.getDate() !== today.getDate()) max.setDate(0); // Feb 29 -> Feb 28
  return { min: isoLocal(today), max: isoLocal(max) };
}

function validate(name: string, examDate: string, taken: string[] = []): { name?: string; examDate?: string } {
  const errors: { name?: string; examDate?: string } = {};
  const clean = name.replace(/\s+/g, " ").trim();
  if (!clean) errors.name = "Give the exam a name.";
  else if (clean.length < 2) errors.name = "The name needs at least 2 characters.";
  else if (clean.length > 120) errors.name = "Keep the name under 120 characters.";
  else if (taken.includes(clean.toLowerCase())) errors.name = "You already have an exam with this name.";
  if (examDate) {
    const { min, max } = dateBounds();
    if (!/^\d{4}-\d{2}-\d{2}$/.test(examDate)) errors.examDate = "Pick a valid date.";
    else if (examDate < min) errors.examDate = "The exam date can't be in the past.";
    else if (examDate > max) errors.examDate = "Pick a date within the next 2 years.";
  }
  return errors;
}

/** Roughly how many topics the pasted text holds (the server does the real parsing). */
function countTopics(text: string): number {
  return text.split("\n").map((l) => l.trim())
    .filter((l) => l && !/^(unit|module|chapter|part)\b[^,;]*$/i.test(l))
    .reduce((n, l) => n + l.replace(/^(unit|module|chapter|part)[^:]*:/i, "").split(/[;,]/).filter((p) => p.trim().length >= 2).length, 0);
}

export default function ExamsPage() {
  const router = useRouter();
  const [exams, setExams] = useState<Exam[] | null>(null);
  const [name, setName] = useState("");
  const [subject, setSubject] = useState("");
  const [examDate, setExamDate] = useState("");
  const [topicsText, setTopicsText] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [fieldErrors, setFieldErrors] = useState<{ name?: string; examDate?: string }>({});
  const invalid = Object.keys(fieldErrors).length > 0;
  const taken = (exams ?? []).map((x) => x.name.toLowerCase());
  const topicCount = countTopics(topicsText);

  // Dates are worked out in event handlers, not during render (Next.js prerenders this page)
  function check() {
    const errors = validate(name, examDate, taken);
    setFieldErrors(errors);
    return errors;
  }

  /** Re-check one field and leave the other's message as it is. */
  function checkField(field: "name" | "examDate", nextName: string, nextDate: string) {
    const message = validate(nextName, nextDate, taken)[field];
    setFieldErrors((prev) => {
      const next = { ...prev };
      if (message) next[field] = message;
      else delete next[field];
      return next;
    });
  }

  function setDateLimits(input: HTMLInputElement) {
    const { min, max } = dateBounds();
    input.min = min;
    input.max = max;
  }

  useEffect(() => {
    listExams().then(setExams).catch((e: Error) => setError(e.message));
  }, []);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (Object.keys(check()).length > 0) return;
    setSaving(true);
    setError(null);
    try {
      const exam = await createExam({ name: name.trim(), subject: subject.trim(), exam_date: examDate || null, topics_text: topicsText });
      router.push(`/exams/${exam.id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not create the exam.");
      setSaving(false);
    }
  }

  return (
    <div className="space-y-8">
      <div>
        <h1 className="text-3xl font-semibold tracking-tight">Your exams</h1>
        <p className="mt-2 text-muted">Create an exam, paste your syllabus topics, then upload your textbook.</p>
      </div>

      <div className="grid gap-6 lg:grid-cols-[1fr_1.2fr]">
        <form onSubmit={submit} noValidate className="space-y-4 rounded-xl border border-border bg-surface p-5">
          <h2 className="font-semibold">New exam</h2>
          <label className="block space-y-1">
            <span className="text-sm text-muted">Exam name</span>
            <input required maxLength={120} value={name} onChange={(e) => { setName(e.target.value); if (fieldErrors.name) checkField("name", e.target.value, examDate); }}
              onBlur={() => checkField("name", name, examDate)}
              placeholder="DBMS End Semester" aria-invalid={!!fieldErrors.name}
              className={`w-full rounded-lg border bg-background px-3 py-2 outline-none focus:border-lavender ${fieldErrors.name ? "border-red-400" : "border-border"}`} />
            {fieldErrors.name && <span className="text-xs text-red-600">{fieldErrors.name}</span>}
          </label>
          <div className="grid gap-4 sm:grid-cols-2">
            <label className="block space-y-1">
              <span className="text-sm text-muted">Subject</span>
              <input value={subject} maxLength={80} onChange={(e) => setSubject(e.target.value)} placeholder="Database Systems"
                className="w-full rounded-lg border bg-background px-3 py-2 outline-none focus:border-lavender border-border" />
            </label>
            <label className="block space-y-1">
              <span className="text-sm text-muted">Exam date</span>
              <input type="date" value={examDate}
                onFocus={(e) => setDateLimits(e.currentTarget)} onPointerDown={(e) => setDateLimits(e.currentTarget)}
                onChange={(e) => { setExamDate(e.target.value); checkField("examDate", name, e.target.value); }}
                aria-invalid={!!fieldErrors.examDate}
                className={`w-full rounded-lg border bg-background px-3 py-2 outline-none focus:border-lavender ${fieldErrors.examDate ? "border-red-400" : "border-border"}`} />
              {fieldErrors.examDate
                ? <span className="text-xs text-red-600">{fieldErrors.examDate}</span>
                : <span className="text-xs text-muted">Within the next 2 years (optional)</span>}
            </label>
          </div>
          <label className="block space-y-1">
            <span className="text-sm text-muted">Topics (one per line, or paste your syllabus)</span>
            <textarea value={topicsText} maxLength={20000} onChange={(e) => setTopicsText(e.target.value)} rows={7}
              placeholder={"Unit 1: Introduction\nDatabase architecture\nER model, keys\nUnit 2: Design\nNormalization"}
              className="w-full rounded-lg border bg-background px-3 py-2 outline-none focus:border-lavender border-border font-mono text-sm" />
            <span className="text-xs text-muted">
              {topicsText.trim() ? `About ${topicCount} topic${topicCount === 1 ? "" : "s"} found` : "Optional: you can also add topics later"}
            </span>
          </label>
          <button disabled={saving || invalid} className="w-full rounded-lg bg-accent px-4 py-2.5 font-medium text-black hover:opacity-90 disabled:opacity-40">
            {saving ? "Creating..." : "Create exam"}
          </button>
          {error && <p role="alert" className="text-sm text-red-600">{error}</p>}
        </form>

        <div className="space-y-3">
          {exams === null && !error && <p className="text-muted">Loading...</p>}
          {exams?.length === 0 && (
            <p className="rounded-xl border border-dashed border-border p-6 text-center text-muted">
              No exams yet. Create your first one.
            </p>
          )}
          {exams?.map((exam) => {
            const days = daysUntil(exam.exam_date);
            return (
              <Link key={exam.id} href={`/exams/${exam.id}`}
                className="flex items-center justify-between rounded-xl border border-border bg-surface p-4 hover:border-lavender/70">
                <div>
                  <div className="font-medium">{exam.name}</div>
                  <div className="text-sm text-muted">{exam.subject || "No subject"}</div>
                </div>
                {days !== null && (
                  <span className={`rounded-full px-3 py-1 text-sm ${days >= 0 && days <= 7 ? "bg-accent font-medium text-foreground" : "bg-lavender/10 text-lavender"}`}>
                    {daysLabel(days)}
                  </span>
                )}
              </Link>
            );
          })}
        </div>
      </div>
    </div>
  );
}
