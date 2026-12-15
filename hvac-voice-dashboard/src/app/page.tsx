import { Suspense } from "react";
import { fetchCallRecords } from "@/lib/api";
import { DashboardClient } from "@/components/DashboardClient";

async function CallDashboardLoader() {
  const { calls, fromBackend } = await fetchCallRecords();
  return <DashboardClient initialCalls={calls} fromBackend={fromBackend} />;
}

export default function HomePage() {
  return (
    <Suspense fallback={<div className="text-sm text-slate-500">Loading calls...</div>}>
      <CallDashboardLoader />
    </Suspense>
  );
}