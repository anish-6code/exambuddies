"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import {
  addTopics,
  daysUntil,
  deleteTopic,
  getExam,
  uploadDocument,
  type ExamDetail,
  type Topic,
} from "@/lib/api";

function groupByUnit(topics: Topic[]): [string, Topic[]][] {
  const groups = new Map<string, Topic[]>();
  for (const t of topics) {
    const key = t.unit || "Topics";
    groups.set(key, [...(groups.get(key) ?? []), t]);
  }
  return [...groups.entries()];
}

export default function ExamPage() {
  const { id } = useParams<{ id: string }>();
  const examId = Number(id);
  const fileRef = useRef<HTMLInputElement>(null);
  const [data, setData] = useState<ExamDetail | null>(null);
  const [newTopics, setNewTopics] = useState("");
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    getExam(examId).then(setData).catch((e: Error) => setError(e.message));
  }, [examId]);

  useEffect(load, [load]);

  async function handleAddTopics() {
    if (!newTopics.trim()) return;
    try {
      await addTopics(examId, newTopics);
      setNewTopics("");
      load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not add topics.");
    }
  }

  async function handleDelete(topicId: number) {
    await deleteTopic(topicId).catch(() => undefined);
    load();
  }

  async function handleUpload(file: File | undefined) {
    if (!file) return;
    setUploading(true);
    setError(null);
    try {
      const doc = await uploadDocument(file, "book", examId);
      if (doc.status === "failed") setError(`${doc.filename}: ${doc.error}`);
      load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Upload failed.");
    } finally {
      setUploading(false);
      if (fileRef.current) fileRef.current.value = "";
    }
  }

  if (error && !data) return <p className="text-red-300">{error}</p>;
  if (!data) return <p className="text-muted">Loading...</p>;

  const days = daysUntil(data.exam.exam_date);
  const books = data.documents.filter((d) => d.kind === "pdf");

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <Link href="/exams" className="text-sm text-muted hover:text-foreground">&larr; All exams</Link>
          <h1 className="mt-1 text-3xl font-semibold tracking-tight">{data.exam.name}</h1>
          <p className="text-muted">
            {data.exam.subject || "No subject"}
            {days !== null && ` · ${days > 0 ? `${days} days left` : days === 0 ? "exam today" : "exam done"}`}
          </p>
        </div>
      </div>

      {error && <p role="alert" className="rounded-lg border border-red-500/40 bg-red-500/10 px-3 py-2 text-sm text-red-200">{error}</p>}

      <div className="grid gap-6 lg:grid-cols-[1.3fr_1fr]">
        <section className="space-y-4 rounded-xl border border-border bg-surface p-5">
          <h2 className="font-semibold">Topics ({data.topics.length})</h2>
          {data.topics.length === 0 && <p className="text-sm text-muted">No topics yet. Add some below.</p>}
          {groupByUnit(data.topics).map(([unit, topics]) => (
            <div key={unit}>
              <h3 className="mb-1 text-xs font-medium uppercase tracking-wide text-muted">{unit}</h3>
              <ul className="divide-y divide-border">
                {topics.map((t) => (
                  <li key={t.id} className="group flex items-center justify-between py-2">
                    <span>{t.title}</span>
                    <button onClick={() => handleDelete(t.id)} aria-label={`Delete ${t.title}`}
                      className="text-sm text-muted opacity-0 hover:text-red-300 group-hover:opacity-100 focus:opacity-100">
                      Remove
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          ))}
          <div className="space-y-2 border-t border-border pt-4">
            <textarea value={newTopics} onChange={(e) => setNewTopics(e.target.value)} rows={3}
              placeholder="Add topics, one per line"
              className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm" />
            <button onClick={handleAddTopics} className="rounded-lg border border-border px-4 py-1.5 text-sm hover:border-accent">
              Add topics
            </button>
          </div>
        </section>

        <section className="space-y-4 rounded-xl border border-border bg-surface p-5">
          <h2 className="font-semibold">Textbooks</h2>
          <p className="text-sm text-muted">Upload the PDF of your textbook. ExamBuddies reads its index to find each topic.</p>
          <ul className="space-y-2">
            {books.map((d) => (
              <li key={d.id} className="rounded-lg border border-border px-3 py-2 text-sm">
                <div className="font-medium">{d.filename}</div>
                <div className={d.status === "failed" ? "text-red-300" : "text-muted"}>
                  {d.status === "failed" ? d.error : `${d.pages} pages`}
                </div>
              </li>
            ))}
          </ul>
          <button onClick={() => fileRef.current?.click()} disabled={uploading}
            className="w-full rounded-lg border-2 border-dashed border-border px-4 py-6 text-sm text-muted hover:border-accent/60 disabled:opacity-50">
            {uploading ? "Reading the book..." : "Upload textbook PDF"}
          </button>
          <input ref={fileRef} type="file" accept=".pdf" className="hidden" onChange={(e) => handleUpload(e.target.files?.[0])} />
        </section>
      </div>
    </div>
  );
}
