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

export function uploadDocument(file: File, docType: DocType, examId?: number): Promise<DocumentInfo> {
  const form = new FormData();
  form.append("file", file);
  form.append("doc_type", docType);
  if (examId !== undefined) form.append("exam_id", String(examId));
  return request<DocumentInfo>("/documents", { method: "POST", body: form });
}

// ---------- Exams and topics ----------

export interface Exam {
  id: number;
  name: string;
  subject: string;
  exam_date: string | null;
  created_at: string;
}

export interface Topic {
  id: number;
  exam_id: number;
  title: string;
  unit: string;
  status: string;
}

export interface ExamDetail {
  exam: Exam;
  topics: Topic[];
  documents: DocumentInfo[];
}

const json = (body: unknown): RequestInit => ({
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

export const listExams = () => request<Exam[]>("/exams");
export const getExam = (id: number) => request<ExamDetail>(`/exams/${id}`);
export const createExam = (body: { name: string; subject?: string; exam_date?: string | null; topics_text?: string }) =>
  request<Exam>("/exams", json(body));
export const deleteExam = (id: number) => request<{ deleted: number }>(`/exams/${id}`, { method: "DELETE" });
export const addTopics = (examId: number, text: string) => request<Topic[]>(`/exams/${examId}/topics`, json({ text }));
export const deleteTopic = (id: number) => request<{ deleted: number }>(`/topics/${id}`, { method: "DELETE" });

// ---------- Topic -> book pages ----------

export interface TopicMapping {
  id: number;
  topic_id: number;
  document_id: number;
  pdf_start: number;
  pdf_end: number;
  confidence: number;
  method: "title" | "ai" | "search" | "manual";
  confirmed: boolean;
}

export interface MappingRow {
  topic_id: number;
  topic_title: string;
  unit: string;
  mapping: TopicMapping | null;
  document_name: string | null;
  section_title: string | null;
  printed_start: number | null;
  printed_end: number | null;
}

export interface MappingsResponse {
  rows: MappingRow[];
  warnings: string[];
}

export const getMappings = (examId: number) => request<MappingsResponse>(`/exams/${examId}/mappings`);
export const mapTopics = (examId: number, rebuild = false) =>
  request<MappingsResponse>(`/exams/${examId}/map-topics${rebuild ? "?rebuild=true" : ""}`, { method: "POST" });
export const updateMapping = (
  topicId: number,
  body: { document_id?: number; printed_start?: number; printed_end?: number; confirmed?: boolean },
) =>
  request<MappingRow>(`/topics/${topicId}/mapping`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });

// ---------- Study ----------

export type Depth = "quick" | "standard" | "deep";

export interface StudyInfo {
  topic: Topic;
  exam: Exam;
  mapping: TopicMapping | null;
  document: DocumentInfo | null;
  printed_start: number | null;
  printed_end: number | null;
  saved_explanation: { depth: Depth; content: string; created_at: string } | null;
}

export interface BookPage {
  printed: number;
  pdf_page: number;
  text: string;
}

export const getStudyInfo = (topicId: number) => request<StudyInfo>(`/topics/${topicId}/study`);
export const getBookPage = (docId: number, printed: number) =>
  request<BookPage>(`/documents/${docId}/page?printed=${printed}`);

/** Streams the explanation, calling onText with the full text so far. Returns the final text. */
export async function streamExplanation(
  topicId: number,
  depth: Depth,
  onText: (textSoFar: string) => void,
  options: { fresh?: boolean; signal?: AbortSignal } = {},
): Promise<string> {
  let res: Response;
  try {
    res = await fetch(`${API_BASE}/topics/${topicId}/explanation?depth=${depth}${options.fresh ? "&fresh=true" : ""}`, {
      signal: options.signal,
    });
  } catch (e) {
    if (e instanceof DOMException && e.name === "AbortError") throw e;
    throw new Error("Can't reach the ExamBuddies server. Is the backend running on port 8000?");
  }
  if (!res.ok || !res.body) {
    let message = `Request failed (${res.status})`;
    try {
      const body = await res.json();
      if (typeof body.detail === "string") message = body.detail;
    } catch {
      /* keep default */
    }
    throw new Error(message);
  }
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let text = "";
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    text += decoder.decode(value, { stream: true });
    onText(text);
  }
  text += decoder.decode();
  onText(text);
  return text;
}

