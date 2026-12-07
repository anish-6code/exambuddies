"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { getHealth } from "@/lib/api";

const NAV = [
  { href: "/", label: "Dashboard", icon: "M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM14 14h6v6h-6z" },
  { href: "/exams", label: "Exams", icon: "M6 3h9l4 4v14H6zM14 3v5h5M9 13h7M9 17h5" },
  { href: "/summarize", label: "Summarizer", icon: "M5 5h14M5 10h14M5 15h9M5 20h6" },
  { href: "/rag", label: "RAG (local)", icon: "M12 3a4 4 0 0 1 4 4v1a4 4 0 0 1 0 8v1a4 4 0 0 1-8 0v-1a4 4 0 0 1 0-8V7a4 4 0 0 1 4-4zM12 8v8M9 12h6" },
];

function Icon({ d }: { d: string }) {
  return (
    <svg viewBox="0 0 24 24" className="h-[18px] w-[18px]" fill="none" stroke="currentColor" strokeWidth={1.8}
      strokeLinecap="round" strokeLinejoin="round" aria-hidden>
      <path d={d} />
    </svg>
  );
}

/** Dark side navigation (a top bar on small screens) with the AI connection status. */
export default function Sidebar() {
  const path = usePathname();
  const [ai, setAi] = useState<boolean | null>(null);

  useEffect(() => {
    getHealth().then((h) => setAi(h.ai)).catch(() => setAi(null));
  }, []);

  const active = (href: string) => (href === "/" ? path === "/" : path.startsWith(href));

  return (
    <aside className="flex shrink-0 flex-col gap-4 rounded-3xl bg-charcoal p-4 text-white lg:sticky lg:top-3 lg:h-[calc(100vh-1.5rem)] lg:w-60 lg:p-5">
      <div className="flex items-center justify-between gap-4 lg:flex-col lg:items-stretch lg:gap-8">
        <Link href="/" className="flex items-center gap-2 text-lg font-semibold tracking-tight">
          <span className="grid h-8 w-8 place-items-center rounded-xl bg-accent text-sm font-bold text-charcoal">EB</span>
          <span className="hidden min-[420px]:inline">ExamBuddies</span>
        </Link>
        <nav className="flex gap-1 lg:flex-col lg:gap-2">
          {NAV.map((n) => (
            <Link key={n.href} href={n.href} aria-current={active(n.href) ? "page" : undefined}
              className={`flex items-center gap-3 rounded-full px-3 py-2 text-sm font-medium transition lg:px-4 lg:py-2.5 ${
                active(n.href) ? "bg-white text-charcoal" : "text-white/70 hover:bg-white/10 hover:text-white"
              }`}>
              <Icon d={n.icon} />
              <span className="hidden sm:inline">{n.label}</span>
            </Link>
          ))}
        </nav>
      </div>

      <div className="mt-auto hidden rounded-2xl bg-accent p-4 text-charcoal lg:block">
        <div className="text-base font-semibold">{ai === false ? "Connect the AI" : "AI study partner"}</div>
        <p className="mt-1 text-xs leading-relaxed text-charcoal/75">
          {ai === null && "Checking the connection..."}
          {ai === true && "Claude is connected. Explanations, quizzes and summaries are ready."}
          {ai === false && "Add your ANTHROPIC_API_KEY to backend/.env, then restart the backend."}
        </p>
        <div className="mt-3 flex items-center gap-2 rounded-full bg-charcoal px-3 py-2 text-xs font-medium text-white">
          <span className={`h-2 w-2 rounded-full ${ai ? "bg-accent" : ai === false ? "bg-red-400" : "bg-white/40"}`} />
          {ai ? "Connected" : ai === false ? "Not connected" : "Checking"}
        </div>
      </div>
    </aside>
  );
}
