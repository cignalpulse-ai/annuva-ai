"use client";

import { ChangeEvent, FormEvent, useEffect, useRef, useState } from "react";
import {
  Search,
  MapPin,
  Phone,
  MessageSquare,
  X,
  Tag,
  Clock,
  Send,
  Bot,
  User,
  Mail,
  ImagePlus,
  Sparkles,
} from "lucide-react";
import {
  CallRecord,
  CallStatus,
  SessionMessage,
  UrgencyLevel,
} from "@/types/hvac";
import { sendReceptionistMessage, uploadSessionImage } from "@/lib/api";

const API_BASE =
  process.env.NEXT_PUBLIC_PYTHON_API_URL ||
  process.env.NEXT_PUBLIC_API_BASE_URL ||
  "http://localhost:8000";

const QUICK_PROMPTS = [
  "I'd like pricing and payment plans for your Lekki properties.",
  "I want to book a property viewing.",
  "I'm buying from abroad (diaspora) and need guidance.",
  "I need help with a facility or AC issue.",
];

interface CallTableProps {
  calls: CallRecord[];
  onStatusChange: (id: string, status: CallStatus) => void;
  onCallUpdated?: (updated: CallRecord) => void;
}

const URGENCY_STYLES: Record<UrgencyLevel, { badge: string; dot: string }> = {
  emergency: {
    badge: "bg-rose-500/15 text-rose-300 border-rose-500/30",
    dot: "bg-rose-400 animate-pulse",
  },
  urgent: {
    badge: "bg-amber-500/15 text-amber-300 border-amber-500/30",
    dot: "bg-amber-400",
  },
  routine: {
    badge: "bg-cyan-500/15 text-cyan-300 border-cyan-500/30",
    dot: "bg-cyan-400",
  },
};

