"use client";

import { FormEvent, useState } from "react";
import { ReceptionistConfig } from "@/types/hvac";
import { saveReceptionistConfig } from "@/lib/api";

interface ReceptionistFormProps {
  initialConfig: ReceptionistConfig;
}

export function ReceptionistForm({ initialConfig }: ReceptionistFormProps) {
  const [config, setConfig] = useState<ReceptionistConfig>(initialConfig);
  const [zipInput, setZipInput] = useState(initialConfig.service_areas.join(", "));
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setSaving(true);
    setMessage(null);

    const updatedConfig: ReceptionistConfig = {
      ...config,
      service_areas: zipInput
        .split(",")
        .map((z) => z.trim())
        .filter(Boolean),
    };

    const ok = await saveReceptionistConfig(updatedConfig);
    setSaving(false);
    setMessage(
      ok
        ? "Receptionist settings synced with Python backend."
        : "Saved locally (connect Python FastAPI /api/config to persist)."
    );
  }

  return (
    <form
      onSubmit={handleSubmit}
      className="max-w-2xl space-y-5 rounded-2xl border border-slate-800 bg-[#1E293B]/80 p-4 shadow-lg sm:p-6"
    >
      <div>
        <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400">
          HVAC Company Name
        </label>
        <input
          type="text"
          value={config.company_name}
          onChange={(e) => setConfig({ ...config, company_name: e.target.value })}
          className="mt-2 min-h-[44px] w-full rounded-xl border border-slate-700 bg-slate-900 px-3.5 py-2.5 text-sm text-white focus:border-indigo-500 focus:outline-none"
        />
      </div>

      <div>
        <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400">
          Opening Greeting Script
        </label>
        <textarea
          rows={3}
          value={config.greeting_message}
          onChange={(e) =>
            setConfig({ ...config, greeting_message: e.target.value })
          }
          className="mt-2 w-full rounded-xl border border-slate-700 bg-slate-900 px-3.5 py-2.5 text-sm text-white focus:border-indigo-500 focus:outline-none"
        />
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <div>
          <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400">
            Business Hours
          </label>
          <input
            type="text"
            value={config.business_hours}
            onChange={(e) =>
              setConfig({ ...config, business_hours: e.target.value })
            }
            className="mt-2 min-h-[44px] w-full rounded-xl border border-slate-700 bg-slate-900 px-3.5 py-2.5 text-sm text-white focus:border-indigo-500 focus:outline-none"
          />
        </div>

        <div>
          <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400">
            On-Call Emergency Phone
          </label>
          <input
            type="text"
            value={config.emergency_on_call_phone}
            onChange={(e) =>
              setConfig({ ...config, emergency_on_call_phone: e.target.value })
            }
            className="mt-2 min-h-[44px] w-full rounded-xl border border-slate-700 bg-slate-900 px-3.5 py-2.5 text-sm text-white focus:border-indigo-500 focus:outline-none"
          />
        </div>
      </div>

      <div>
        <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400">
          Service ZIP Codes (comma-separated)
        </label>
        <input
          type="text"
          value={zipInput}
          onChange={(e) => setZipInput(e.target.value)}
          className="mt-2 min-h-[44px] w-full rounded-xl border border-slate-700 bg-slate-900 px-3.5 py-2.5 text-sm text-white focus:border-indigo-500 focus:outline-none"
        />
      </div>

      <div className="flex flex-col gap-3 pt-2 sm:flex-row sm:items-center sm:gap-4">
        <button
          type="submit"
          disabled={saving}
          className="min-h-[44px] w-full rounded-xl bg-indigo-600 px-5 py-2.5 text-sm font-medium text-white shadow-sm transition hover:bg-indigo-500 disabled:opacity-50 sm:w-auto"
        >
          {saving ? "Saving..." : "Save Settings"}
        </button>
        {message && <span className="text-xs text-cyan-300">{message}</span>}
      </div>
    </form>
  );
}