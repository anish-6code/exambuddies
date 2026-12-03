import Link from "next/link";

const features = [
  { title: "Smart summaries", body: "Upload a PPT or PDF and get notes at the length and style you want, including 2, 5 and 10-mark answers.", ready: true },
  { title: "Topic finder", body: "Add your exam topics and textbook. ExamBuddies reads the index and finds the exact pages.", ready: true },
  { title: "Explain from your book", body: "Clear explanations with page numbers, so you can check everything in your own textbook.", ready: true },
  { title: "Timer + recall quiz", body: "Focused study blocks, then conceptual questions that lock the topic into memory.", ready: false },
  { title: "Readiness meter", body: "See how ready you are for every unit, and which topics are still weak.", ready: false },
];

export default function Home() {
  return (
    <div className="space-y-12">
      <section className="space-y-5 pt-6">
        <h1 className="max-w-2xl text-4xl font-semibold leading-tight tracking-tight sm:text-5xl">
          Study smarter for your exams, from <span className="text-accent">your own material</span>.
        </h1>
        <p className="max-w-xl text-lg text-muted">
          Upload your slides and textbooks. ExamBuddies summarizes them, explains your exam topics, quizzes
          you, and shows how ready you are.
        </p>
        <div className="flex flex-wrap gap-3">
          <Link href="/exams" className="inline-block rounded-lg bg-accent px-5 py-3 font-medium text-black hover:opacity-90">
            Set up an exam
          </Link>
          <Link href="/summarize" className="inline-block rounded-lg border border-border px-5 py-3 font-medium hover:border-accent">
            Summarize a PPT or PDF
          </Link>
        </div>
      </section>

      <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {features.map((f) => (
          <div key={f.title} className="rounded-xl border border-border bg-surface p-5">
            <div className="mb-2 flex items-center justify-between gap-3">
              <h2 className="font-semibold">{f.title}</h2>
              <span className={`rounded-full px-2 py-0.5 text-xs ${f.ready ? "bg-emerald-500/15 text-emerald-300" : "bg-white/5 text-muted"}`}>
                {f.ready ? "Ready" : "Coming soon"}
              </span>
            </div>
            <p className="text-sm leading-relaxed text-muted">{f.body}</p>
          </div>
        ))}
      </section>
    </div>
  );
}
