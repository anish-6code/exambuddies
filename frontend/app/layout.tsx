import type { Metadata } from "next";
import { Geist_Mono, Poppins } from "next/font/google";
import { Suspense } from "react";
import Sidebar from "@/components/Sidebar";
import "./globals.css";

const poppins = Poppins({ variable: "--font-poppins", subsets: ["latin"], weight: ["400", "500", "600", "700"] });
const geistMono = Geist_Mono({ variable: "--font-geist-mono", subsets: ["latin"] });

export const metadata: Metadata = {
  title: "ExamBuddies",
  description: "Your AI study partner: summaries, explanations from your own books, and recall quizzes.",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en">
      <body className={`${poppins.variable} ${geistMono.variable} min-h-screen font-sans antialiased`}>
        <div className="flex min-h-screen flex-col gap-3 p-3 lg:flex-row">
          <Suspense fallback={<aside className="shrink-0 rounded-3xl bg-charcoal p-5 lg:w-60" />}>
            <Sidebar />
          </Suspense>
          <main className="min-w-0 flex-1 rounded-3xl bg-canvas px-4 py-6 sm:px-8 sm:py-8">
            <div className="mx-auto max-w-6xl">{children}</div>
          </main>
        </div>
      </body>
    </html>
  );
}
