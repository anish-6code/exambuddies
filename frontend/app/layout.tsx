import type { Metadata } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import Link from "next/link";
import "./globals.css";

const geistSans = Geist({ variable: "--font-geist-sans", subsets: ["latin"] });
const geistMono = Geist_Mono({ variable: "--font-geist-mono", subsets: ["latin"] });

export const metadata: Metadata = {
  title: "ExamBuddies",
  description: "Your AI study partner: summaries, explanations from your own books, and recall quizzes.",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en">
      <body className={`${geistSans.variable} ${geistMono.variable} min-h-screen font-sans antialiased`}>
        <header className="border-b border-border">
          <nav className="mx-auto flex max-w-5xl items-center justify-between px-5 py-4">
            <Link href="/" className="text-lg font-semibold tracking-tight">
              Exam<span className="text-accent">Buddies</span>
            </Link>
            <div className="flex gap-6 text-sm text-muted">
              <Link href="/" className="hover:text-foreground">Home</Link>
              <Link href="/exams" className="hover:text-foreground">Exams</Link>
              <Link href="/summarize" className="hover:text-foreground">Summarizer</Link>
            </div>
          </nav>
        </header>
        <main className="mx-auto max-w-5xl px-5 py-10">{children}</main>
      </body>
    </html>
  );
}
