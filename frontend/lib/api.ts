export const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export type DocType = "book" | "slides" | "notes" | "past_paper";
export type Style = "bullets" | "simple" | "story" | "exam";
export type Marks = 2 | 5 | 10;

export interface DocumentInfo {
  id: number;
  filename: string;
  kind: "pptx" | "pdf";
  doc_type: DocType;
  pages: number;
  status: "uploaded" | "parsed" | "failed";
  error: string | null;
  created_at: string;
}

export interface SummaryInfo {
  id: number;
  document_id: number;
  words: number;
  style: Style;
  marks: Marks | null;
  content: string;
  word_count: number;
  created_at: string;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${API_BASE}${path}`, init);
  } catch {
    throw new Error("Can't reach the ExamBuddies server. Is the backend running on port 8000?");
  }
  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    try {
      const body = await res.json();
      if (typeof body.detail === "string") message = body.detail;
      else if (Array.isArray(body.detail)) message = body.detail.map((d: { msg: string }) => d.msg).join(", ");
    } catch {
      /* keep default message */
    }
    throw new Error(message);
  }
  return res.json() as Promise<T>;
}

export function uploadDocument(file: File, docType: DocType): Promise<DocumentInfo> {
  const form = new FormData();
  form.append("file", file);
  form.append("doc_type", docType);
  return request<DocumentInfo>("/documents", { method: "POST", body: form });
}

export function createSummary(
  documentId: number,
  options: { words: number; style: Style; marks?: Marks },
): Promise<SummaryInfo> {
  return request<SummaryInfo>(`/documents/${documentId}/summary`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(options),
  });
}