// ---------- Study sessions ----------

export interface StudySession {
  id: number;
  topic_id: number;
  planned_minutes: number;
  started_at: string;
  ended_at: string | null;
  minutes: number;
}

export const startSession = (topicId: number, plannedMinutes: number) =>
  request<StudySession>(`/topics/${topicId}/sessions`, json({ planned_minutes: plannedMinutes }));
export const endSession = (sessionId: number, focusedMinutes: number) =>
  request<StudySession>(`/sessions/${sessionId}/end`, json({ focused_minutes: focusedMinutes }));

// ---------- Recall quiz ----------

export interface QuizQuestion {
  id: number;
  kind: "concept" | "mcq";
  question: string;
  options: string[];
  page: number | null;
}

export interface Quiz {
  topic_id: number;
  round: number;
  questions: QuizQuestion[];
}

export interface Grade {
  question_id: number;
  score: number;
  correct: boolean;
  feedback: string;
  correct_points: string[];
  missing_points: string[];
  model_answer: string;
  answer_index: number;
  page: number | null;
}

export const newQuiz = (topicId: number, counts: { concept?: number; mcq?: number } = {}) =>
  request<Quiz>(`/topics/${topicId}/quiz`, json(counts));
export const answerQuestion = (questionId: number, answer: string) =>
  request<Grade>(`/questions/${questionId}/answer`, json({ answer }));

// ---------- Readiness ----------

export interface TopicProgress {
  topic_id: number;
  title: string;
  unit: string;
  status: "not_started" | "studying" | "done";
  has_pages: boolean;
  explained: boolean;
  minutes: number;
  questions_answered: number;
  recall: number | null;
  readiness: number;
  weak: boolean;
  stage: Stage;
  last_activity: string | null;
}

/** The step to continue a topic from. A new topic starts at the first one. */
export type Stage = "pages" | "read" | "focus" | "quiz" | "done";

export const STAGES: { value: Stage; label: string; hint: string }[] = [
  { value: "pages", label: "Find pages", hint: "Link the topic to your textbook pages" },
  { value: "read", label: "Read", hint: "Get an explanation from your book" },
  { value: "focus", label: "Focus", hint: "Study it in a timed focus block" },
  { value: "quiz", label: "Quiz", hint: "Answer recall questions (70% to finish)" },
  { value: "done", label: "Done", hint: "You know this topic" },
];

export interface UnitProgress {
  unit: string;
  readiness: number;
  topics: number;
  done: number;
}

export interface ExamProgress {
  exam_id: number;
  days_left: number | null;
  readiness: number;
  topics: number;
  done: number;
  minutes: number;
  units: UnitProgress[];
  topic_progress: TopicProgress[];
  weak: number[];
  next_topic: number | null;
}

export interface DashboardExam {
  exam: Exam;
  days_left: number | null;
  readiness: number;
  topics: number;
  done: number;
  minutes: number;
  weak: number;
  next_topic: number | null;
  next_topic_title: string | null;
}

export const getProgress = (examId: number) => request<ExamProgress>(`/exams/${examId}/progress`);
export const getDashboard = () => request<DashboardExam[]>("/dashboard");

export function formatMinutes(minutes: number): string {
  if (minutes < 60) return `${minutes} min`;
  const h = Math.floor(minutes / 60);
  const m = minutes % 60;
  return m ? `${h} h ${m} min` : `${h} h`;
}

export function daysLabel(days: number | null): string | null {
  if (days === null) return null;
  if (days > 1) return `${days} days left`;
  if (days === 1) return "exam tomorrow";
  if (days === 0) return "exam today";
  return "exam done";
}

