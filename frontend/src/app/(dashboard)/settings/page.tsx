"use client";

import { useEffect, useState } from "react";
import { getAccountSettings, type AccountSettings } from "@/lib/dashboard";
import { errorMessage } from "@/lib/errors";

const panel = "rounded-2xl border border-white/10 bg-[#101827] p-5 space-y-4";

function Field({ label, value }: { label: string; value: string | number | null }) {
  return (
    <div className="border-b border-white/5 pb-3">
      <p className="text-xs text-slate-400">{label}</p>
      <p className="mt-1 break-all text-sm">{value ?? "Not configured"}</p>
    </div>
  );
}

export default function SettingsPage() {
  const [reload, setReload] = useState(0);
  const [result, setResult] = useState<{
    key: number;
    data: AccountSettings | null;
    error: string;
  }>({ key: -1, data: null, error: "" });

  useEffect(() => {
    let live = true;
    getAccountSettings()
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
      <header className="flex items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold">Settings</h1>
          <p className="mt-2 text-sm text-slate-400">
            Your account and organization information.
          </p>
        </div>
        <button
          className="rounded-lg border border-white/10 px-4 py-2 text-sm"
          disabled={loading}
          onClick={() => setReload(value => value + 1)}
        >
          Refresh
        </button>
      </header>

      {loading && <p role="status">Loading settings...</p>}
      {!loading && result.error && (
        <p role="alert" className="text-red-300">{result.error}</p>
      )}

      {data && (
        <div className="grid gap-5 xl:grid-cols-2">
          <section className={panel}>
            <h2 className="font-semibold">Your profile</h2>
            <Field label="Full name" value={data.profile.name} />
            <Field label="Email address" value={data.profile.email} />
            <Field label="Organization role" value={data.profile.role} />
          </section>

          <section className={panel}>
            <h2 className="font-semibold">Organization</h2>
            <Field label="Organization name" value={data.organization.name} />
            <Field label="Organization type" value={data.organization.type} />
            <Field label="Organization ID" value={data.organization.id} />
            <Field label="Configured monthly email quota" value={data.organization.email_quota_monthly} />
          </section>

          <section className={panel}>
            <h2 className="font-semibold">Security and access</h2>
            <p className="text-sm text-slate-400">
              Access is controlled by your organization membership and assigned role.
              Account and organization settings are currently read-only.
            </p>
          </section>
        </div>
      )}
    </div>
  );
}