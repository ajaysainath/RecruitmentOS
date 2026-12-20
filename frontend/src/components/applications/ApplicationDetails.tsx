"use client";

import { useEffect, useRef } from "react";

import { X } from "lucide-react";

import type { Application } from "@/lib/applications";
import type { Candidate } from "@/lib/candidates";
import type { Job } from "@/lib/jobs";

import {
  ApplicationStatusBadge,
} from "./ApplicationStatusBadge";

type Props = {
  application: Application;
  candidate?: Candidate;
  job: Job;
  onClose: () => void;
};

function formatDate(value: string) {
  const date = new Date(value);

  return Number.isNaN(date.getTime())
    ? "Unavailable"
    : date.toLocaleString("en-IN", {
        day: "2-digit",
        month: "short",
        year: "numeric",
        hour: "2-digit",
        minute: "2-digit",
      });
}

function Field({
  label,
  value,
}: {
  label: string;
  value?: string | null;
}) {
  return (
    <div className="min-w-0">
      <p className="text-xs text-slate-400">
        {label}
      </p>

      <p className="mt-1 break-all text-sm text-slate-200">
        {value || "Unavailable"}
      </p>
    </div>
  );
}

export function ApplicationDetails({
  application,
  candidate,
  job,
  onClose,
}: Props) {
  const dialogRef =
    useRef<HTMLDialogElement>(null);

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

  return (
    <dialog
      ref={dialogRef}
      aria-labelledby="application-details-title"
      onCancel={(event) => {
        event.preventDefault();
        onClose();
      }}
      className="m-auto max-h-[90vh] w-[calc(100%-2rem)] max-w-2xl overflow-y-auto rounded-2xl border border-white/10 bg-[#101827] text-slate-100 shadow-2xl backdrop:bg-black/70"
    >
      <div className="flex items-start justify-between border-b border-white/10 p-6">
        <div>
          <h2
            id="application-details-title"
            className="text-xl font-semibold"
          >
            Application details
          </h2>

          <p className="mt-2 text-sm text-slate-400">
            Candidate and job application information.
          </p>
        </div>

        <button
          type="button"
          aria-label="Close application details"
          onClick={onClose}
          className="rounded-lg p-2 text-slate-400 hover:bg-white/5"
        >
          <X size={20} />
        </button>
      </div>

      <div className="space-y-6 p-6">
        <section className="rounded-xl border border-white/10 bg-white/[0.02] p-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <p className="text-lg font-semibold">
                {candidate?.name ??
                  "Candidate details unavailable"}
              </p>

              <p className="mt-1 text-sm text-slate-400">
                {candidate?.email ??
                  "Email unavailable"}
              </p>
            </div>

            <ApplicationStatusBadge
              status={application.status}
            />
          </div>
        </section>

        <section>
          <h3 className="mb-4 text-sm font-semibold">
            Job information
          </h3>

          <div className="grid gap-5 sm:grid-cols-2">
            <Field
              label="Job title"
              value={job.title}
            />

            <Field
              label="Department"
              value={job.department}
            />

            <Field
              label="Location"
              value={job.location}
            />

            <Field
              label="Job status"
              value={job.status}
            />
          </div>
        </section>

        <section className="border-t border-white/10 pt-5">
          <h3 className="mb-4 text-sm font-semibold">
            Candidate information
          </h3>

          <div className="grid gap-5 sm:grid-cols-2">
            <Field
              label="Full name"
              value={candidate?.name}
            />

            <Field
              label="Email address"
              value={candidate?.email}
            />

            <Field
              label="Phone number"
              value={candidate?.phone}
            />

            <Field
              label="Source"
              value={candidate?.source}
            />
          </div>
        </section>

        <section className="border-t border-white/10 pt-5">
          <h3 className="mb-4 text-sm font-semibold">
            Application information
          </h3>

          <div className="grid gap-5 sm:grid-cols-2">
            <Field
              label="Application ID"
              value={application.id}
            />

            <Field
              label="Candidate ID"
              value={application.candidate_id}
            />

            <Field
              label="Applied on"
              value={formatDate(
                application.created_at,
              )}
            />

            <Field
              label="Last updated"
              value={formatDate(
                application.updated_at,
              )}
            />
          </div>
        </section>

        <div className="rounded-xl border border-cyan-300/10 bg-cyan-300/5 p-4 text-xs leading-relaxed text-slate-400">
          Application status represents the
          candidate&apos;s progress for this
          specific job. It is separate from
          screening eligibility and the general
          candidate profile status.
        </div>
      </div>

      <div className="flex justify-end border-t border-white/10 p-5">
        <button
          type="button"
          onClick={onClose}
          className="rounded-xl border border-white/10 px-5 py-2.5 text-sm hover:bg-white/5"
        >
          Close
        </button>
      </div>
    </dialog>
  );
}