export function daysUntil(isoDate: string | null): number | null {
  if (!isoDate) return null;
  const today = new Date();
  today.setHours(0, 0, 0, 0);
  const target = new Date(`${isoDate}T00:00:00`);
  return Math.round((target.getTime() - today.getTime()) / 86_400_000);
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

// ---------- Continue a topic, overview ----------

export interface TopicRef {
  topic_id: number;
  title: string;
  exam_id: number;
  exam_name: string;
  stage: Stage;
  readiness: number;
  last_activity: string | null;
}

export interface DayActivity {
  day: string;
  minutes: number;
  answered: number;
}

export interface Overview {
  exams: number;
  topics: number;
  done: number;
  studying: number;
  not_started: number;
  readiness: number;
  minutes_total: number;
  minutes_week: number;
  answered: number;
  recall: number | null;
  week: DayActivity[];
  continue_topic: TopicRef | null;
  weak_topics: TopicRef[];
}

/** Days are counted in the browser's time zone. */
export const getOverview = () => request<Overview>(`/overview?tz=${-new Date().getTimezoneOffset()}`);
export const getTopicProgress = (topicId: number) => request<TopicProgress>(`/topics/${topicId}/progress`);
export const searchTopics = (q: string, examId?: number) =>
  request<TopicRef[]>(`/topics/search?${new URLSearchParams({ q, ...(examId ? { exam_id: String(examId) } : {}) })}`);
export const openTopic = (examId: number, title: string) =>
  request<{ topic: TopicRef; created: boolean }>("/topics/open", json({ exam_id: examId, title }));
export const getHealth = () => request<{ status: string; ai: boolean }>("/health");

/** Link to a topic's study page; `fresh` shows the "starting from the first step" note. */
export const topicHref = (t: { exam_id: number; topic_id: number }, fresh = false) =>
  `/exams/${t.exam_id}/topics/${t.topic_id}${fresh ? "?new=1" : ""}`;

// ---------- Local RAG engine (runs on this computer, no API key) ----------

export interface RagTraining {
  tokens: number;
  vocab: number;
  dims: number;
  window: number;
  negative: number;
  epochs: number;
  pairs: number;
  seconds: number;
  loss: number[];
}

export interface RagStats {
  label: "Page" | "Slide";
  pages: number;
  words: number;
  sentences: number;
  chunks: number;
  index: string;
  training: RagTraining;
  build_seconds: number;
}

export interface RagDoc {
  document_id: number;
  filename: string;
  kind: "pptx" | "pdf";
  pages: number;
  indexed: boolean;
  stats: RagStats | null;
}

export interface RagSource {
  page: number;
  preview: string;
  score: number;
  dense: number;
  lexical: number;
  dense_rank: number | null;
  lexical_rank: number | null;
  used: boolean;
}

export interface RagSummary {
  document_id: number;
  title: string;
  content: string;
  word_count: number;
  key_terms: string[];
  sources: RagSource[];
  stats: {
    mode: "topic" | "whole document";
    passages: number;
    sentences: number;
    source_words: number;
    compression: number;
    key_term_coverage: number;
    ms: number;
  };
}

export interface RagNeighbours {
  word: string;
  token: string;
  count: number;
  neighbours: { word: string; score: number }[];
}

export const listRagDocuments = () => request<RagDoc[]>("/rag/documents");

export const buildRagIndex = (docId: number, rebuild = false) =>
  request<RagDoc>(`/rag/documents/${docId}/index${rebuild ? "?rebuild=true" : ""}`, { method: "POST" });

export const ragSummary = (docId: number, body: { query?: string; words: number; style: "bullets" | "paragraph" }) =>
  request<RagSummary>(`/rag/documents/${docId}/summary`, json(body));

export const ragSimilar = (docId: number, word: string) =>
  request<RagNeighbours>(`/rag/documents/${docId}/similar?word=${encodeURIComponent(word)}`);

export type ExplainDepth = "quick" | "standard" | "deep";

export interface RagQuestion {
  question: string;
  options: string[];
  answer_index: number;
  page: number;
}

export interface RagExplanation {
  document_id: number;
  topic: string;
  content: string;
  glossary: { term: string; meaning: string; page: number }[];
  questions: RagQuestion[];
  related: { title: string; page: number }[];
  roles: {
    counts: Record<string, number>;
    by_rules: number;
    by_model: number;
    model_trained_on: number;
    model_accuracy: number | null;
  };
  sources: { page: number; preview: string; score: number }[];
  stats: { sentences_read: number; passages: number; ms: number };
}

export const ragExplain = (docId: number, topic: string, depth: ExplainDepth) =>
  request<RagExplanation>(`/rag/documents/${docId}/explain`, json({ topic, depth }));
