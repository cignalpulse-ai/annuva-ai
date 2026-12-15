"use client";

import { AlertTriangle, Clock, PhoneCall, CheckCircle2 } from "lucide-react";
import { CallRecord } from "@/types/hvac";

interface StatsCardsProps {
  calls: CallRecord[];
}

export function StatsCards({ calls }: StatsCardsProps) {
  const totalCalls = calls.length;
  const emergencies = calls.filter((c) => c.urgency === "emergency").length;
  const pendingCallbacks = calls.filter((c) => c.status === "new").length;
  const resolved = calls.filter((c) => c.status === "resolved").length;

  const cards = [
    {
      label: "Total Inbound Calls",
      subtext: "Last 24 hours",
      value: totalCalls,
      icon: PhoneCall,
      iconBg: "bg-indigo-500/15 text-indigo-400 border-indigo-500/25",
      glow: "hover:border-indigo-500/40",
    },
    {
      label: "Emergencies Flagged",
      subtext: "Immediate dispatch needed",
      value: emergencies,
      icon: AlertTriangle,
      iconBg: "bg-rose-500/15 text-rose-400 border-rose-500/25",
      glow: "hover:border-rose-500/40",
    },
    {
      label: "Awaiting Callback",
      subtext: "Unassigned new tickets",
      value: pendingCallbacks,
      icon: Clock,
      iconBg: "bg-amber-500/15 text-amber-400 border-amber-500/25",
      glow: "hover:border-amber-500/40",
    },
    {
      label: "Resolved Tickets",
      subtext: "Completed & closed",
      value: resolved,
      icon: CheckCircle2,
      iconBg: "bg-emerald-500/15 text-emerald-400 border-emerald-500/25",
      glow: "hover:border-emerald-500/40",
    },
  ];

  return (
    <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
      {cards.map((card) => {
        const Icon = card.icon;
        return (
          <div
            key={card.label}
            className={`rounded-2xl border border-slate-800 bg-[#1E293B]/80 p-5 shadow-sm transition ${card.glow}`}
          >
            <div className="flex items-start justify-between">
              <div>
                <span className="text-xs font-medium uppercase tracking-wider text-slate-400">
                  {card.label}
                </span>
                <p className="mt-3 text-3xl font-bold tracking-tight text-white">
                  {card.value}
                </p>
                <p className="mt-1 text-xs text-slate-500">{card.subtext}</p>
              </div>
              <span className={`rounded-xl border p-2.5 ${card.iconBg}`}>
                <Icon className="h-5 w-5" />
              </span>
            </div>
          </div>
        );
      })}
    </div>
  );
}