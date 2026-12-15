import { Suspense } from "react";
import { fetchReceptionistConfig } from "@/lib/api";
import { ReceptionistForm } from "@/components/ReceptionistForm";

async function SettingsLoader() {
  const config = await fetchReceptionistConfig();
  return <ReceptionistForm initialConfig={config} />;
}

export default function SettingsPage() {
  return (
    <div className="space-y-8">
      <div className="border-b border-slate-800/80 pb-6">
        <h1 className="text-2xl font-bold tracking-tight text-white">
          Receptionist Settings
        </h1>
        <p className="mt-1 text-sm text-slate-400">
          Configure opening greeting scripts, business hours, service ZIP codes, and emergency escalation numbers.
        </p>
      </div>

      <Suspense
        fallback={
          <div className="max-w-2xl animate-pulse space-y-4 rounded-2xl border border-slate-800 bg-[#1E293B]/60 p-6">
            <div className="h-4 w-32 rounded bg-slate-800" />
            <div className="h-10 w-full rounded-xl bg-slate-800/80" />
            <div className="h-4 w-40 rounded bg-slate-800" />
            <div className="h-24 w-full rounded-xl bg-slate-800/80" />
          </div>
        }
      >
        <SettingsLoader />
      </Suspense>
    </div>
  );
}