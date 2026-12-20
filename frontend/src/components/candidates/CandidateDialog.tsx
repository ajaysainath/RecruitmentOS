"use client";

import { useState } from "react";
import { Field } from "@/components/auth/Field";
import { Modal } from "@/components/ui/Modal";
import {
  STATUSES,
  STATUS_LABELS,
  createCandidate,
  updateCandidate,
  type Candidate,
  type CandidateInput,
  type CandidateStatus,
} from "@/lib/candidates";
import { errorMessage } from "@/lib/errors";

type Props = {
  candidate?: Candidate;
  onClose: () => void;
  onSaved: () => void;
};

const CONTROL =
  "w-full rounded-xl border border-white/[0.1] bg-white/[0.03] px-3.5 py-3 text-sm text-slate-100 outline-none placeholder:text-slate-600 focus:border-cyan-300/40 focus:ring-2 focus:ring-cyan-300/10";

export function CandidateDialog({ candidate, onClose, onSaved }: Props) {
  const [status, setStatus] = useState<CandidateStatus>(candidate?.status ?? "applied");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function onSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    const text = (key: string) => String(form.get(key) ?? "").trim();
    const skills = Array.from(
      new Set(
        text("skills")
          .split(/[\n,]+/)
          .map((skill) => skill.trim())
          .filter(Boolean),
      ),
    );

    const experienceText = text("experience_years");

    const experienceYears =
      experienceText === "" ? null : Number(experienceText);

    if (
      skills.length > 50 ||
      skills.some((skill) => skill.length > 100)
    ) {
      setError("Enter up to 50 skills, with a maximum of 100 characters per skill.");
      return;
    }

    if (
      experienceYears !== null &&
      (!Number.isFinite(experienceYears) ||
        experienceYears < 0 ||
        experienceYears > 60)
    ) {
      setError("Experience must be between 0 and 60 years.");
      return;
    }

    if (
      text("qualification").length > 150 ||
      text("location").length > 150
    ) {
      setError("Qualification and location must not exceed 150 characters.");
      return;
    }

    const input: CandidateInput = {
      name: text("name"),
      email: text("email"),
      phone: text("phone") || null,
      status,
      source: text("source") || null,
      notes: text("notes") || null,
      skills,
      experience_years: experienceYears,
      qualification: text("qualification") || null,
      location: text("location") || null,
    };

    setBusy(true);
    setError(null);
    try {
      if (candidate) await updateCandidate(candidate.id, input);
      else await createCandidate(input);
      onSaved();
    } catch (err) {
      setError(errorMessage(err));
      setBusy(false);
    }
  }

  return (
    <Modal title={candidate ? "Edit candidate" : "Add candidate"} onClose={onClose}>
      <form onSubmit={onSubmit} className="max-h-[65vh] space-y-4 overflow-y-auto pr-1">
        <Field label="Full name" name="name" required maxLength={150} defaultValue={candidate?.name} placeholder="Ravi Kumar" />
        <Field label="Email" name="email" type="email" required defaultValue={candidate?.email} placeholder="ravi@example.com" />

        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Phone (optional)" name="phone" maxLength={30} defaultValue={candidate?.phone ?? ""} placeholder="+91 98765 43210" />
          <Field label="Source (optional)" name="source" maxLength={100} defaultValue={candidate?.source ?? ""} placeholder="LinkedIn, campus drive..." />
        </div>

        <div>
          <label htmlFor="status" className="mb-1.5 block text-xs font-medium text-slate-400">
            Status
          </label>
          <select
            id="status"
            value={status}
            onChange={(e) => setStatus(e.target.value as CandidateStatus)}
            className={CONTROL}
          >
            {STATUSES.map((s) => (
              <option key={s} value={s} className="bg-[#0d1422]">
                {STATUS_LABELS[s]}
              </option>
            ))}
          </select>
          {status === "rejected" && (
            <p className="mt-2 text-xs leading-5 text-amber-400">
              Rejected candidates become eligible for rejection emails in campaigns. Only choose this when the
              decision is final.
            </p>
          )}
        </div>

        <section className="space-y-4 rounded-xl border border-white/10 p-4">
          <div>
            <h3 className="text-sm font-semibold text-slate-200">
              Screening information
            </h3>
            <p className="mt-1 text-xs leading-5 text-slate-500">
              These details are used to evaluate eligibility against job screening rules.
            </p>
          </div>

          <Field
            label="Qualification (optional)"
            name="qualification"
            maxLength={150}
            defaultValue={candidate?.qualification ?? ""}
            placeholder="B.Tech Computer Science"
          />

          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label
                htmlFor="experience_years"
                className="mb-1.5 block text-xs font-medium text-slate-400"
              >
                Experience in years
              </label>

              <input
                id="experience_years"
                name="experience_years"
                type="number"
                min={0}
                max={60}
                step="any"
                defaultValue={candidate?.experience_years ?? ""}
                placeholder="0"
                className={CONTROL}
              />

              <p className="mt-1 text-xs text-slate-500">
                Enter 0 for a fresher. Leave empty if unknown.
              </p>
            </div>

            <Field
              label="Location (optional)"
              name="location"
              maxLength={150}
              defaultValue={candidate?.location ?? ""}
              placeholder="Hyderabad"
            />
          </div>

          <div>
            <label
              htmlFor="skills"
              className="mb-1.5 block text-xs font-medium text-slate-400"
            >
              Skills (optional)
            </label>

            <textarea
              id="skills"
              name="skills"
              rows={3}
              maxLength={5100}
              defaultValue={candidate?.skills?.join(", ") ?? ""}
              placeholder="Python, Machine Learning, SQL"
              className={`${CONTROL} resize-y`}
            />

            <p className="mt-1 text-xs text-slate-500">
              Separate skills using commas or new lines. Maximum 50 skills.
            </p>
          </div>
        </section>

        <div>
          <label htmlFor="notes" className="mb-1.5 block text-xs font-medium text-slate-400">
            Notes (optional)
          </label>
          <textarea
            id="notes"
            name="notes"
            rows={3}
            maxLength={2000}
            defaultValue={candidate?.notes ?? ""}
            placeholder="Anything the team should know"
            className={`${CONTROL} resize-none`}
          />
        </div>

        {error && (
          <p role="alert" className="rounded-lg border border-red-400/20 bg-red-400/10 px-3 py-2 text-xs text-red-300">
            {error}
          </p>
        )}

        <div className="flex justify-end gap-3 pt-2">
          <button
            type="button"
            onClick={onClose}
            className="rounded-xl border border-white/10 px-4 py-2.5 text-sm text-slate-300 transition hover:bg-white/5"
          >
            Cancel
          </button>
          <button
            type="submit"
            disabled={busy}
            className="rounded-xl bg-cyan-300 px-4 py-2.5 text-sm font-semibold text-[#07111c] transition hover:bg-cyan-200 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {busy ? "Saving..." : candidate ? "Save changes" : "Add candidate"}
          </button>
        </div>
      </form>
    </Modal>
  );
}