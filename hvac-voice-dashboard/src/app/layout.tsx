import type { Metadata } from "next";
import Link from "next/link";
import { Radio, PhoneIncoming, SlidersHorizontal } from "lucide-react";
import "./globals.css";

export const metadata: Metadata = {
  title: "HVAC Voice Receptionist | Dispatch Console",
  description: "AI inbound call triage, emergency routing, and dispatch console",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className="dark">
      <body className="min-h-screen overflow-x-hidden bg-[#0F172A] text-slate-100 antialiased selection:bg-indigo-500/30 selection:text-indigo-200">
        <header className="sticky top-0 z-30 border-b border-slate-800/80 bg-[#0F172A]/90 backdrop-blur-md">
          <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-4 py-3.5 sm:px-6 sm:py-4">
            <div className="flex min-w-0 items-center gap-3">
              <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-500 to-cyan-500 text-white shadow-lg shadow-indigo-500/20 sm:h-10 sm:w-10">
                <Radio className="h-4 w-4 sm:h-5 sm:w-5" />
              </div>
              <div className="min-w-0">
                <div className="flex items-center gap-2">
                  <span className="truncate text-sm font-semibold tracking-tight text-white sm:text-base">
                    HVAC Voice Receptionist
                  </span>
                  <span className="hidden rounded-full border border-cyan-500/30 bg-cyan-500/10 px-2 py-0.5 text-[11px] font-medium text-cyan-300 sm:inline-block">
                    AI Dispatch
                  </span>
                </div>
                <p className="truncate text-xs text-slate-400">
                  Inbound Triage &amp; Dispatch Console
                </p>
              </div>
            </div>

            <nav className="flex shrink-0 items-center gap-1.5 rounded-xl border border-slate-800 bg-[#1E293B]/70 p-1 text-xs font-medium sm:text-sm">
              <Link
                href="/"
                className="flex min-h-[36px] items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-slate-200 transition hover:bg-slate-800 hover:text-white sm:px-3.5"
              >
                <PhoneIncoming className="h-3.5 w-3.5 text-cyan-400 sm:h-4 sm:w-4" />
                <span>Call Log</span>
              </Link>
              <Link
                href="/settings"
                className="flex min-h-[36px] items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-slate-200 transition hover:bg-slate-800 hover:text-white sm:px-3.5"
              >
                <SlidersHorizontal className="h-3.5 w-3.5 text-indigo-400 sm:h-4 sm:w-4" />
                <span>Settings</span>
              </Link>
            </nav>
          </div>
        </header>

        <main className="mx-auto max-w-7xl px-4 py-6 sm:px-6 sm:py-8">
          {children}
        </main>
      </body>
    </html>
  );
}