"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import {
  addTopics,
  daysUntil,
  deleteTopic,
  getExam,
  getMappings,
  getProgress,
  mapTopics,
  uploadDocument,
  type ExamDetail,
  type ExamProgress,
  type MappingRow,
} from "@/lib/api";
import ReadinessPanel from "@/components/ReadinessPanel";
import TopicRow from "./TopicRow";

function groupByUnit(rows: MappingRow[]): [string, MappingRow[]][] {
  const groups = new Map<string, MappingRow[]>();
  for (const r of rows) {
    const key = r.unit || "Topics";
    groups.set(key, [...(groups.get(key) ?? []), r]);
  }
  return [...groups.entries()];
}

export default function ExamPage() {
  const { id } = useParams<{ id: string }>();
  const examId = Number(id);
  const fileRef = useRef<HTMLInputElement>(null);
  const [data, setData] = useState<ExamDetail | null>(null);
  const [rows, setRows] = useState<MappingRow[]>([]);
  const [progress, setProgress] = useState<ExamProgress | null>(null);
  const [warnings, setWarnings] = useState<string[]>([]);
  const [mapping, setMapping] = useState(false);
  const [newTopics, setNewTopics] = useState("");
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    Promise.all([getExam(examId), getMappings(examId), getProgress(examId)])
      .then(([exam, m, p]) => {
        setData(exam);
        setRows(m.rows);
        setProgress(p);
      })
      .catch((e: Error) => setError(e.message));
  }, [examId]);

  async function handleMap(rebuild: boolean) {
    setMapping(true);
    setError(null);
    try {
      const res = await mapTopics(examId, rebuild);
      setRows(res.rows);
      setWarnings(res.warnings);
      getProgress(examId).then(setProgress).catch(() => undefined);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not find the topics.");
    } finally {
      setMapping(false);
    }
  }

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
  const topicProgress = new Map(progress?.topic_progress.map((t) => [t.topic_id, t]));
  const books = data.documents.filter((d) => d.kind === "pdf" && d.status === "parsed");
  const unmapped = rows.filter((r) => !r.mapping).length;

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

      {progress && progress.topics > 0 && <ReadinessPanel examId={examId} progress={progress} />}

      {error && <p role="alert" className="rounded-lg border border-red-500/40 bg-red-500/10 px-3 py-2 text-sm text-red-200">{error}</p>}

      <div className="grid gap-6 lg:grid-cols-[1.3fr_1fr]">
        <section className="space-y-4 rounded-xl border border-border bg-surface p-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="font-semibold">Topics ({rows.length})</h2>
            {books.length > 0 && rows.length > 0 && (
              <div className="flex gap-2">
                {unmapped > 0 && (
                  <button onClick={() => handleMap(false)} disabled={mapping}
                    className="rounded-md bg-accent px-3 py-1.5 text-sm font-medium text-black hover:opacity-90 disabled:opacity-50">
                    {mapping ? "Reading your book..." : `Find ${unmapped} topic${unmapped > 1 ? "s" : ""} in my book`}
                  </button>
                )}
                {unmapped === 0 && (
                  <button onClick={() => handleMap(true)} disabled={mapping}
                    className="rounded-md border border-border px-3 py-1.5 text-sm hover:border-accent disabled:opacity-50">
                    {mapping ? "Searching again..." : "Search again"}
                  </button>
                )}
              </div>
            )}
          </div>
          {books.length === 0 && rows.length > 0 && (
            <p className="text-sm text-muted">Upload your textbook to find these topics in it.</p>
          )}
          {warnings.map((w) => (
            <p key={w} className="rounded-lg border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-sm text-amber-100">{w}</p>
          ))}
          {rows.length === 0 && <p className="text-sm text-muted">No topics yet. Add some below.</p>}
          {groupByUnit(rows).map(([unit, unitRows]) => (
            <div key={unit}>
              <h3 className="mb-1 text-xs font-medium uppercase tracking-wide text-muted">{unit}</h3>
              <ul className="divide-y divide-border">
                {unitRows.map((r) => (
                  <TopicRow
                    key={`${r.topic_id}-${r.mapping?.id ?? "none"}-${r.printed_start}-${r.printed_end}`}
                    examId={examId}
                    row={r}
                    progress={topicProgress.get(r.topic_id)}
                    books={books}
                    onChange={(updated) => setRows((all) => all.map((x) => (x.topic_id === updated.topic_id ? updated : x)))}
                    onDelete={() => handleDelete(r.topic_id)}
                  />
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
