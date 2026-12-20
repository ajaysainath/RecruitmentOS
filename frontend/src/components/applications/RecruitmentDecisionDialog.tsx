"use client";

import { useEffect, useRef, useState } from "react";
import { X, ShieldCheck } from "lucide-react";

import type { Application } from "@/lib/applications";
import {
  SCREENING_OUTCOME_LABELS,
} from "@/lib/applications";

import {
  getScreeningEvidence,
  createRecruitmentDecision,
  RECRUITMENT_DECISION_LABELS,
  type ScreeningEvidence,
  type RecruitmentDecisionType,
} from "@/lib/recruitment-decisions";

import { errorMessage } from "@/lib/errors";

type Props = {
  application: Application;
  candidateName: string;
  jobTitle: string;
  onClose: () => void;
  onSaved: () => void;
};

const BUTTON =
  "rounded-xl border border-white/10 px-4 py-3 text-sm hover:bg-white/5 disabled:opacity-40";

export function RecruitmentDecisionDialog({
  application,
  candidateName,
  jobTitle,
  onClose,
  onSaved,
}: Props) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const locked = useRef(false);

  const [evidence, setEvidence] =
    useState<ScreeningEvidence | null>(null);

  const [decision, setDecision] =
    useState<RecruitmentDecisionType | "">("");

  const [reason, setReason] = useState("");
  const [confirmed, setConfirmed] = useState(false);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [uncertain, setUncertain] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    const dialog = dialogRef.current;

    if (dialog && !dialog.open) {
      dialog.showModal();
    }

    return () => {
      if (dialog?.open) dialog.close();
    };
  }, []);

  useEffect(() => {
    let cancelled = false;

    async function load() {
      try {
        const response = await getScreeningEvidence(
          application.id,
        );

        if (
          response.application_id !== application.id ||
          response.job_id !== application.job_id ||
          response.candidate_id !== application.candidate_id ||
          response.application_status !== application.status
        ) {
          throw new Error(
            "Application changed. Close and refresh.",
          );
        }

        if (!cancelled) {
          setEvidence(response);
        }
      } catch (err: unknown) {
        if (!cancelled) {
          setError(errorMessage(err));
        }
      } finally {
        if (!cancelled) {
          setLoading(false);
        }
      }
    }

    void load();

    return () => {
      cancelled = true;
    };
  }, [
    application.id,
    application.job_id,
    application.candidate_id,
    application.status,
  ]);

  const allowed = (
    evidence?.allowed_decisions ?? []
  ).filter((item) => {
    if (
      !evidence ||
      evidence.checks.some(
        (check) => check.result === "unknown",
      )
    ) {
      return false;
    }

    if (
      !["applied", "on_hold"].includes(
        evidence.application_status,
      )
    ) {
      return false;
    }

    if (item === "shortlisted") {
      return evidence.outcome === "eligible";
    }

    if (item === "rejected") {
      return (
        evidence.outcome === "eligible" ||
        evidence.outcome === "ineligible"
      );
    }

    return false;
  });

  const canSubmit =
    !!evidence &&
    !!decision &&
    allowed.includes(decision) &&
    reason.trim().length >= 10 &&
    reason.trim().length <= 2000 &&
    confirmed &&
    !loading &&
    !saving &&
    !uncertain;

  function close() {
    if (!locked.current) {
      onClose();
    }
  }

  async function submit() {
    if (
      locked.current ||
      !canSubmit ||
      !evidence ||
      !decision
    ) {
      return;
    }

    locked.current = true;
    setSaving(true);
    setError("");

    try {
      const current = await getScreeningEvidence(
        application.id,
      );

      if (
        current.application_id !== application.id ||
        current.job_id !== application.job_id ||
        current.candidate_id !== application.candidate_id ||
        current.application_status !==
          evidence.application_status ||
        current.screening_result_id !==
          evidence.screening_result_id ||
        current.outcome !== evidence.outcome ||
        current.checks.some(
          (check) => check.result === "unknown",
        ) ||
        !current.allowed_decisions.includes(decision)
      ) {
        setUncertain(true);
        setError(
          "Screening evidence changed. Close and refresh before making a decision.",
        );
        return;
      }

      const result = await createRecruitmentDecision(
        application.id,
        {
          decision,
          screening_result_id:
            evidence.screening_result_id,
          reason: reason.trim(),
        },
      );

      if (
        result.application_id !== application.id ||
        result.screening_result_id !==
          evidence.screening_result_id ||
        result.status !== decision ||
        !result.decision_id
      ) {
        throw new Error(
          "Unexpected decision response.",
        );
      }

      onSaved();
    } catch (err: unknown) {
      setUncertain(true);

      setError(
        `${errorMessage(err)} Close and refresh to verify the current application status before trying again.`,
      );
    } finally {
      locked.current = false;
      setSaving(false);
    }
  }

  return (
    <dialog
      ref={dialogRef}
      aria-labelledby="recruitment-decision-title"
      onCancel={(event) => {
        event.preventDefault();
        close();
      }}
      className="m-auto max-h-[90vh] w-[calc(100%-2rem)] max-w-3xl overflow-y-auto rounded-2xl border border-white/10 bg-[#101827] text-slate-100 shadow-2xl backdrop:bg-black/70"
    >
      <header className="flex items-start justify-between border-b border-white/10 p-6">
        <div>
          <h2
            id="recruitment-decision-title"
            className="flex items-center gap-3 text-xl font-semibold"
          >
            <ShieldCheck
              size={23}
              className="text-cyan-300"
            />

            Recruitment decision
          </h2>

          <p className="mt-2 text-sm text-slate-400">
            Review verified screening evidence before deciding.
          </p>
        </div>

        <button
          type="button"
          aria-label="Close decision dialog"
          disabled={saving}
          onClick={close}
          className="rounded-lg p-2 hover:bg-white/5"
        >
          <X size={20} />
        </button>
      </header>

      <div className="space-y-5 p-6">
        <section className="rounded-xl border border-white/10 p-4">
          <p className="font-semibold">
            {candidateName}
          </p>

          <p className="mt-1 text-sm text-slate-400">
            {jobTitle}
          </p>

          <p className="mt-2 text-xs capitalize text-cyan-300">
            Application status: {application.status}
          </p>
        </section>

        {loading && (
          <p className="text-sm text-slate-400">
            Loading stored screening evidence...
          </p>
        )}

        {evidence && (
          <section className="space-y-4">
            <div className="rounded-xl border border-white/10 p-4">
              <p className="text-xs text-slate-400">
                Screening outcome
              </p>

              <p
                className={`mt-2 text-lg font-semibold ${
                  evidence.outcome === "eligible"
                    ? "text-emerald-300"
                    : evidence.outcome === "ineligible"
                      ? "text-red-300"
                      : "text-amber-300"
                }`}
              >
                {SCREENING_OUTCOME_LABELS[evidence.outcome]}
              </p>

              <p className="mt-2 break-all text-xs text-slate-400">
                Result ID: {evidence.screening_result_id}
              </p>
            </div>

            {evidence.checks.map((check, index) => (
              <div
                key={`${check.field}:${index}`}
                className="rounded-xl border border-white/10 p-4"
              >
                <div className="flex justify-between gap-3">
                  <p className="font-medium capitalize">
                    {check.field}
                  </p>

                  <p
                    className={`text-xs uppercase ${
                      check.result === "pass"
                        ? "text-emerald-300"
                        : check.result === "fail"
                          ? "text-red-300"
                          : "text-amber-300"
                    }`}
                  >
                    {check.result}
                  </p>
                </div>

                <p className="mt-2 text-sm text-slate-400">
                  {check.reason}
                </p>
              </div>
            ))}

            {allowed.length === 0 && (
              <div className="rounded-xl border border-amber-400/20 bg-amber-400/5 p-4">
                <p className="font-semibold text-amber-300">
                  Recruitment decision unavailable
                </p>

                <p className="mt-2 text-sm text-slate-400">
                  Resolve unverified information or check
                  the current application status before
                  recording a recruitment decision.
                </p>
              </div>
            )}

            {allowed.length > 0 && (
              <section className="space-y-4 rounded-xl border border-white/10 p-4">
                <h3 className="font-semibold">
                  Record recruiter decision
                </h3>

                <label className="block text-sm">
                  Decision

                  <select
                    value={decision}
                    disabled={saving || uncertain}
                    onChange={(event) => {
                      setDecision(
                        event.target.value as
                          RecruitmentDecisionType | "",
                      );
                      setConfirmed(false);
                    }}
                    className="mt-2 w-full rounded-xl border border-white/10 bg-[#101827] p-3"
                  >
                    <option value="">
                      Select a decision
                    </option>

                    {allowed.map((item) => (
                      <option key={item} value={item}>
                        {RECRUITMENT_DECISION_LABELS[item]}
                      </option>
                    ))}
                  </select>
                </label>

                <label className="block text-sm">
                  Decision reason

                  <textarea
                    value={reason}
                    disabled={saving || uncertain}
                    maxLength={2000}
                    rows={4}
                    onChange={(event) => {
                      setReason(event.target.value);
                      setConfirmed(false);
                    }}
                    placeholder="Enter the verified, job-related reason for this decision."
                    className="mt-2 w-full rounded-xl border border-white/10 bg-[#101827] p-3"
                  />
                </label>

                <p className="text-xs text-slate-400">
                  {reason.trim().length}/2000 characters.
                  Minimum 10 characters.
                </p>

                <div className="rounded-xl bg-amber-400/5 p-3 text-xs leading-relaxed text-amber-200">
                  Recording a decision changes the
                  application status and may make it
                  eligible for notification processing.
                  This is not a preview.
                </div>

                <label className="flex items-start gap-3 text-sm">
                  <input
                    type="checkbox"
                    checked={confirmed}
                    disabled={
                      saving ||
                      uncertain ||
                      !decision ||
                      reason.trim().length < 10
                    }
                    onChange={(event) =>
                      setConfirmed(event.target.checked)
                    }
                    className="mt-1 accent-cyan-300"
                  />

                  I have reviewed the screening evidence
                  and approve this recruitment decision.
                </label>

                <button
                  type="button"
                  disabled={!canSubmit}
                  onClick={submit}
                  className={`rounded-xl px-5 py-3 text-sm font-semibold disabled:opacity-40 ${
                    decision === "rejected"
                      ? "bg-red-500 text-white"
                      : "bg-cyan-300 text-[#07111c]"
                  }`}
                >
                  {saving
                    ? "Recording decision..."
                    : "Confirm recruitment decision"}
                </button>
              </section>
            )}
          </section>
        )}

        {error && (
          <div
            role="alert"
            className="rounded-xl border border-red-400/20 bg-red-400/10 p-4 text-sm text-red-300"
          >
            {error}
          </div>
        )}
      </div>

      <footer className="flex justify-end border-t border-white/10 p-5">
        <button
          type="button"
          disabled={saving}
          onClick={close}
          className={BUTTON}
        >
          Close
        </button>
      </footer>
    </dialog>
  );
}