"use client";

import { FormEvent, useState } from "react";
import { MessageSquarePlus, Sparkles, X } from "lucide-react";
import { CallRecord, InquiryCategory } from "@/types/hvac";
import { simulateInboundCall } from "@/lib/api";

interface SimulateCallModalProps {
  onCallCreated: (record: CallRecord) => void;
}

const PRESETS = [
  {
    label: "Diaspora Buyer (UK)",
    caller_name: "Chinedu Okafor",
    caller_phone: "+447911123456",
    service_address: "London, UK -> Platinum Terraces, Ikate",
    category: "Diaspora Buyer" as InquiryCategory,
    issue_summary:
      "I live in London and want to buy a 3-bedroom terrace at Platinum Terraces Ikate. Can I speak to an advisor?",
  },
  {
    label: "Commercial Viewing (KAZ Mall)",
    caller_name: "Ngozi Eze",
    caller_phone: "+2348039589703",
    service_address: "KAZ Mall, Eleganza, Lekki",
    category: "Property Viewing" as InquiryCategory,
    issue_summary:
      "I would like to book a site inspection for retail shop space at KAZ Mall tomorrow.",
  },
  {
    label: "Facility & HVAC Support",
    caller_name: "Kwame Mensah",
    caller_phone: "+233244123456",
    service_address: "Dreamcity Mall, Orchid Road, Lekki",
    category: "Facility & HVAC Support" as InquiryCategory,
    issue_summary:
      "Urgent: The split AC system in Wing B is not cooling and leaking water.",
  },
];

export function SimulateCallModal({ onCallCreated }: SimulateCallModalProps) {
  const [open, setOpen] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [callerName, setCallerName] = useState(PRESETS[0].caller_name);
  const [callerPhone, setCallerPhone] = useState(PRESETS[0].caller_phone);
  const [serviceAddress, setServiceAddress] = useState(
    PRESETS[0].service_address
  );
  const [category, setCategory] = useState<InquiryCategory>(
    PRESETS[0].category
  );
  const [issueSummary, setIssueSummary] = useState(PRESETS[0].issue_summary);

  function applyPreset(index: number) {
    const p = PRESETS[index];
    setCallerName(p.caller_name);
    setCallerPhone(p.caller_phone);
    setServiceAddress(p.service_address);
    setCategory(p.category);
    setIssueSummary(p.issue_summary);
  }

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setSubmitting(true);
    try {
      const created = await simulateInboundCall({
        caller_name: callerName,
        caller_phone: callerPhone,
        service_address: serviceAddress,
        category,
        issue_summary: issueSummary,
      });
      onCallCreated(created);
      setOpen(false);
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <>
      <button
        type="button"
        onClick={() => setOpen(true)}
        className="inline-flex min-h-[40px] items-center gap-2 rounded-xl bg-indigo-600 px-3.5 py-2 text-xs font-semibold text-white shadow-md shadow-indigo-500/20 transition hover:bg-indigo-500"
      >
        <MessageSquarePlus className="h-3.5 w-3.5" />
        <span>New Temporary Chat</span>
      </button>

      {open && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/75 p-4 backdrop-blur-xs">
          <div className="max-h-[92vh] w-full max-w-lg overflow-y-auto rounded-2xl border border-slate-800 bg-[#0F172A] p-4 shadow-2xl sm:p-6">
            <div className="flex items-start justify-between gap-3 border-b border-slate-800 pb-4">
              <div>
                <span className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-cyan-400">
                  <Sparkles className="h-3.5 w-3.5" />
                  Annuva Homes Front Desk
                </span>
                <h3 className="mt-1 text-lg font-semibold text-white">
                  Start Temporary Prospect Session
                </h3>
              </div>
              <button
                type="button"
                aria-label="Close modal"
                onClick={() => setOpen(false)}
                className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-slate-800 bg-slate-900 text-slate-400 hover:text-white"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="mt-4">
              <span className="block text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                Annuva Homes Scenarios
              </span>
              <div className="mt-2 flex flex-wrap gap-2">
                {PRESETS.map((preset, idx) => (
                  <button
                    key={preset.label}
                    type="button"
                    onClick={() => applyPreset(idx)}
                    className="rounded-lg border border-slate-700 bg-[#1E293B] px-2.5 py-1.5 text-xs font-medium text-slate-200 transition hover:border-indigo-500/50 hover:text-white"
                  >
                    {preset.label}
                  </button>
                ))}
              </div>
            </div>

            <form onSubmit={handleSubmit} className="mt-5 space-y-4">
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <div>
                  <label className="block text-xs font-medium text-slate-400">
                    Prospect Name
                  </label>
                  <input
                    required
                    type="text"
                    value={callerName}
                    onChange={(e) => setCallerName(e.target.value)}
                    className="mt-1 min-h-[40px] w-full rounded-xl border border-slate-700 bg-slate-900 px-3 py-2 text-xs text-white focus:border-indigo-500 focus:outline-none"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-400">
                    Phone / WhatsApp
                  </label>
                  <input
                    required
                    type="text"
                    value={callerPhone}
                    onChange={(e) => setCallerPhone(e.target.value)}
                    className="mt-1 min-h-[40px] w-full rounded-xl border border-slate-700 bg-slate-900 px-3 py-2 text-xs text-white focus:border-indigo-500 focus:outline-none"
                  />
                </div>
              </div>

              <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                <div className="sm:col-span-2">
                  <label className="block text-xs font-medium text-slate-400">
                    Location / Property Interest
                  </label>
                  <input
                    required
                    type="text"
                    value={serviceAddress}
                    onChange={(e) => setServiceAddress(e.target.value)}
                    className="mt-1 min-h-[40px] w-full rounded-xl border border-slate-700 bg-slate-900 px-3 py-2 text-xs text-white focus:border-indigo-500 focus:outline-none"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-400">
                    Department
                  </label>
                  <select
                    value={category}
                    onChange={(e) =>
                      setCategory(e.target.value as InquiryCategory)
                    }
                    className="mt-1 min-h-[40px] w-full rounded-xl border border-slate-700 bg-slate-900 px-3 py-2 text-xs text-white focus:border-indigo-500 focus:outline-none"
                  >
                    <option value="Property Viewing">Property Viewing</option>
                    <option value="Diaspora Buyer">Diaspora Buyer</option>
                    <option value="Mortgage & Pricing">Mortgage & Pricing</option>
                    <option value="Land & Commercial">Land & Commercial</option>
                    <option value="Facility & HVAC Support">
                      Facility & HVAC Support
                    </option>
                    <option value="General">General</option>
                  </select>
                </div>
              </div>

              <div>
                <label className="block text-xs font-medium text-slate-400">
                  Initial Inquiry Message
                </label>
                <textarea
                  required
                  rows={2}
                  value={issueSummary}
                  onChange={(e) => setIssueSummary(e.target.value)}
                  className="mt-1 w-full rounded-xl border border-slate-700 bg-slate-900 px-3 py-2 text-xs text-white focus:border-indigo-500 focus:outline-none"
                />
              </div>

              <div className="flex flex-col-reverse gap-2 pt-2 sm:flex-row sm:justify-end">
                <button
                  type="button"
                  onClick={() => setOpen(false)}
                  className="min-h-[40px] rounded-xl border border-slate-700 px-4 py-2 text-xs font-medium text-slate-300 hover:bg-slate-800"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={submitting}
                  className="min-h-[40px] rounded-xl bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-500 disabled:opacity-50"
                >
                  {submitting ? "Creating Session..." : "Open Temporary Chat"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </>
  );
}