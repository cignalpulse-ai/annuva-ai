import { ChatWidget } from "@/components/ChatWidget";

export default function WidgetPreviewPage() {
  return (
    <main className="min-h-screen bg-[#0B1120] text-slate-100">
      <div className="mx-auto max-w-4xl px-6 py-16">
        <span className="inline-block rounded-full border border-cyan-500/30 bg-cyan-500/10 px-3 py-1 text-xs font-semibold uppercase tracking-wider text-cyan-300">
          Annuva Homes • Website Widget Preview
        </span>
        <h1 className="mt-4 text-3xl font-bold tracking-tight text-white sm:text-4xl">
          Live AI Concierge Preview
        </h1>
        <p className="mt-3 max-w-2xl text-sm leading-relaxed text-slate-400">
          Click the chat widget in the bottom-right corner to test the exact
          visitor experience planned for{" "}
          <span className="text-slate-200">annuvahomes.com</span>—including
          property previews, diaspora buying Q&amp;A, photo uploads, natural
          contact capture, and live advisor email handoff.
        </p>

        <div className="mt-8 grid gap-4 sm:grid-cols-2">
          <div className="rounded-2xl border border-slate-800 bg-[#111827] p-5">
            <h2 className="text-sm font-semibold text-white">
              Try Asking About Properties &amp; Photos
            </h2>
            <p className="mt-1.5 text-xs leading-relaxed text-slate-400">
              Ask &ldquo;Show me photos of Platinum Terraces&rdquo; or
              &ldquo;Tell me about KAZ Apartments payment plans&rdquo; to pull
              live gallery previews from annuvahomes.com.
            </p>
          </div>
          <div className="rounded-2xl border border-slate-800 bg-[#111827] p-5">
            <h2 className="text-sm font-semibold text-white">
              Try Advisor Handoff
            </h2>
            <p className="mt-1.5 text-xs leading-relaxed text-slate-400">
              Share your name and WhatsApp number and say &ldquo;I&apos;d like
              to speak with an advisor&rdquo; to test live email routing and
              replies.
            </p>
          </div>
        </div>
      </div>

      <ChatWidget defaultOpen={true} />
    </main>
  );
}