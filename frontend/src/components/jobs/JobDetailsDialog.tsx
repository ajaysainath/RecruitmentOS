
"use client";

import { Modal } from "@/components/ui/Modal";
import { JobStatusBadge } from "./JobStatusBadge";
import type { Job } from "@/lib/jobs";

function RuleList({
  label,
  items,
}: {
  label: string;
  items?: string[];
}) {
  return (
    <div>
      <p className="mb-2 text-xs font-medium text-slate-400">
        {label}
      </p>

      {items?.length ? (
        <div className="flex flex-wrap gap-2">
          {items.map((item, index) => (
            <span
              key={`${item}-${index}`}
              className="rounded-lg border border-cyan-300/15 bg-cyan-300/5 px-2.5 py-1 text-xs text-cyan-200"
            >
              {item}
            </span>
          ))}
        </div>
      ) : (
        <p className="text-sm text-slate-500">
          No restrictions configured
        </p>
      )}
    </div>
  );
}

export function JobDetailsDialog({
  job,
  onClose,
}: {
  job: Job;
  onClose: () => void;
}) {
  const rules = job.screening_rules;

  return (
    <Modal title="Job details" onClose={onClose}>
      <div className="max-h-[70vh] space-y-5 overflow-y-auto pr-1">
        <div className="flex items-start justify-between gap-3">
          <h3 className="text-xl font-semibold">
            {job.title}
          </h3>

          <JobStatusBadge status={job.status} />
        </div>

        <div className="grid grid-cols-2 gap-4 rounded-xl border border-white/[0.07] p-4">
          <div>
            <p className="text-xs text-slate-500">
              Department
            </p>
            <p className="mt-1 text-sm">
              {job.department || "Not specified"}
            </p>
          </div>

          <div>
            <p className="text-xs text-slate-500">
              Location
            </p>
            <p className="mt-1 text-sm">
              {job.location || "Not specified"}
            </p>
          </div>
        </div>

        <div>
          <h4 className="mb-2 text-sm font-medium">
            Job description
          </h4>

          <p className="whitespace-pre-wrap break-words text-sm leading-6 text-slate-400">
            {job.description || "No description provided."}
          </p>
        </div>

        <div className="space-y-4 border-t border-white/[0.07] pt-5">
          <h4 className="font-semibold">
            Screening criteria
          </h4>

          <RuleList
            label="Required skills"
            items={rules?.required_skills}
          />

          <div className="grid grid-cols-2 gap-4">
            <div>
              <p className="text-xs text-slate-400">
                Minimum experience
              </p>
              <p className="mt-1 text-sm">
                {rules?.minimum_experience ?? 0} years
              </p>
            </div>

            <div>
              <p className="text-xs text-slate-400">
                Maximum experience
              </p>
              <p className="mt-1 text-sm">
                {rules?.maximum_experience == null
                  ? "No maximum"
                  : `${rules.maximum_experience} years`}
              </p>
            </div>
          </div>

          <RuleList
            label="Accepted qualifications"
            items={rules?.accepted_qualifications}
          />

          <RuleList
            label="Eligible locations"
            items={rules?.eligible_locations}
          />
        </div>

        <button
          type="button"
          onClick={onClose}
          className="w-full rounded-xl border border-white/10 px-4 py-2.5 text-sm transition hover:bg-white/5"
        >
          Close
        </button>
      </div>
    </Modal>
  );
}
