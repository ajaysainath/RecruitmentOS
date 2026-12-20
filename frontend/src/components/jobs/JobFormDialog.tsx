
"use client";

import { useRef, useState } from "react";
import { LoaderCircle, X } from "lucide-react";

import {
  createJob,
  updateJob,
  type Job,
  type JobInput,
} from "@/lib/jobs";

import { ApiError } from "@/lib/api";
import { errorMessage } from "@/lib/errors";

type Props = {
  job?: Job;
  onClose: () => void;
  onSaved: () => void;
};

const INPUT_STYLE =
  "w-full rounded-xl border border-white/10 bg-white/[0.03] px-3.5 py-3 text-sm text-slate-100 outline-none transition focus:border-cyan-300/50 disabled:opacity-50";

export function JobFormDialog({
  job,
  onClose,
  onSaved,
}: Props) {
  const [title, setTitle] = useState(job?.title ?? "");
  const [department, setDepartment] = useState(
    job?.department ?? "",
  );
  const [location, setLocation] = useState(
    job?.location ?? "",
  );
  const [description, setDescription] = useState(
    job?.description ?? "",
  );

  const [saving, setSaving] = useState(false);
  const [uncertain, setUncertain] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const locked = useRef(false);

  async function handleSubmit(
    event: React.FormEvent<HTMLFormElement>,
  ) {
    event.preventDefault();

    if (locked.current || uncertain) return;

    setError(null);

    const cleanTitle = title.trim();

    if (!cleanTitle || cleanTitle.length > 150) {
      setError("Enter a job title between 1 and 150 characters.");
      return;
    }

    if (
      department.trim().length > 150 ||
      location.trim().length > 150 ||
      description.trim().length > 10000
    ) {
      setError("One or more fields exceed the allowed length.");
      return;
    }

    const payload: JobInput = {
      title: cleanTitle,
      department: department.trim() || null,
      location: location.trim() || null,
      description: description.trim() || null,
    };

    locked.current = true;
    setSaving(true);

    try {
      if (job) {
        await updateJob(job.id, payload);
      } else {
        await createJob(payload);
      }
    } catch (err: unknown) {
      if (
        !(err instanceof ApiError) ||
        err.status === 0 ||
        err.status === 401 ||
        err.status >= 500
      ) {
        setUncertain(true);
        setError(
          "The save could not be confirmed. Close this form and refresh the jobs list before trying again.",
        );
      } else {
        setError(errorMessage(err));
      }

      return;
    } finally {
      locked.current = false;
      setSaving(false);
    }

    onSaved();
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4 backdrop-blur-sm">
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
        aria-labelledby="job-form-title"
        className="m-auto max-h-[90vh] w-[calc(100%-2rem)] max-w-xl overflow-y-auto rounded-2xl border border-white/10 bg-[#101827] p-6 text-slate-100 shadow-2xl backdrop:bg-black/60"
      >
        <div className="mb-6 flex items-start justify-between gap-4">
          <div>
            <h2
              id="job-form-title"
              className="text-xl font-semibold"
            >
              {job ? "Edit job" : "Create job"}
            </h2>

            <p className="mt-2 text-sm text-slate-400">
              {job
                ? "Update the existing job information."
                : "Add a new opening to your recruitment workspace."}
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

        <form onSubmit={handleSubmit} className="space-y-5">
          <fieldset
            disabled={saving || uncertain}
            className="space-y-5"
          >
            <label className="block">
              <span className="mb-2 block text-sm font-medium">
                Job title <span className="text-red-400">*</span>
              </span>

              <input
                autoFocus
                required
                maxLength={150}
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="e.g. AI Engineer"
                className={INPUT_STYLE}
              />
            </label>

            <div className="grid gap-4 sm:grid-cols-2">
              <label className="block">
                <span className="mb-2 block text-sm font-medium">
                  Department
                </span>

                <input
                  maxLength={150}
                  value={department}
                  onChange={(e) => setDepartment(e.target.value)}
                  placeholder="e.g. Engineering"
                  className={INPUT_STYLE}
                />
              </label>

              <label className="block">
                <span className="mb-2 block text-sm font-medium">
                  Location
                </span>

                <input
                  maxLength={150}
                  value={location}
                  onChange={(e) => setLocation(e.target.value)}
                  placeholder="e.g. Hyderabad"
                  className={INPUT_STYLE}
                />
              </label>
            </div>

            <label className="block">
              <span className="mb-2 block text-sm font-medium">
                Job description
              </span>

              <textarea
                rows={6}
                maxLength={10000}
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                placeholder="Describe responsibilities, requirements and expectations..."
                className={`${INPUT_STYLE} resize-y`}
              />

              <span className="mt-1 block text-right text-xs text-slate-500">
                {description.length}/10000
              </span>
            </label>
          </fieldset>

          {!job && (
            <div className="rounded-xl border border-cyan-300/10 bg-cyan-300/5 p-3 text-xs leading-5 text-cyan-200">
              Screening criteria and job status can be configured
              separately after creation.
            </div>
          )}

          {error && (
            <div
              role="alert"
              className="rounded-xl border border-red-400/20 bg-red-400/10 p-3 text-sm text-red-300"
            >
              {error}
            </div>
          )}

          <div className="flex justify-end gap-3 border-t border-white/[0.07] pt-5">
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
              disabled={saving || uncertain || !title.trim()}
              className="flex items-center gap-2 rounded-xl bg-cyan-300 px-5 py-2.5 text-sm font-semibold text-[#07111c] transition hover:bg-cyan-200 disabled:cursor-not-allowed disabled:opacity-40"
            >
              {saving && (
                <LoaderCircle size={16} className="animate-spin" />
              )}

              {saving
                ? "Saving..."
                : job
                  ? "Save changes"
                  : "Create job"}
            </button>
          </div>
        </form>
      </dialog>
    </div>
  );
}
