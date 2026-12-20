"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { RefreshCw } from "lucide-react";
import { getDashboardSummary, type DashboardSummary } from "@/lib/dashboard";
import { errorMessage } from "@/lib/errors";
import { CampaignsTable } from "@/components/dashboard/CampaignsTable";
import { useAuth } from "@/lib/auth-context";
import { hasRole } from "@/lib/roles";

const panel = "rounded-2xl border border-white/10 bg-[#101827] p-5";
const button = "rounded-lg border border-white/10 px-4 py-2 text-sm hover:bg-white/5 disabled:opacity-40";

function Metric({ label, value }: { label: string; value: number | string }) {
  return (
    <div className={panel}>
      <p className="text-sm text-slate-400">{label}</p>
      <p className="mt-3 text-3xl font-semibold">{value}</p>
    </div>
  );
}

function Distribution({
  title,
  values,
  total,
}: {
  title: string;
  values: Record<string, number>;
  total: number;
}) {
  return (
    <section className={`${panel} space-y-4`}>
      <h2 className="font-semibold">{title}</h2>
      {Object.keys(values).length === 0 && (
        <p className="text-sm text-slate-400">No records yet.</p>
      )}
      {Object.entries(values).map(([name, count]) => (
        <div key={name}>
          <div className="mb-2 flex justify-between text-sm">
            <span className="capitalize">{name.replaceAll("_", " ")}</span>
            <span>{count}</span>
          </div>
          <div className="h-2 overflow-hidden rounded-full bg-white/5">
            <div
              className="h-full rounded-full bg-cyan-300"
              style={{ width: `${total ? count / total * 100 : 0}%` }}
            />
          </div>
        </div>
      ))}
    </section>
  );
}

export function LiveDashboard({ analytics = false }: { analytics?: boolean }) {
  const { user } = useAuth();
  const [reload, setReload] = useState(0);
  const [result, setResult] = useState<{
    key: number;
    data: DashboardSummary | null;
    error: string;
  }>({ key: -1, data: null, error: "" });

  useEffect(() => {
    let live = true;
    getDashboardSummary()
      .then(data => {
        if (live) setResult({ key: reload, data, error: "" });
      })
      .catch(error => {
        if (live) setResult({
          key: reload, data: null, error: errorMessage(error)
        });
      });
    return () => { live = false; };
  }, [reload]);

  const loading = result.key !== reload;
  const data = loading ? null : result.data;

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold sm:text-3xl">
            {analytics ? "Recruitment analytics" : `Welcome, ${user?.name ?? "Recruiter"}`}
          </h1>
          <p className="mt-2 text-sm text-slate-400">
            Current organization statistics from your recruitment database.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          {!analytics && hasRole(user?.memberships[0]?.role, "recruiter") && (
            <Link href="/campaigns" className={button}>Create campaign</Link>
          )}
          <button
            className={button}
            disabled={loading}
            onClick={() => setReload(value => value + 1)}
          >
            <RefreshCw size={15} className="mr-2 inline" />
            Refresh
          </button>
        </div>
      </header>

      {loading && <p role="status">Loading organization statistics...</p>}
      {!loading && result.error && (
        <p role="alert" className="text-red-300">{result.error}</p>
      )}

      {data && (
        <>
          <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <Metric label="Total candidates" value={data.candidates} />
            <Metric label="Active jobs" value={data.active_jobs} />
            <Metric label="Applications" value={data.applications} />
            <Metric label="Selected" value={data.selected} />
            <Metric label="Interviews" value={data.interviews} />
            <Metric label="Active workflows" value={data.active_workflows} />
            <Metric label="Campaign drafts" value={data.campaign_drafts} />
            <Metric label="Notification records" value={data.notifications_total} />
          </section>

          <section className="grid gap-4 sm:grid-cols-3">
            <Metric label="Real sent records" value={data.real_sent} />
            <Metric label="Mock sent records" value={data.mock_sent} />
            <Metric
              label="Current selection rate"
              value={data.selection_rate === null ? "N/A" : `${data.selection_rate}%`}
            />
          </section>

          <div className="grid gap-5 xl:grid-cols-2">
            <Distribution
              title="Application status distribution"
              values={data.application_statuses}
              total={data.applications}
            />
            <Distribution
              title="Notification status distribution"
              values={data.notification_statuses}
              total={data.notifications_total}
            />
          </div>

          <p className="text-xs text-slate-400">
            Selection rate is selected applications divided by all applications.
            Sent records do not confirm recipient delivery.
          </p>

          {!analytics && (
            <div className="grid gap-5 xl:grid-cols-2">
              <CampaignsTable key={reload} />
              <section className={`${panel} space-y-3`}>
                <h2 className="font-semibold">Recent activity</h2>
                {!data.recent_activity.length && (
                  <p className="text-sm text-slate-400">No activity yet.</p>
                )}
                {data.recent_activity.map(item => (
                  <div key={item.id} className="border-t border-white/10 pt-3">
                    <p className="text-sm capitalize">
                      {item.action.replace(/[._]/g, " ")}
                    </p>
                    <p className="mt-1 text-xs text-slate-400">
                      {item.created_at ? new Date(item.created_at).toLocaleString("en-IN") : "Unavailable"}
                    </p>
                  </div>
                ))}
              </section>
            </div>
          )}

          <p className="text-xs text-slate-500">
            Updated: {new Date(data.generated_at).toLocaleString("en-IN")}
          </p>
        </>
      )}
    </div>
  );
}