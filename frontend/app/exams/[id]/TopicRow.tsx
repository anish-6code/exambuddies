"use client";

import Link from "next/link";
import { useState } from "react";
import { updateMapping, type DocumentInfo, type MappingRow } from "@/lib/api";

function Badge({ row }: { row: MappingRow }) {
  const m = row.mapping;
  if (!m) return <span className="rounded-full bg-white/5 px-2 py-0.5 text-xs text-muted">No pages yet</span>;
  if (m.confirmed) return <span className="rounded-full bg-emerald-500/15 px-2 py-0.5 text-xs text-emerald-200">Confirmed</span>;
  if (m.confidence >= 0.75) return <span className="rounded-full bg-sky-500/15 px-2 py-0.5 text-xs text-sky-200">Good match</span>;
  return <span className="rounded-full bg-amber-500/15 px-2 py-0.5 text-xs text-amber-200">Please check</span>;
}

export default function TopicRow({
  examId,
  row,
  books,
  onChange,
  onDelete,
}: {
  examId: number;
  row: MappingRow;
  books: DocumentInfo[];
  onChange: (row: MappingRow) => void;
  onDelete: () => void;
}) {
  const [editing, setEditing] = useState(false);
  const [start, setStart] = useState(String(row.printed_start ?? ""));
  const [end, setEnd] = useState(String(row.printed_end ?? ""));
  const [bookId, setBookId] = useState(row.mapping?.document_id ?? books[0]?.id);
  const [error, setError] = useState<string | null>(null);

  async function save(body: Parameters<typeof updateMapping>[1]) {
    setError(null);
    try {
      onChange(await updateMapping(row.topic_id, body));
      setEditing(false);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not save.");
    }
  }

  return (
    <li className="space-y-2 py-3">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <div className="font-medium">{row.topic_title}</div>
          <div className="text-sm text-muted">
            {row.mapping
              ? `p. ${row.printed_start}–${row.printed_end}${row.section_title ? ` · ${row.section_title}` : ""}${
                  books.length > 1 && row.document_name ? ` · ${row.document_name}` : ""
                }`
              : "Pages not set"}
          </div>
        </div>
        <div className="flex items-center gap-2">
          <Badge row={row} />
          {row.mapping && (
            <Link href={`/exams/${examId}/topics/${row.topic_id}`}
              className="rounded-md bg-accent px-3 py-1 text-sm font-medium text-black hover:opacity-90">
              Study
            </Link>
          )}
        </div>
      </div>

      {!editing && (
        <div className="flex gap-3 text-sm text-muted">
          {row.mapping && !row.mapping.confirmed && (
            <button onClick={() => save({ confirmed: true })} className="hover:text-foreground">Looks right</button>
          )}
          {books.length > 0 && (
            <button onClick={() => setEditing(true)} className="hover:text-foreground">
              {row.mapping ? "Change pages" : "Set pages"}
            </button>
          )}
          <button onClick={onDelete} className="hover:text-red-300">Remove</button>
        </div>
      )}

      {editing && (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            save({ document_id: bookId, printed_start: Number(start), printed_end: Number(end), confirmed: true });
          }}
          className="flex flex-wrap items-center gap-2 text-sm"
        >
          {books.length > 1 && (
            <select value={bookId} onChange={(e) => setBookId(Number(e.target.value))}
              className="rounded-md border border-border bg-background px-2 py-1">
              {books.map((b) => <option key={b.id} value={b.id}>{b.filename}</option>)}
            </select>
          )}
          <label className="flex items-center gap-1">
            Pages
            <input required type="number" min={1} value={start} onChange={(e) => setStart(e.target.value)}
              className="w-20 rounded-md border border-border bg-background px-2 py-1" aria-label="Start page" />
          </label>
          <span>to</span>
          <input required type="number" min={1} value={end} onChange={(e) => setEnd(e.target.value)}
            className="w-20 rounded-md border border-border bg-background px-2 py-1" aria-label="End page" />
          <button className="rounded-md border border-accent px-3 py-1 hover:bg-accent/15">Save</button>
          <button type="button" onClick={() => setEditing(false)} className="text-muted hover:text-foreground">Cancel</button>
        </form>
      )}
      {error && <p role="alert" className="text-sm text-red-300">{error}</p>}
    </li>
  );
}