function resolveImageSrc(url: string): string {
  if (/^https?:\/\//i.test(url)) return url;
  if (url.startsWith("/uploads/")) return `${API_BASE}${url}`;
  return url;
}

function isAutoImageLabel(text?: string | null): boolean {
  if (!text) return true;
  return /^(Shared|Uploaded)\s+(an\s+)?image/i.test(text.trim());
}

export function CallTable({
  calls,
  onStatusChange,
  onCallUpdated,
}: CallTableProps) {
  const [filter, setFilter] = useState<"all" | UrgencyLevel>("all");
  const [search, setSearch] = useState("");
  const [selectedCallId, setSelectedCallId] = useState<string | null>(null);
  const [optimisticMsg, setOptimisticMsg] = useState<SessionMessage | null>(
    null
  );
  const [chatInput, setChatInput] = useState("");
  const [sending, setSending] = useState(false);
  const [uploadingImage, setUploadingImage] = useState(false);
  const [chatError, setChatError] = useState<string | null>(null);

  const sendingRef = useRef(false);
  const uploadingRef = useRef(false);
  const messagesEndRef = useRef<HTMLDivElement | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const isBusy = sending || uploadingImage;
  const selectedCall = calls.find((c) => c.id === selectedCallId) ?? null;

  const rawMessages: SessionMessage[] = selectedCall
    ? [
        ...(selectedCall.messages || []),
        ...(optimisticMsg ? [optimisticMsg] : []),
      ]
    : [];

  const displayedMessages: SessionMessage[] = Array.from(
    new Map(rawMessages.map((m) => [m.id, m])).values()
  );

  const hasCustomerMessages = displayedMessages.some(
    (m) => m.sender_type === "customer"
  );

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [displayedMessages.length, isBusy]);

  // Subscribe to live SSE updates while a chat drawer is open
  useEffect(() => {
    if (!selectedCallId) return;

    const source = new EventSource(
      `${API_BASE}/api/voice/${selectedCallId}/stream`
    );

    source.onmessage = (event) => {
      try {
        const updatedCall: CallRecord = JSON.parse(event.data);
        onCallUpdated?.(updatedCall);
      } catch {
        // Ignore malformed SSE event payloads
      }
    };

    return () => {
      source.close();
    };
  }, [selectedCallId, onCallUpdated]);

  const filteredCalls = calls.filter((call) => {
    const matchesUrgency = filter === "all" || call.urgency === filter;
    const q = search.trim().toLowerCase();
    const matchesQuery =
      !q ||
      call.caller_name.toLowerCase().includes(q) ||
      call.caller_phone.toLowerCase().includes(q) ||
      call.service_address.toLowerCase().includes(q) ||
      call.issue_summary.toLowerCase().includes(q);
    return matchesUrgency && matchesQuery;
  });

  function openSession(call: CallRecord) {
    setChatError(null);
    setOptimisticMsg(null);
    setSelectedCallId(call.id);
  }

  function closeSession() {
    setSelectedCallId(null);
    setOptimisticMsg(null);
    setChatError(null);
  }

  async function submitTextMessage(rawText: string) {
    if (
      !selectedCall ||
      !rawText.trim() ||
      isBusy ||
      sendingRef.current ||
      uploadingRef.current
    ) {
      return;
    }

    const text = rawText.trim();
    const senderLabel =
      selectedCall.caller_name && !/^visitor/i.test(selectedCall.caller_name)
        ? selectedCall.caller_name
        : "You";

    sendingRef.current = true;
    setChatInput("");
    setChatError(null);
    setSending(true);

    setOptimisticMsg({
      id: `opt_${Date.now()}`,
      sender_type: "customer",
      sender_name: senderLabel,
      content: text,
      timestamp: new Date().toISOString(),
    });

    try {
      const { call: updatedCall } = await sendReceptionistMessage(
        selectedCall.id,
        text,
        []
      );
      setOptimisticMsg(null);
      onCallUpdated?.(updatedCall);
    } catch (err) {
      setOptimisticMsg(null);
      setChatInput((prev) => prev || text);
      setChatError(
        err instanceof Error
          ? `${err.message} — Please try sending again.`
          : "Could not reach Annuva AI Receptionist — Please try sending again."
      );
    } finally {
      sendingRef.current = false;
      setSending(false);
    }
  }

  async function handleSendCustomerMessage(e: FormEvent) {
    e.preventDefault();
    await submitTextMessage(chatInput);
  }

  async function handleImageSelected(e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (
      !file ||
      !selectedCall ||
      isBusy ||
      sendingRef.current ||
      uploadingRef.current
    ) {
      return;
    }

    if (!file.type.startsWith("image/")) {
      setChatError("Please select a valid image file (PNG, JPG, WEBP).");
      return;
    }

    const captionText = chatInput.trim();
    const previewUrl = URL.createObjectURL(file);
    const senderLabel =
      selectedCall.caller_name && !/^visitor/i.test(selectedCall.caller_name)
        ? selectedCall.caller_name
        : "You";

    uploadingRef.current = true;
    setChatInput("");
    setChatError(null);
    setUploadingImage(true);

    setOptimisticMsg({
      id: `opt_img_${Date.now()}`,
      sender_type: "customer",
      sender_name: senderLabel,
      content: captionText || `Shared image: ${file.name}`,
      timestamp: new Date().toISOString(),
      image_url: previewUrl,
    });

    try {
      const { call: updatedCall } = await uploadSessionImage(
        selectedCall.id,
        file,
        captionText
      );
      setOptimisticMsg(null);
      onCallUpdated?.(updatedCall);
    } catch (err) {
      setOptimisticMsg(null);
      if (captionText) {
        setChatInput((prev) => prev || captionText);
      }
      setChatError(
        err instanceof Error ? err.message : "Could not upload image."
      );
    } finally {
      URL.revokeObjectURL(previewUrl);
      uploadingRef.current = false;
      setUploadingImage(false);
    }
  }

  return (
    <div className="space-y-4">
      {/* Toolbar */}
      <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
        <div>
          <h2 className="text-lg font-semibold text-white">
            Annuva Homes Front-Desk Inquiries
          </h2>
          <p className="text-xs text-slate-400">
            AI receptionist qualifies inquiries, captures contact details naturally, and hands off to advisors
          </p>
        </div>

        <div className="flex flex-col gap-2.5 sm:flex-row sm:flex-wrap sm:items-center sm:gap-3">
          <div className="relative w-full sm:w-64">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search client, Lekki property..."
              className="min-h-[40px] w-full rounded-xl border border-slate-800 bg-[#1E293B] py-2 pl-9 pr-3 text-xs text-slate-100 placeholder:text-slate-500 focus:border-indigo-500 focus:outline-none"
            />
          </div>

          <div className="grid grid-cols-4 gap-1 rounded-xl border border-slate-800 bg-[#1E293B] p-1 sm:flex sm:items-center">
            {(["all", "emergency", "urgent", "routine"] as const).map((tab) => (
              <button
                key={tab}
                type="button"
                onClick={() => setFilter(tab)}
                className={`min-h-[36px] rounded-lg px-2.5 py-1.5 text-center text-xs font-medium capitalize transition sm:px-3 ${
                  filter === tab
                    ? "bg-indigo-600 text-white shadow-sm"
                    : "text-slate-400 hover:bg-slate-800 hover:text-slate-200"
                }`}
              >
                {tab}
              </button>
            ))}
          </div>
        </div>
      </div>

      {/* Mobile Cards (< md) */}
      <div className="space-y-3 md:hidden">
        {filteredCalls.length === 0 ? (
          <div className="rounded-2xl border border-slate-800 bg-[#1E293B]/75 p-6 text-center text-sm text-slate-400">
            No active inquiries match your filter.
          </div>
        ) : (
          filteredCalls.map((call) => {
            const style = URGENCY_STYLES[call.urgency];
            return (
              <div
                key={call.id}
                className="space-y-3.5 rounded-2xl border border-slate-800 bg-[#1E293B]/80 p-4 shadow-sm"
              >
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <div className="font-semibold text-white">
                      {call.caller_name}
                    </div>
                    <a
                      href={`tel:${call.caller_phone}`}
                      className="mt-1 inline-flex items-center gap-1.5 text-xs text-cyan-400"
                    >
                      <Phone className="h-3.5 w-3.5" />
                      {call.caller_phone}
                    </a>
                  </div>
                  <span
                    className={`inline-flex shrink-0 items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-medium capitalize ${style.badge}`}
                  >
                    <span className={`h-1.5 w-1.5 rounded-full ${style.dot}`} />
                    {call.urgency}
                  </span>
                </div>

                <div className="flex items-start gap-1.5 text-xs text-slate-400">
                  <MapPin className="mt-0.5 h-3.5 w-3.5 shrink-0 text-slate-500" />
                  <span>{call.service_address}</span>
                </div>

                <div className="rounded-xl border border-slate-800/90 bg-slate-900/60 p-3">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="inline-flex items-center gap-1.5 rounded-md border border-slate-700 bg-slate-800/90 px-2 py-0.5 text-[11px] font-medium text-slate-200">
                      <Tag className="h-3 w-3 text-indigo-400" />
                      {call.category}
                    </span>
                    <span
                      className={`rounded-md border px-2 py-0.5 text-[10px] font-semibold ${
                        call.handler === "human"
                          ? "border-emerald-500/30 bg-emerald-500/15 text-emerald-300"
                          : "border-cyan-500/30 bg-cyan-500/15 text-cyan-300"
                      }`}
                    >
                      {call.handler === "human"
                        ? `Advisor: ${call.assigned_advisor?.name ?? "Human"}`
                        : "AI Receptionist"}
                    </span>
                  </div>
                  <p className="mt-2 text-xs leading-relaxed text-slate-300">
                    {call.issue_summary}
                  </p>
                </div>

                <div className="flex items-center justify-between gap-2 pt-1">
                  <select
                    aria-label={`Status for ${call.caller_name}`}
                    value={call.status}
                    onChange={(e) =>
                      onStatusChange(call.id, e.target.value as CallStatus)
                    }
                    className="min-h-[38px] flex-1 rounded-xl border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs font-medium text-slate-200 focus:border-indigo-500 focus:outline-none"
                  >
                    <option value="new">Status: New</option>
                    <option value="dispatched">Status: Advisor Assigned</option>
                    <option value="resolved">Status: Closed</option>
                  </select>

                  <button
                    type="button"
                    onClick={() => openSession(call)}
                    className="inline-flex min-h-[38px] items-center gap-1.5 rounded-xl border border-indigo-500/40 bg-indigo-600/20 px-3.5 py-1.5 text-xs font-medium text-indigo-200 transition hover:bg-indigo-600 hover:text-white"
                  >
                    <MessageSquare className="h-3.5 w-3.5 text-cyan-400" />
                    Open Chat
                  </button>
                </div>
              </div>
            );
          })
        )}
      </div>

      {/* Desktop Table (>= md) */}
      <div className="hidden overflow-hidden rounded-2xl border border-slate-800 bg-[#1E293B]/75 shadow-lg md:block">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-800 bg-slate-900/60 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
              <tr>
                <th className="px-5 py-3.5">Client &amp; Location</th>
                <th className="px-5 py-3.5">Department &amp; Inquiry</th>
                <th className="px-5 py-3.5">Active Handler</th>
                <th className="px-5 py-3.5">Status</th>
                <th className="px-5 py-3.5 text-right">Conversation</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/80">
              {filteredCalls.length === 0 ? (
                <tr>
                  <td
                    colSpan={5}
                    className="px-5 py-10 text-center text-sm text-slate-400"
                  >
                    No inquiries match your current filter.
                  </td>
                </tr>
              ) : (
                filteredCalls.map((call) => {
                  const style = URGENCY_STYLES[call.urgency];
                  return (
                    <tr
                      key={call.id}
                      className="transition hover:bg-slate-800/40"
                    >
                      <td className="px-5 py-4 align-top">
                        <div className="font-semibold text-white">
                          {call.caller_name}
                        </div>
                        <div className="mt-1 flex items-center gap-1.5 text-xs text-slate-300">
                          <Phone className="h-3.5 w-3.5 text-cyan-400" />
                          {call.caller_phone}
                        </div>
                        <div className="mt-1 flex items-center gap-1.5 text-xs text-slate-400">
                          <MapPin className="h-3.5 w-3.5 text-slate-500" />
                          {call.service_address}
                        </div>
                      </td>

                      <td className="px-5 py-4 align-top">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="inline-flex items-center gap-1.5 rounded-md border border-slate-700 bg-slate-800/90 px-2.5 py-0.5 text-xs font-medium text-slate-200">
                            <Tag className="h-3 w-3 text-indigo-400" />
                            {call.category}
                          </span>
                          <span
                            className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-medium capitalize ${style.badge}`}
                          >
                            <span
                              className={`h-1.5 w-1.5 rounded-full ${style.dot}`}
                            />
                            {call.urgency}
                          </span>
                        </div>
                        <p className="mt-2 max-w-md text-sm leading-relaxed text-slate-300">
                          {call.issue_summary}
                        </p>
                      </td>

                      <td className="px-5 py-4 align-top">
                        {call.handler === "human" ? (
                          <div className="inline-flex items-center gap-1.5 rounded-full border border-emerald-500/30 bg-emerald-500/15 px-3 py-1 text-xs font-medium text-emerald-300">
                            <Mail className="h-3.5 w-3.5" />
                            <span>
                              {call.assigned_advisor?.name ?? "Advisor"} (Email)
                            </span>
                          </div>
                        ) : (
                          <div className="inline-flex items-center gap-1.5 rounded-full border border-cyan-500/30 bg-cyan-500/15 px-3 py-1 text-xs font-medium text-cyan-300">
                            <Bot className="h-3.5 w-3.5" />
                            <span>Annuva AI Receptionist</span>
                          </div>
                        )}
                      </td>

                      <td className="px-5 py-4 align-top">
                        <select
                          aria-label={`Status for ${call.caller_name}`}
                          value={call.status}
                          onChange={(e) =>
                            onStatusChange(call.id, e.target.value as CallStatus)
                          }
                          className="rounded-xl border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs font-medium text-slate-200 focus:border-indigo-500 focus:outline-none"
                        >
                          <option value="new">New</option>
                          <option value="dispatched">Advisor Assigned</option>
                          <option value="resolved">Closed</option>
                        </select>
                      </td>

                      <td className="px-5 py-4 text-right align-top">
                        <button
                          type="button"
                          onClick={() => openSession(call)}
                          className="inline-flex items-center gap-1.5 rounded-xl border border-indigo-500/40 bg-indigo-600/20 px-3 py-1.5 text-xs font-medium text-indigo-200 transition hover:bg-indigo-600 hover:text-white"
                        >
                          <MessageSquare className="h-3.5 w-3.5 text-cyan-400" />
                          Open Chat
                        </button>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Front-Desk Chat Drawer */}
      {selectedCall && (
        <div className="fixed inset-0 z-50 flex justify-end bg-slate-950/75 backdrop-blur-xs">
          <div className="flex h-full w-full flex-col border-slate-800 bg-[#0F172A] shadow-2xl sm:max-w-xl sm:border-l">
            {/* Drawer Header */}
            <div className="flex items-start justify-between gap-3 border-b border-slate-800 p-4 sm:p-5">
              <div className="min-w-0">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-xs font-semibold uppercase tracking-wider text-cyan-400">
                    Annuva Front Desk • #{selectedCall.id}
                  </span>
                  {selectedCall.handler === "human" ? (
                    <span className="inline-flex items-center gap-1 rounded-full border border-emerald-500/30 bg-emerald-500/15 px-2.5 py-0.5 text-[10px] font-semibold text-emerald-300">
                      <Mail className="h-3 w-3" />
                      Connected to{" "}
                      {selectedCall.assigned_advisor?.name ?? "Advisor"}
                    </span>
                  ) : (
                    <span className="inline-flex items-center gap-1 rounded-full border border-cyan-500/30 bg-cyan-500/15 px-2.5 py-0.5 text-[10px] font-semibold text-cyan-300">
                      <Bot className="h-3 w-3" />
                      AI Receptionist Active
                    </span>
                  )}
                </div>
                <h3 className="mt-1 truncate text-lg font-semibold text-white">
                  {selectedCall.caller_name}
                </h3>
                <p className="truncate text-xs text-slate-400">
                  {selectedCall.caller_phone} • {selectedCall.service_address}
                </p>
              </div>
              <button
                type="button"
                aria-label="Close chat"
                onClick={closeSession}
                className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-slate-800 bg-slate-900 text-slate-400 hover:text-white"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            {/* Metadata Strip */}
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800/80 bg-slate-900/40 px-4 py-2.5 text-xs text-slate-300 sm:px-5">
              <div className="flex items-center gap-2">
                <Tag className="h-3.5 w-3.5 text-indigo-400" />
                <span>{selectedCall.category}</span>
              </div>
              <div className="flex items-center gap-1.5 text-slate-400">
                <Clock className="h-3.5 w-3.5 text-cyan-400" />
                <span>
                  {new Date(selectedCall.created_at).toLocaleTimeString([], {
                    hour: "2-digit",
                    minute: "2-digit",
                  })}
                </span>
              </div>
            </div>

            {/* Continuous Chat Thread */}
            <div className="flex-1 space-y-3.5 overflow-y-auto p-4 sm:p-5">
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
                    className={`flex items-start gap-2.5 ${
                      isCustomer ? "justify-end" : "justify-start"
                    }`}
                  >
                    {!isCustomer && (
                      <div
                        className={`mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-lg border ${
                          isHumanAdvisor
                            ? "border-emerald-500/40 bg-emerald-500/15 text-emerald-300"
                            : "border-cyan-500/30 bg-cyan-500/15 text-cyan-300"
                        }`}
                      >
                        {isHumanAdvisor ? (
                          <Mail className="h-4 w-4" />
                        ) : (
                          <Bot className="h-4 w-4" />
                        )}
                      </div>
                    )}

                    <div
                      className={`max-w-[82%] overflow-hidden rounded-2xl text-xs leading-relaxed sm:text-sm ${
                        hasImage ? "p-1.5" : "px-3.5 py-2.5"
                      } ${
                        isCustomer
                          ? "bg-indigo-600 text-white"
                          : isHumanAdvisor
                          ? "border border-emerald-500/30 bg-emerald-950/40 text-emerald-50"
                          : "border border-slate-800 bg-[#1E293B] text-slate-100"
                      }`}
                    >
                      <span
                        className={`block text-[10px] font-semibold uppercase tracking-wider opacity-75 ${
                          hasImage ? "px-2 pt-1 pb-1.5" : "mb-1"
                        }`}
                      >
                        {isCustomer
                          ? msg.sender_name || selectedCall.caller_name
                          : isHumanAdvisor
                          ? `${msg.sender_name} • via Email`
                          : msg.sender_name}
                      </span>

                      {hasImage && msg.image_url && (
                        <a
                          href={resolveImageSrc(msg.image_url)}
                          target="_blank"
                          rel="noreferrer"
                          className="block overflow-hidden rounded-xl bg-slate-950/40"
                        >
                          <img
                            src={resolveImageSrc(msg.image_url)}
                            alt={showCaptionText ? msg.content : "Shared photo"}
                            className="max-h-72 w-full min-w-[210px] object-cover transition hover:opacity-95"
                          />
                        </a>
                      )}

                      {showCaptionText && (
                        <p
                          className={`whitespace-pre-line ${
                            hasImage ? "px-2 pt-2 pb-1" : ""
                          }`}
                        >
                          {msg.content}
                        </p>
                      )}
                    </div>

                    {isCustomer && (
                      <div className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-lg border border-indigo-400/30 bg-indigo-500/20 text-indigo-200">
                        <User className="h-4 w-4" />
                      </div>
                    )}
                  </div>
                );
              })}

              {!hasCustomerMessages && !isBusy && (
                <div className="rounded-2xl border border-slate-800/90 bg-slate-900/60 p-3.5">
                  <div className="mb-2.5 flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-cyan-300">
                    <Sparkles className="h-3.5 w-3.5" />
                    <span>How can we help today?</span>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    {QUICK_PROMPTS.map((prompt) => (
                      <button
                        key={prompt}
                        type="button"
                        onClick={() => submitTextMessage(prompt)}
                        className="rounded-xl border border-slate-700 bg-[#1E293B] px-3 py-2 text-left text-xs text-slate-200 transition hover:border-indigo-500 hover:bg-indigo-600/20 hover:text-white"
                      >
                        {prompt}
                      </button>
                    ))}
                  </div>
                </div>
              )}

              {isBusy && (
                <div className="flex items-center gap-2 text-xs text-cyan-300">
                  <Bot className="h-4 w-4 animate-bounce" />
                  <span>
                    {uploadingImage
                      ? "Reviewing your photo..."
                      : selectedCall.handler === "human"
                      ? `Sending to ${selectedCall.assigned_advisor?.name}...`
                      : "Annuva AI Receptionist is typing..."}
                  </span>
                </div>
              )}

              {chatError && (
                <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-3 text-xs text-rose-300">
                  {chatError}
                </div>
              )}

              <div ref={messagesEndRef} />
            </div>

            {/* Client Chat Input */}
            <form
              onSubmit={handleSendCustomerMessage}
              className="border-t border-slate-800 bg-slate-900/70 p-3 sm:p-4"
            >
              <input
                ref={fileInputRef}
                type="file"
                accept="image/*"
                onChange={handleImageSelected}
                className="hidden"
              />
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => fileInputRef.current?.click()}
                  disabled={isBusy}
                  aria-label="Upload image"
                  title="Upload an image"
                  className="inline-flex min-h-[42px] shrink-0 items-center justify-center rounded-xl border border-slate-700 bg-[#0F172A] px-3 text-slate-300 transition hover:border-cyan-500/50 hover:text-cyan-300 disabled:opacity-50"
                >
                  <ImagePlus className="h-4 w-4" />
                </button>
                <input
                  type="text"
                  value={chatInput}
                  onChange={(e) => setChatInput(e.target.value)}
                  placeholder="Ask about properties, viewings, diaspora buying, or AC support..."
                  disabled={isBusy}
                  className="min-h-[42px] flex-1 rounded-xl border border-slate-700 bg-[#0F172A] px-3.5 py-2 text-xs text-white placeholder:text-slate-500 focus:border-indigo-500 focus:outline-none sm:text-sm"
                />
                <button
                  type="submit"
                  disabled={isBusy || !chatInput.trim()}
                  className="inline-flex min-h-[42px] items-center gap-1.5 rounded-xl bg-indigo-600 px-4 py-2 text-xs font-semibold text-white transition hover:bg-indigo-500 disabled:opacity-50"
                >
                  <Send className="h-3.5 w-3.5" />
                  <span>Send</span>
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}