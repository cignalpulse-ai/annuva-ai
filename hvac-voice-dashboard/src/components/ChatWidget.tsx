"use client";

import { ChangeEvent, FormEvent, useEffect, useRef, useState } from "react";
import {
  Bot,
  ImagePlus,
  Mail,
  MessageSquare,
  RotateCcw,
  Send,
  Sparkles,
  User,
  X,
} from "lucide-react";
import { CallRecord, SessionMessage } from "@/types/hvac";
import { sendReceptionistMessage, uploadSessionImage } from "@/lib/api";

const API_BASE =
  process.env.NEXT_PUBLIC_PYTHON_API_URL ||
  process.env.NEXT_PUBLIC_API_BASE_URL ||
  "http://localhost:8000";

const STORAGE_KEY = "annuva_widget_session_id";

const QUICK_PROMPTS = [
  "Pricing & payment plans for Lekki properties",
  "Book a property viewing",
  "Diaspora buying guidance (UK/US/Canada)",
  "Facility or AC support",
];

function resolveImageSrc(url: string): string {
  if (/^https?:\/\//i.test(url)) return url;
  if (url.startsWith("/uploads/")) return `${API_BASE}${url}`;
  return url;
}

function isAutoImageLabel(text?: string | null): boolean {
  if (!text) return true;
  return /^(Shared|Uploaded)\s+(an\s+)?image/i.test(text.trim());
}

interface ChatWidgetProps {
  defaultOpen?: boolean;
}

export function ChatWidget({ defaultOpen = true }: ChatWidgetProps) {
  const [isOpen, setIsOpen] = useState(defaultOpen);
  const [session, setSession] = useState<CallRecord | null>(null);
  const [initializing, setInitializing] = useState(false);
  const [optimisticMsg, setOptimisticMsg] = useState<SessionMessage | null>(
    null
  );
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const [uploadingImage, setUploadingImage] = useState(false);
  const [endingSession, setEndingSession] = useState(false);
  const [confirmEndChat, setConfirmEndChat] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const initRef = useRef(false);
  const sendingRef = useRef(false);
  const uploadingRef = useRef(false);
  const messagesEndRef = useRef<HTMLDivElement | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const isBusy = initializing || sending || uploadingImage || endingSession;

  async function createFreshSession() {
    initRef.current = true;
    setInitializing(true);
    setConfirmEndChat(false);
    setError(null);
    setOptimisticMsg(null);
    try {
      const res = await fetch(`${API_BASE}/api/voice/start-widget-session`, {
        method: "POST",
      });
      if (!res.ok) {
        throw new Error(`Failed to start chat (${res.status})`);
      }
      const created: CallRecord = await res.json();
      localStorage.setItem(STORAGE_KEY, created.id);
      setSession(created);
    } catch (err) {
      initRef.current = false;
      setError(
        err instanceof Error
          ? err.message
          : "Unable to connect to Annuva Homes assistant."
      );
    } finally {
      setInitializing(false);
    }
  }

  async function endAndStartFreshSession() {
    if (!session || isBusy) return;
    setEndingSession(true);
    setConfirmEndChat(false);
    setError(null);
    try {
      await fetch(`${API_BASE}/api/voice/${session.id}/end-session`, {
        method: "POST",
      });
    } catch {
      // Proceed to start a fresh chat even if closing request fails
    } finally {
      localStorage.removeItem(STORAGE_KEY);
      setSession(null);
      initRef.current = false;
      setEndingSession(false);
      await createFreshSession();
    }
  }

  // Resume existing open session from backend/Neon, or start a new one if none/closed
  useEffect(() => {
    if (!isOpen || session || initializing || initRef.current) return;
    initRef.current = true;

    const savedId = localStorage.getItem(STORAGE_KEY);
    if (!savedId) {
      createFreshSession();
      return;
    }

    setInitializing(true);
    fetch(`${API_BASE}/api/voice/session/${encodeURIComponent(savedId)}`)
      .then(async (res) => {
        if (!res.ok) {
          throw new Error("Session not found");
        }
        return (await res.json()) as CallRecord;
      })
      .then((existing: CallRecord) => {
        if (existing.status === "resolved") {
          localStorage.removeItem(STORAGE_KEY);
          initRef.current = false;
          setInitializing(false);
          createFreshSession();
          return;
        }
        setSession(existing);
        setInitializing(false);
      })
      .catch(() => {
        localStorage.removeItem(STORAGE_KEY);
        initRef.current = false;
        setInitializing(false);
        createFreshSession();
      });
  }, [isOpen, session, initializing]);

  // Live SSE updates for advisor email replies
  useEffect(() => {
    if (!isOpen || !session?.id) return;

    const source = new EventSource(
      `${API_BASE}/api/voice/${session.id}/stream`
    );

    source.onmessage = (event) => {
      try {
        const updated: CallRecord = JSON.parse(event.data);
        setSession(updated);
      } catch {
        // Ignore malformed SSE events
      }
    };

    return () => {
      source.close();
    };
  }, [isOpen, session?.id]);

  const rawMessages: SessionMessage[] = session
    ? [...(session.messages || []), ...(optimisticMsg ? [optimisticMsg] : [])]
    : [];

  const displayedMessages: SessionMessage[] = Array.from(
    new Map(rawMessages.map((m) => [m.id, m])).values()
  );

  const hasCustomerMessages = displayedMessages.some(
    (m) => m.sender_type === "customer"
  );

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [displayedMessages.length, isBusy, isOpen]);

  async function sendText(rawText: string) {
    if (
      !session ||
      !rawText.trim() ||
      isBusy ||
      sendingRef.current ||
      uploadingRef.current
    ) {
      return;
    }

    const text = rawText.trim();
    sendingRef.current = true;
    setInput("");
    setError(null);
    setSending(true);

    setOptimisticMsg({
      id: `opt_${Date.now()}`,
      sender_type: "customer",
      sender_name: "You",
      content: text,
      timestamp: new Date().toISOString(),
    });

    try {
      const { call: updated } = await sendReceptionistMessage(
        session.id,
        text,
        []
      );
      setOptimisticMsg(null);
      setSession(updated);
    } catch (err) {
      setOptimisticMsg(null);
      setInput((prev) => prev || text);
      setError(
        err instanceof Error
          ? `${err.message} — Please try sending again.`
          : "Connection hiccup — Please try sending again."
      );
    } finally {
      sendingRef.current = false;
      setSending(false);
    }
  }

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    await sendText(input);
  }

  async function handleImageSelected(e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (
      !file ||
      !session ||
      isBusy ||
      sendingRef.current ||
      uploadingRef.current
    ) {
      return;
    }

    if (!file.type.startsWith("image/")) {
      setError("Please select a valid image file (PNG, JPG, WEBP).");
      return;
    }

    const captionText = input.trim();
    const previewUrl = URL.createObjectURL(file);

    uploadingRef.current = true;
    setInput("");
    setError(null);
    setUploadingImage(true);

    setOptimisticMsg({
      id: `opt_img_${Date.now()}`,
      sender_type: "customer",
      sender_name: "You",
      content: captionText || `Shared image: ${file.name}`,
      timestamp: new Date().toISOString(),
      image_url: previewUrl,
    });

    try {
      const { call: updated } = await uploadSessionImage(
        session.id,
        file,
        captionText
      );
      setOptimisticMsg(null);
      setSession(updated);
    } catch (err) {
      setOptimisticMsg(null);
      if (captionText) setInput((prev) => prev || captionText);
      setError(
        err instanceof Error ? err.message : "Could not upload image."
      );
    } finally {
      URL.revokeObjectURL(previewUrl);
      uploadingRef.current = false;
      setUploadingImage(false);
    }
  }

  return (
    <div className="fixed bottom-4 right-4 z-50 flex flex-col items-end sm:bottom-6 sm:right-6">
      {isOpen && (
        <div className="mb-3 flex h-[560px] max-h-[82vh] w-[calc(100vw-2rem)] max-w-[390px] flex-col overflow-hidden rounded-3xl border border-slate-800 bg-[#0F172A] shadow-2xl">
          {/* Widget Header */}
          <div className="flex items-center justify-between gap-2 border-b border-slate-800 bg-gradient-to-r from-slate-900 via-[#16213E] to-slate-900 px-4 py-3.5">
            <div className="flex items-center gap-2.5 min-w-0">
              <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-2xl border border-cyan-400/30 bg-cyan-500/15 text-cyan-300">
                {session?.handler === "human" ? (
                  <Mail className="h-4 w-4 text-emerald-300" />
                ) : (
                  <Bot className="h-4 w-4" />
                )}
              </div>
              <div className="min-w-0">
                <div className="truncate text-sm font-semibold text-white">
                  Annuva Homes Concierge
                </div>
                <div className="flex items-center gap-1.5 text-[11px] text-slate-300">
                  <span
                    className={`h-2 w-2 rounded-full ${
                      session?.handler === "human"
                        ? "bg-emerald-400"
                        : "bg-cyan-400 animate-pulse"
                    }`}
                  />
                  <span className="truncate">
                    {session?.handler === "human"
                      ? `Advisor: ${session.assigned_advisor?.name ?? "Connected"}`
                      : "Online • Replies instantly"}
                  </span>
                </div>
              </div>
            </div>

            <div className="flex items-center gap-1">
              <button
                type="button"
                onClick={() => setConfirmEndChat((prev) => !prev)}
                disabled={isBusy || !session}
                title="End chat & start new"
                aria-label="End chat & start new"
                className="flex h-8 w-8 items-center justify-center rounded-xl text-slate-400 transition hover:bg-slate-800 hover:text-white disabled:opacity-40"
              >
                <RotateCcw className="h-3.5 w-3.5" />
              </button>
              <button
                type="button"
                onClick={() => setIsOpen(false)}
                title="Minimize chat"
                aria-label="Minimize chat"
                className="flex h-8 w-8 items-center justify-center rounded-xl text-slate-400 transition hover:bg-slate-800 hover:text-white"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
          </div>

          {confirmEndChat && (
            <div className="flex items-center justify-between gap-2 border-b border-amber-500/30 bg-amber-950/60 px-3.5 py-2 text-[11px] text-amber-100">
              <span>End this conversation and start a new one?</span>
              <div className="flex shrink-0 items-center gap-1.5">
                <button
                  type="button"
                  onClick={endAndStartFreshSession}
                  disabled={isBusy}
                  className="rounded-lg bg-amber-500 px-2.5 py-1 font-semibold text-slate-950 transition hover:bg-amber-400 disabled:opacity-50"
                >
                  End Chat
                </button>
                <button
                  type="button"
                  onClick={() => setConfirmEndChat(false)}
                  className="rounded-lg border border-amber-400/30 px-2 py-1 text-amber-200 transition hover:bg-amber-900/50"
                >
                  Keep
                </button>
              </div>
            </div>
          )}

          {/* Messages Body */}
          <div className="flex-1 space-y-3 overflow-y-auto p-3.5">
            {displayedMessages.map((msg) => {
              const isCustomer = msg.sender_type === "customer";
              const isHumanAdvisor = msg.sender_type === "human";
              const hasImage = Boolean(msg.image_url);
              const showCaptionText =
                Boolean(msg.content) &&
                (!hasImage || !isAutoImageLabel(msg.content));

              return (
                <div
                  key={msg.id}
                  className={`flex items-start gap-2 ${
                    isCustomer ? "justify-end" : "justify-start"
                  }`}
                >
                  {!isCustomer && (
                    <div
                      className={`mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-lg border ${
                        isHumanAdvisor
                          ? "border-emerald-500/40 bg-emerald-500/15 text-emerald-300"
                          : "border-cyan-500/30 bg-cyan-500/15 text-cyan-300"
                      }`}
                    >
                      {isHumanAdvisor ? (
                        <Mail className="h-3.5 w-3.5" />
                      ) : (
                        <Bot className="h-3.5 w-3.5" />
                      )}
                    </div>
                  )}

                  <div
                    className={`max-w-[82%] overflow-hidden rounded-2xl text-xs leading-relaxed ${
                      hasImage ? "p-1.5" : "px-3 py-2"
                    } ${
                      isCustomer
                        ? "bg-indigo-600 text-white"
                        : isHumanAdvisor
                        ? "border border-emerald-500/30 bg-emerald-950/50 text-emerald-50"
                        : "border border-slate-800 bg-[#1E293B] text-slate-100"
                    }`}
                  >
                    {!isCustomer && (
                      <span
                        className={`block text-[10px] font-semibold uppercase tracking-wider opacity-75 ${
                          hasImage ? "px-1.5 pt-1 pb-1" : "mb-0.5"
                        }`}
                      >
                        {isHumanAdvisor
                          ? `${msg.sender_name} • Advisor`
                          : "Annuva AI"}
                      </span>
                    )}

                    {hasImage && msg.image_url && (
                      <a
                        href={resolveImageSrc(msg.image_url)}
                        target="_blank"
                        rel="noreferrer"
                        className="block overflow-hidden rounded-xl bg-slate-950/40"
                      >
                        <img
                          src={resolveImageSrc(msg.image_url)}
                          alt={showCaptionText ? msg.content : "Property photo"}
                          className="max-h-52 w-full object-cover"
                        />
                      </a>
                    )}

                    {showCaptionText && (
                      <p
                        className={`whitespace-pre-line ${
                          hasImage ? "px-1.5 pt-1.5 pb-0.5" : ""
                        }`}
                      >
                        {msg.content}
                      </p>
                    )}
                  </div>

                  {isCustomer && (
                    <div className="mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-lg border border-indigo-400/30 bg-indigo-500/20 text-indigo-200">
                      <User className="h-3.5 w-3.5" />
                    </div>
                  )}
                </div>
              );
            })}

            {!hasCustomerMessages && !isBusy && session && (
              <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-3">
                <div className="mb-2 flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-wider text-cyan-300">
                  <Sparkles className="h-3 w-3" />
                  <span>Quick Topics</span>
                </div>
                <div className="flex flex-col gap-1.5">
                  {QUICK_PROMPTS.map((prompt) => (
                    <button
                      key={prompt}
                      type="button"
                      onClick={() => sendText(prompt)}
                      className="rounded-xl border border-slate-700/90 bg-[#1E293B] px-3 py-2 text-left text-xs text-slate-200 transition hover:border-indigo-500 hover:bg-indigo-600/20 hover:text-white"
                    >
                      {prompt}
                    </button>
                  ))}
                </div>
              </div>
            )}

            {isBusy && (
              <div className="flex items-center gap-2 text-xs text-cyan-300">
                <Bot className="h-3.5 w-3.5 animate-bounce" />
                <span>
                  {initializing
                    ? "Connecting..."
                    : endingSession
                    ? "Ending chat..."
                    : uploadingImage
                    ? "Reviewing your photo..."
                    : session?.handler === "human"
                    ? `Sending to ${session.assigned_advisor?.name}...`
                    : "Typing..."}
                </span>
              </div>
            )}

            {error && (
              <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-2.5 text-xs text-rose-300">
                {error}
              </div>
            )}

            <div ref={messagesEndRef} />
          </div>

          {/* Input Bar */}
          <form
            onSubmit={handleSubmit}
            className="border-t border-slate-800 bg-slate-900/80 p-2.5"
          >
            <input
              ref={fileInputRef}
              type="file"
              accept="image/*"
              onChange={handleImageSelected}
              className="hidden"
            />
            <div className="flex items-center gap-1.5">
              <button
                type="button"
                onClick={() => fileInputRef.current?.click()}
                disabled={isBusy || !session}
                aria-label="Upload photo"
                title="Upload photo"
                className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-slate-700 bg-[#0F172A] text-slate-300 transition hover:border-cyan-500/50 hover:text-cyan-300 disabled:opacity-50"
              >
                <ImagePlus className="h-4 w-4" />
              </button>
              <input
                type="text"
                value={input}
                onChange={(e) => setInput(e.target.value)}
                placeholder="Write a message..."
                disabled={isBusy || !session}
                className="h-9 flex-1 rounded-xl border border-slate-700 bg-[#0F172A] px-3 text-xs text-white placeholder:text-slate-500 focus:border-indigo-500 focus:outline-none"
              />
              <button
                type="submit"
                disabled={isBusy || !session || !input.trim()}
                aria-label="Send message"
                className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-indigo-600 text-white transition hover:bg-indigo-500 disabled:opacity-50"
              >
                <Send className="h-3.5 w-3.5" />
              </button>
            </div>
          </form>
        </div>
      )}

      {/* Floating Launcher Button */}
      <button
        type="button"
        onClick={() => setIsOpen((prev) => !prev)}
        className="inline-flex items-center gap-2.5 rounded-full bg-indigo-600 px-4 py-3 text-xs font-semibold text-white shadow-xl shadow-indigo-950/50 transition hover:bg-indigo-500"
      >
        <MessageSquare className="h-4 w-4 text-cyan-300" />
        <span>{isOpen ? "Hide Assistant" : "Chat with Annuva Homes"}</span>
      </button>
    </div>
  );
}