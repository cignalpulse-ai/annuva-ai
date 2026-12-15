"use client";

import { useState } from "react";
import { CallRecord, CallStatus } from "@/types/hvac";
import { updateCallStatus } from "@/lib/api";
import { StatsCards } from "@/components/StatsCards";
import { CallTable } from "@/components/CallTable";
import { SimulateCallModal } from "@/components/SimulateCallModal";

interface DashboardClientProps {
  initialCalls: CallRecord[];
  fromBackend: boolean;
}

export function DashboardClient({
  initialCalls,
  fromBackend,
}: DashboardClientProps) {
  const [calls, setCalls] = useState<CallRecord[]>(initialCalls);

  async function handleStatusChange(id: string, status: CallStatus) {
    setCalls((prev) =>
      prev.map((call) => (call.id === id ? { ...call, status } : call))
    );
    await updateCallStatus(id, status);
  }

  function handleCallCreated(newCall: CallRecord) {
    setCalls((prev) => [newCall, ...prev]);
  }

  function handleCallUpdated(updatedCall: CallRecord) {
    setCalls((prev) =>
      prev.map((call) => (call.id === updatedCall.id ? updatedCall : call))
    );
  }

  return (
    <div className="space-y-8">
      <div className="flex flex-col justify-between gap-4 border-b border-slate-800/80 pb-6 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-white">
            Call Triage Overview
          </h1>
          <p className="mt-1 text-sm text-slate-400">
            Real-time inbound call queue, priority classification, and interactive AI receptionist sessions.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <div className="inline-flex items-center gap-2 rounded-full border border-slate-800 bg-[#1E293B] px-3.5 py-2 text-xs font-medium">
            <span
              className={`h-2 w-2 rounded-full ${
                fromBackend ? "bg-emerald-400" : "bg-amber-400 animate-pulse"
              }`}
            />
            <span className="text-slate-300">
              {fromBackend
                ? "FastAPI Voice Engine Connected"
                : "Preview Mode (FastAPI Offline)"}
            </span>
          </div>

          <SimulateCallModal onCallCreated={handleCallCreated} />
        </div>
      </div>

      <StatsCards calls={calls} />
      <CallTable
        calls={calls}
        onStatusChange={handleStatusChange}
        onCallUpdated={handleCallUpdated}
      />
    </div>
  );
}