
"use client";

import { useRef, useState } from "react";
import { LoaderCircle, X } from "lucide-react";

import {
  getJob,
  updateJob,
  JOB_STATUSES,
  JOB_STATUS_LABELS,
  type Job,
  type JobStatus,
} from "@/lib/jobs";

import { errorMessage } from "@/lib/errors";
import { JobStatusBadge } from "./JobStatusBadge";

type Props = {
  job: Job;
  onClose: () => void;
  onSaved: () => void;
};

const DESCRIPTIONS: Record<JobStatus, string> = {
  draft: "The job is being prepared.",
  active: "The job is marked as open for recruitment.",
  paused: "The job is marked as temporarily paused.",
  closed: "The job is marked as closed.",
};

export function JobStatusDialog({
  job,
  onClose,
  onSaved,
}: Props) {
  const [status, setStatus] =
    useState<JobStatus>(job.status);

  const [confirmed, setConfirmed] = useState(false);
  const [saving, setSaving] = useState(false);
  const [uncertain, setUncertain] = useState(false);
  const [error, setError] = useState("");

  const locked = useRef(false);

  async function handleSubmit(
    event: React.FormEvent<HTMLFormElement>,
  ) {
    event.preventDefault();

    if (
      locked.current ||
      uncertain ||
      !confirmed ||
      status === job.status ||
      !JOB_STATUSES.includes(status)
    ) {
      return;
    }

    locked.current = true;
    setSaving(true);
    setError("");

    try {
      const latest = await getJob(job.id);

      if (
        latest.status !== job.status ||
        latest.updated_at !== job.updated_at
      ) {
        setUncertain(true);
        setError(
          "This job has changed. Close the dialog and refresh before continuing.",
        );
        return;
      }

      const updated = await updateJob(job.id, {
        status,
      });

      if (updated.status !== status) {
        throw new Error(
          "The updated status could not be verified.",
        );
      }
    } catch (err: unknown) {
      setUncertain(true);
      setError(
        `${errorMessage(err)} Refresh the jobs list before retrying.`,
      );
      return;
    } finally {
      locked.current = false;
      setSaving(false);
    }

    onSaved();
  }

  return (
    <dialog
      ref={(element) => {
        if (element && !element.open) {
          element.showModal();
        }
      }}
      onCancel={(event) => {
        event.preventDefault();

        if (!locked.current) {
          onClose();
        }
      }}
      aria-labelledby="job-status-title"
      className="m-auto max-h-[90vh] w-[calc(100%-2rem)] max-w-lg overflow-y-auto rounded-2xl border border-white/10 bg-[#101827] p-6 text-slate-100 shadow-2xl backdrop:bg-black/60"
    >
      <div className="mb-6 flex items-start justify-between gap-4">
        <div>
          <h2
            id="job-status-title"
            className="text-xl font-semibold"
          >
            Change job status
          </h2>

          <p className="mt-2 text-sm text-slate-400">
            {job.title}
          </p>
        </div>

        <button
          type="button"
          disabled={saving}
          onClick={onClose}
          aria-label="Close"
          className="rounded-lg p-2 text-slate-400 hover:bg-white/5 disabled:opacity-40"
        >
          <X size={19} />
        </button>
      </div>

      <form
        onSubmit={handleSubmit}
        className="space-y-5"
      >
        <div className="flex items-center justify-between rounded-xl border border-white/10 p-4">
          <span className="text-sm text-slate-400">
            Current status
          </span>

          <JobStatusBadge status={job.status} />
        </div>

        <fieldset
          disabled={saving || uncertain}
          className="space-y-3"
        >
          <legend className="mb-3 text-sm font-medium">
            Select new status
          </legend>

          {JOB_STATUSES.map((item) => (
            <label
              key={item}
              className={`flex cursor-pointer items-start gap-3 rounded-xl border p-4 transition ${
                status === item
                  ? "border-cyan-300/50 bg-cyan-300/5"
                  : "border-white/10 hover:bg-white/5"
              }`}
            >
              <input
                type="radio"
                name="job-status"
                checked={status === item}
                onChange={() => {
                  setStatus(item);
                  setConfirmed(false);
                  setError("");
                }}
                className="mt-1 accent-cyan-300"
              />

              <div>
                <p className="text-sm font-medium">
                  {JOB_STATUS_LABELS[item]}
                </p>

                <p className="mt-1 text-xs leading-5 text-slate-400">
                  {DESCRIPTIONS[item]}
                </p>
              </div>
            </label>
          ))}

          {status === "active" && (
            <p className="rounded-xl border border-amber-400/20 bg-amber-400/5 p-3 text-xs leading-5 text-amber-300">
              Screening criteria cannot be edited while
              this job is active. Pause the job before
              modifying its requirements.
            </p>
          )}

          {status !== job.status && (
            <label className="flex items-start gap-3 rounded-xl border border-white/10 p-3">
              <input
                type="checkbox"
                checked={confirmed}
                onChange={(event) =>
                  setConfirmed(event.target.checked)
                }
                className="mt-1 accent-cyan-300"
              />

              <span className="text-sm leading-5 text-slate-300">
                I confirm changing this job from{" "}
                {JOB_STATUS_LABELS[job.status]} to{" "}
                {JOB_STATUS_LABELS[status]}.
              </span>
            </label>
          )}
        </fieldset>

        {error && (
          <div
            role="alert"
            className="rounded-xl border border-red-400/20 bg-red-400/10 p-3 text-sm text-red-300"
          >
            {error}
          </div>
        )}

        <div className="flex justify-end gap-3 border-t border-white/10 pt-5">
          <button
            type="button"
            disabled={saving}
            onClick={onClose}
            className="rounded-xl border border-white/10 px-4 py-2.5 text-sm hover:bg-white/5 disabled:opacity-40"
          >
            {uncertain ? "Close" : "Cancel"}
          </button>

          <button
            type="submit"
            disabled={
              saving ||
              uncertain ||
              !confirmed ||
              status === job.status
            }
            className="flex items-center gap-2 rounded-xl bg-cyan-300 px-5 py-2.5 text-sm font-semibold text-[#07111c] hover:bg-cyan-200 disabled:cursor-not-allowed disabled:opacity-40"
          >
            {saving && (
              <LoaderCircle
                size={16}
                className="animate-spin"
              />
            )}

            {saving ? "Saving..." : "Update status"}
          </button>
        </div>
      </form>
    </dialog>
  );
}
