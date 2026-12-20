"use client";

import Link from "next/link";
import { useState } from "react";
import { AuthCard } from "@/components/auth/AuthCard";
import { Field } from "@/components/auth/Field";
import { ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";

type OrgType = "company" | "college";

const ORG_TYPES: { value: OrgType; label: string; hint: string }[] = [
  { value: "company", label: "Company", hint: "HR or recruitment team" },
  { value: "college", label: "College", hint: "Placement department" },
];

export default function RegisterPage() {
  const { register } = useAuth();
  const [orgType, setOrgType] = useState<OrgType>("company");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function onSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    setBusy(true);
    setError(null);
    try {
      await register({
        name: String(form.get("name")),
        email: String(form.get("email")),
        password: String(form.get("password")),
        organization_name: String(form.get("organization_name")),
        organization_type: orgType,
      });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Something went wrong. Please try again.");
      setBusy(false);
    }
  }

  return (
    <AuthCard
      title="Create your workspace"
      subtitle="Set up your organization and start sending better candidate updates."
      footer={
        <>
          Already have an account?{" "}
          <Link href="/login" className="font-medium text-cyan-300 hover:text-cyan-200">
            Sign in
          </Link>
        </>
      }
    >
      <form onSubmit={onSubmit} className="space-y-4">
        <fieldset>
          <legend className="mb-1.5 text-xs font-medium text-slate-400">Organization type</legend>
          <div className="grid grid-cols-2 gap-3">
            {ORG_TYPES.map((t) => (
              <button
                key={t.value}
                type="button"
                onClick={() => setOrgType(t.value)}
                aria-pressed={orgType === t.value}
                className={`rounded-xl border px-3.5 py-3 text-left transition ${
                  orgType === t.value
                    ? "border-cyan-300/40 bg-cyan-300/10"
                    : "border-white/[0.1] bg-white/[0.03] hover:bg-white/[0.05]"
                }`}
              >
                <p className={`text-sm font-medium ${orgType === t.value ? "text-cyan-300" : "text-slate-200"}`}>
                  {t.label}
                </p>
                <p className="mt-0.5 text-[11px] text-slate-500">{t.hint}</p>
              </button>
            ))}
          </div>
        </fieldset>

        <Field
          label={orgType === "company" ? "Company name" : "College name"}
          name="organization_name"
          required
          maxLength={150}
          placeholder={orgType === "company" ? "Acme Corp" : "Example Institute of Technology"}
        />
        <Field label="Your name" name="name" autoComplete="name" required maxLength={100} placeholder="Full name" />
        <Field label="Work email" name="email" type="email" autoComplete="email" required placeholder="you@company.com" />
        <Field label="Password" name="password" type="password" autoComplete="new-password" required minLength={8} maxLength={128} placeholder="At least 8 characters" />

        {error && (
          <p role="alert" className="rounded-lg border border-red-400/20 bg-red-400/10 px-3 py-2 text-xs text-red-300">
            {error}
          </p>
        )}

        <button
          type="submit"
          disabled={busy}
          className="w-full rounded-xl bg-cyan-300 px-4 py-3 text-sm font-semibold text-[#07111c] transition hover:bg-cyan-200 disabled:cursor-not-allowed disabled:opacity-60"
        >
          {busy ? "Creating workspace..." : "Create workspace"}
        </button>
      </form>
    </AuthCard>
  );
}