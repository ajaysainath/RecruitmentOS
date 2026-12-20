"use client";

import { useEffect, useRef, useState } from "react";
import { X, ShieldCheck } from "lucide-react";

import {
  previewJobScreening,
  runJobScreening,
  SCREENING_OUTCOME_LABELS,
  type BatchScreeningPreview,
  type StoredScreeningResponse,
} from "@/lib/applications";

import { errorMessage } from "@/lib/errors";
import type { Job } from "@/lib/jobs";

type Props = {
  job: Job;
  onClose: () => void;
};

const BUTTON =
  "rounded-xl border border-white/10 px-4 py-2.5 text-sm hover:bg-white/5 disabled:opacity-40";

const OUTCOME_COLORS = {
  eligible: "bg-emerald-400/10 text-emerald-300",
  ineligible: "bg-red-400/10 text-red-300",
  needs_review: "bg-amber-400/10 text-amber-300",
};

const CHECK_COLORS = {
  pass: "text-emerald-300",
  fail: "text-red-300",
  unknown: "text-amber-300",
};

export function ScreeningDialog({
  job,
  onClose,
}: Props) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const locked = useRef(false);

  const [preview, setPreview] =
    useState<BatchScreeningPreview | null>(null);

  const [stored, setStored] =
    useState<StoredScreeningResponse | null>(null);

  const [busy, setBusy] =
    useState<"preview" | "run" | null>(null);

  const [confirmed, setConfirmed] = useState(false);
  const [uncertain, setUncertain] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    const dialog = dialogRef.current;

    if (dialog && !dialog.open) {
      dialog.showModal();
    }

    return () => {
      if (dialog?.open) {
        dialog.close();
      }
    };
  }, []);

  function close() {
    if (!locked.current) {
      onClose();
    }
  }

  async function loadPreview() {
    if (locked.current || uncertain) return;

    locked.current = true;
    setBusy("preview");
    setError("");
    setConfirmed(false);
    setStored(null);
    setPreview(null);

    try {
      const response = await previewJobScreening(job.id);

      if (response.job_id !== job.id) {
        throw new Error("Unexpected screening response.");
      }

      setPreview(response);
    } catch (err: unknown) {
      setError(errorMessage(err));
    } finally {
      locked.current = false;
      setBusy(null);
    }
  }

  async function storeResults() {
    if (
      locked.current ||
      uncertain ||
      !preview ||
      !confirmed ||
      preview.total === 0 ||
      stored
    ) {
      return;
    }

    locked.current = true;
    setBusy("run");
    setError("");

    try {
      const response = await runJobScreening(job.id);

      if (
        response.job_id !== job.id ||
        response.total !== response.results.length
      ) {
        throw new Error("Unexpected stored screening response.");
      }

      setStored(response);
      setConfirmed(false);
    } catch (err: unknown) {
      setUncertain(true);

      setError(
        `${errorMessage(err)} Close this dialog and refresh before attempting another screening run. Some results may already have been recorded.`,
      );
    } finally {
      locked.current = false;
      setBusy(null);
    }
  }

  const summary = stored ?? preview;

  return (
    <dialog
      ref={dialogRef}
      aria-labelledby="screening-title"
      onCancel={(event) => {
        event.preventDefault();
        close();
      }}
      className="m-auto max-h-[90vh] w-[calc(100%-2rem)] max-w-5xl overflow-y-auto rounded-2xl border border-white/10 bg-[#101827] text-slate-100 shadow-2xl backdrop:bg-black/70"
    >
      <div className="flex items-start justify-between border-b border-white/10 p-6">
        <div>
          <h2
            id="screening-title"
            className="flex items-center gap-3 text-xl font-semibold"
          >
            <ShieldCheck
              size={23}
              className="text-cyan-300"
            />
            Candidate screening
          </h2>

          <p className="mt-2 text-sm text-slate-400">
            Evaluate applications against configured job criteria.
          </p>
        </div>

        <button
          type="button"
          aria-label="Close screening"
          disabled={!!busy}
          onClick={close}
          className="rounded-lg p-2 hover:bg-white/5 disabled:opacity-40"
        >
          <X size={20} />
        </button>
      </div>

      <div className="space-y-5 p-6">
        <div className="rounded-xl border border-white/10 p-4">
          <p className="text-xs text-slate-400">
            Selected job
          </p>

          <p className="mt-1 font-semibold">
            {job.title}
          </p>

          <p className="mt-1 text-xs text-slate-400">
            {job.department ?? "No department"}
            {" | "}
            {job.location ?? "No location"}
          </p>
        </div>

        <div className="rounded-xl border border-cyan-300/10 bg-cyan-300/5 p-4 text-sm leading-relaxed text-slate-300">
          Screening is separate from recruitment decisions.
          Missing information requires review and does not
          automatically reject a candidate. Screening does
          not authorize email delivery.
        </div>

        <button
          type="button"
          onClick={loadPreview}
          disabled={!!busy || uncertain}
          className="rounded-xl bg-cyan-300 px-5 py-3 text-sm font-semibold text-[#07111c] hover:bg-cyan-200 disabled:opacity-40"
        >
          {busy === "preview"
            ? "Evaluating applications..."
            : preview
              ? "Refresh screening preview"
              : "Preview screening"}
        </button>

        {summary && (
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            {[
              {
                label: "Total",
                value: summary.total,
                color: "text-slate-100",
              },
              {
                label: "Eligible",
                value: summary.eligible,
                color: "text-emerald-300",
              },
              {
                label: "Ineligible",
                value: summary.ineligible,
                color: "text-red-300",
              },
              {
                label: "Needs review",
                value: summary.needs_review,
                color: "text-amber-300",
              },
            ].map((item) => (
              <div
                key={item.label}
                className="rounded-xl border border-white/10 p-4"
              >
                <p className="text-xs text-slate-400">
                  {item.label}
                </p>

                <p className={`mt-2 text-2xl font-semibold ${item.color}`}>
                  {item.value}
                </p>
              </div>
            ))}
          </div>
        )}

        {preview && !stored && (
          <section className="space-y-3">
            <h3 className="font-semibold">
              Screening preview
            </h3>

            {preview.total === 0 && (
              <p className="rounded-xl border border-white/10 p-5 text-sm text-slate-400">
                No applications are available for screening.
              </p>
            )}

            {preview.results.map((item) => (
              <details
                key={item.application_id}
                className="rounded-xl border border-white/10 p-4"
              >
                <summary className="cursor-pointer">
                  <span className="inline-flex flex-wrap items-center gap-3">
                    <span className="font-medium">
                      {item.candidate_name}
                    </span>

                    <span
                      className={`rounded-full px-3 py-1 text-xs ${OUTCOME_COLORS[item.outcome]}`}
                    >
                      {SCREENING_OUTCOME_LABELS[item.outcome]}
                    </span>
                  </span>
                </summary>

                <div className="mt-4 space-y-3">
                  {item.checks.map((check, index) => (
                    <div
                      key={`${check.field}:${index}`}
                      className="rounded-lg bg-white/[0.03] p-3"
                    >
                      <div className="flex justify-between gap-3">
                        <p className="text-sm font-medium capitalize">
                          {check.field}
                        </p>

                        <p className={`text-xs uppercase ${CHECK_COLORS[check.result]}`}>
                          {check.result}
                        </p>
                      </div>

                      <p className="mt-2 text-xs leading-relaxed text-slate-400">
                        {check.reason}
                      </p>
                    </div>
                  ))}
                </div>
              </details>
            ))}
          </section>
        )}

        {preview && preview.total > 0 && !stored && (
          <section className="space-y-4 rounded-xl border border-amber-400/20 bg-amber-400/5 p-4">
            <p className="text-sm font-medium text-amber-200">
              Store screening results
            </p>

            <p className="text-xs leading-relaxed text-slate-400">
              This operation evaluates every application for
              the selected job again and records screening
              results and internal automation events.
              Results may differ from the preview if candidate
              information or job criteria have changed.
            </p>

            <label className="flex items-start gap-3 text-sm text-slate-300">
              <input
                type="checkbox"
                checked={confirmed}
                disabled={!!busy || uncertain}
                onChange={(event) =>
                  setConfirmed(event.target.checked)
                }
                className="mt-1 accent-cyan-300"
              />

              I confirm that screening results should be
              recorded for this job.
            </label>

            <button
              type="button"
              disabled={
                !!busy ||
                uncertain ||
                !confirmed
              }
              onClick={storeResults}
              className="rounded-xl bg-cyan-300 px-5 py-3 text-sm font-semibold text-[#07111c] disabled:opacity-40"
            >
              {busy === "run"
                ? "Recording results..."
                : "Run and store screening"}
            </button>
          </section>
        )}

        {stored && (
          <section className="space-y-4">
            <div
              role="status"
              className="rounded-xl border border-emerald-400/20 bg-emerald-400/10 p-4"
            >
              <p className="font-semibold text-emerald-300">
                Screening results recorded successfully.
              </p>

              <p className="mt-2 text-sm text-slate-300">
                Newly created: {stored.newly_created}
                {" | "}
                Reused: {stored.reused}
              </p>
            </div>

            {stored.results.map((item) => {
              const candidate = preview?.results.find(
                (entry) =>
                  entry.application_id === item.application_id &&
                  entry.candidate_id === item.candidate_id,
              );

              return (
                <div
                  key={item.application_id}
                  className="space-y-2 rounded-xl border border-white/10 p-4"
                >
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <p className="font-medium">
                      {candidate?.candidate_name ??
                        item.candidate_id}
                    </p>

                    <span
                      className={`rounded-full px-3 py-1 text-xs ${OUTCOME_COLORS[item.outcome]}`}
                    >
                      {SCREENING_OUTCOME_LABELS[item.outcome]}
                    </span>
                  </div>

                  <p className="break-all text-xs text-slate-400">
                    Screening result ID:{" "}
                    {item.screening_result_id}
                  </p>

                  <p className="text-xs text-slate-400">
                    {item.newly_created
                      ? "New result"
                      : "Existing result reused"}
                  </p>
                </div>
              );
            })}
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

      <div className="flex justify-end border-t border-white/10 p-5">
        <button
          type="button"
          disabled={!!busy}
          onClick={close}
          className={BUTTON}
        >
          Close
        </button>
      </div>
    </dialog>
  );
}