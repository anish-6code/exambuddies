"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { createExam, daysUntil, listExams, type Exam } from "@/lib/api";

export default function ExamsPage() {
  const router = useRouter();
  const [exams, setExams] = useState<Exam[] | null>(null);
  const [name, setName] = useState("");
  const [subject, setSubject] = useState("");
  const [examDate, setExamDate] = useState("");
  const [topicsText, setTopicsText] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    listExams().then(setExams).catch((e: Error) => setError(e.message));
  }, []);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true);
    setError(null);
    try {
      const exam = await createExam({ name, subject, exam_date: examDate || null, topics_text: topicsText });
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
        <form onSubmit={submit} className="space-y-4 rounded-xl border border-border bg-surface p-5">
          <h2 className="font-semibold">New exam</h2>
          <label className="block space-y-1">
            <span className="text-sm text-muted">Exam name</span>
            <input required value={name} onChange={(e) => setName(e.target.value)} placeholder="DBMS End Semester"
              className="w-full rounded-lg border border-border bg-background px-3 py-2" />
          </label>
          <div className="grid gap-4 sm:grid-cols-2">
            <label className="block space-y-1">
              <span className="text-sm text-muted">Subject</span>
              <input value={subject} onChange={(e) => setSubject(e.target.value)} placeholder="Database Systems"
                className="w-full rounded-lg border border-border bg-background px-3 py-2" />
            </label>
            <label className="block space-y-1">
              <span className="text-sm text-muted">Exam date</span>
              <input type="date" value={examDate} onChange={(e) => setExamDate(e.target.value)}
                className="w-full rounded-lg border border-border bg-background px-3 py-2 [color-scheme:dark]" />
            </label>
          </div>
          <label className="block space-y-1">
            <span className="text-sm text-muted">Topics (one per line, or paste your syllabus)</span>
            <textarea value={topicsText} onChange={(e) => setTopicsText(e.target.value)} rows={7}
              placeholder={"Unit 1: Introduction\nDatabase architecture\nER model, keys\nUnit 2: Design\nNormalization"}
              className="w-full rounded-lg border border-border bg-background px-3 py-2 font-mono text-sm" />
          </label>
          <button disabled={saving} className="w-full rounded-lg bg-accent px-4 py-2.5 font-medium text-black hover:opacity-90 disabled:opacity-40">
            {saving ? "Creating..." : "Create exam"}
          </button>
          {error && <p role="alert" className="text-sm text-red-300">{error}</p>}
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
                className="flex items-center justify-between rounded-xl border border-border bg-surface p-4 hover:border-accent/60">
                <div>
                  <div className="font-medium">{exam.name}</div>
                  <div className="text-sm text-muted">{exam.subject || "No subject"}</div>
                </div>
                {days !== null && (
                  <span className={`rounded-full px-3 py-1 text-sm ${days <= 7 ? "bg-amber-500/15 text-amber-200" : "bg-white/5 text-muted"}`}>
                    {days > 0 ? `${days} days left` : days === 0 ? "Today" : "Done"}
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
