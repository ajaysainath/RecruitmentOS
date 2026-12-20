
"use client";

import { useEffect, useState } from "react";

import {
  BriefcaseBusiness,
  ChevronLeft,
  ChevronRight,
  RefreshCw,
  Plus,
  Pencil,
  ShieldCheck,
  CircleDot,
} from "lucide-react";

import { JobsTable } from "@/components/jobs/JobsTable";
import { JobDetailsDialog } from "@/components/jobs/JobDetailsDialog";
import { JobFormDialog } from "@/components/jobs/JobFormDialog";
import { ScreeningRulesDialog } from "@/components/jobs/ScreeningRulesDialog";
import { JobStatusDialog } from "@/components/jobs/JobStatusDialog";

import { useAuth } from "@/lib/auth-context";
import { hasRole } from "@/lib/roles";
import { errorMessage } from "@/lib/errors";

import {
  listJobs,
  type Job,
  type JobList,
} from "@/lib/jobs";

const PAGE_SIZE = 20;

type ListResult = {
  key: string;
  data: JobList | null;
  error: string | null;
};

type DialogState =
  | { mode: "create" }
  | { mode: "edit"; job: Job }
  | { mode: "screening"; job: Job }
  | { mode: "status"; job: Job }
  | { mode: "view"; job: Job }
  | null;

export default function JobsPage() {
  const { user } = useAuth();

  const canEdit = hasRole(
    user?.memberships[0]?.role,
    "recruiter",
  );

  const [page, setPage] = useState(1);
  const [reload, setReload] = useState(0);

  const [dialog, setDialog] =
    useState<DialogState>(null);

  const [editId, setEditId] = useState("");
  const [notice, setNotice] = useState("");

  const [result, setResult] = useState<ListResult>({
    key: "",
    data: null,
    error: null,
  });

  const requestKey = `${page}:${reload}`;

  useEffect(() => {
    let cancelled = false;

    listJobs(page, PAGE_SIZE)
      .then((data) => {
        if (!cancelled) {
          setResult({
            key: requestKey,
            data,
            error: null,
          });
        }
      })
      .catch((err: unknown) => {
        if (!cancelled) {
          setResult({
            key: requestKey,
            data: null,
            error: errorMessage(err),
          });
        }
      });

    return () => {
      cancelled = true;
    };
  }, [page, requestKey]);

  const loading = result.key !== requestKey;
  const data = loading ? null : result.data;
  const error = loading ? null : result.error;

  const total = data?.total ?? 0;

  const lastPage = Math.max(
    1,
    Math.ceil(total / PAGE_SIZE),
  );

  const selectedEditJob = data?.items.find(
    (job) => job.id === editId,
  );

  function refresh() {
    setEditId("");
    setReload((value) => value + 1);
  }

  function afterSave() {
    setNotice(
      dialog?.mode === "create"
        ? "Job created successfully."
        : dialog?.mode === "screening"
          ? "Screening criteria updated successfully."
          : dialog?.mode === "status"
            ? "Job status updated successfully."
            : "Job updated successfully.",
    );

    setDialog(null);
    setPage(1);
    refresh();
  }

  function closeForm() {
    setDialog(null);
    refresh();
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight sm:text-3xl">
            Jobs
          </h1>

          <p className="mt-2 text-sm text-slate-400">
            Manage job openings and recruitment requirements.
          </p>
        </div>

        <div className="flex flex-wrap gap-3">
          <button
            type="button"
            onClick={refresh}
            disabled={loading}
            className="flex items-center justify-center gap-2 rounded-xl border border-white/10 px-4 py-3 text-sm text-slate-300 hover:bg-white/5 disabled:opacity-50"
          >
            <RefreshCw
              size={16}
              className={loading ? "animate-spin" : ""}
            />
            Refresh
          </button>

          {canEdit && (
            <button
              type="button"
              onClick={() => {
                setNotice("");
                setDialog({ mode: "create" });
              }}
              className="flex items-center justify-center gap-2 rounded-xl bg-cyan-300 px-4 py-3 text-sm font-semibold text-[#07111c] hover:bg-cyan-200"
            >
              <Plus size={17} />
              Create job
            </button>
          )}
        </div>
      </div>

      {notice && (
        <div
          role="status"
          className="flex items-center justify-between rounded-xl border border-emerald-400/20 bg-emerald-400/10 px-4 py-3 text-sm text-emerald-300"
        >
          {notice}

          <button
            type="button"
            onClick={() => setNotice("")}
            className="text-xs underline"
          >
            Dismiss
          </button>
        </div>
      )}

      <div className="rounded-2xl border border-white/[0.07] bg-[#101827] p-5 sm:max-w-xs">
        <div className="flex items-center justify-between">
          <p className="text-sm text-slate-400">
            Total jobs
          </p>

          <div className="rounded-xl bg-cyan-300/10 p-3 text-cyan-300">
            <BriefcaseBusiness size={20} />
          </div>
        </div>

        <p className="mt-3 text-3xl font-semibold">
          {data ? total : "Unavailable"}
        </p>

        <p className="mt-2 text-xs text-slate-500">
          Jobs in your organization
        </p>
      </div>

      <div className="overflow-hidden rounded-2xl border border-white/[0.07] bg-[#101827]">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-white/[0.07] px-5 py-4">
          <h2 className="font-medium">All jobs</h2>

          {canEdit && !!data?.items.length && (
            <div className="flex flex-wrap items-center gap-2">
              <select
                aria-label="Select job to edit"
                value={editId}
                onChange={(e) => setEditId(e.target.value)}
                className="max-w-64 rounded-lg border border-white/10 bg-[#101827] px-3 py-2 text-sm text-slate-300"
              >
                <option value="">Select job to edit</option>

                {data.items.map((job) => (
                  <option key={job.id} value={job.id}>
                    {job.title}
                  </option>
                ))}
              </select>

              <button
                type="button"
                disabled={!selectedEditJob}
                onClick={() => {
                  if (selectedEditJob) {
                    setNotice("");
                    setDialog({
                      mode: "edit",
                      job: selectedEditJob,
                    });
                  }
                }}
                className="flex items-center gap-2 rounded-lg border border-white/10 px-3 py-2 text-sm text-slate-300 hover:bg-white/5 disabled:opacity-30"
              >
                <Pencil size={14} />
                Edit
              </button>

              <button
                type="button"
                disabled={
                  !selectedEditJob ||
                  selectedEditJob.status === "active"
                }
                title={
                  selectedEditJob?.status === "active"
                    ? "Pause the job before editing screening criteria"
                    : "Edit screening criteria"
                }
                onClick={() => {
                  if (
                    selectedEditJob &&
                    selectedEditJob.status !== "active"
                  ) {
                    setNotice("");
                    setDialog({
                      mode: "screening",
                      job: selectedEditJob,
                    });
                  }
                }}
                className="flex items-center gap-2 rounded-lg border border-white/10 px-3 py-2 text-sm text-slate-300 hover:bg-white/5 disabled:opacity-30"
              >
                <ShieldCheck size={14} />
                Screening criteria
              </button>

              <button
                type="button"
                disabled={!selectedEditJob}
                onClick={() => {
                  if (selectedEditJob) {
                    setNotice("");
                    setDialog({
                      mode: "status",
                      job: selectedEditJob,
                    });
                  }
                }}
                className="flex items-center gap-2 rounded-lg border border-white/10 px-3 py-2 text-sm text-slate-300 hover:bg-white/5 disabled:opacity-30"
              >
                <CircleDot size={14} />
                Change status
              </button>
            </div>
          )}
        </div>

        {loading ? (
          <div
            aria-busy="true"
            aria-label="Loading jobs"
            className="space-y-4 p-5"
          >
            {Array.from({ length: 4 }, (_, index) => (
              <div
                key={index}
                className="h-12 animate-pulse rounded-lg bg-white/[0.04]"
              />
            ))}
          </div>
        ) : error ? (
          <div
            role="alert"
            className="space-y-4 px-6 py-16 text-center"
          >
            <p className="text-sm text-red-300">
              {error}
            </p>

            <button
              type="button"
              onClick={refresh}
              className="rounded-xl border border-white/10 px-4 py-2 text-sm hover:bg-white/5"
            >
              Try again
            </button>
          </div>
        ) : data && data.items.length > 0 ? (
          <JobsTable
            items={data.items}
            onView={(job) =>
              setDialog({ mode: "view", job })
            }
          />
        ) : (
          <div className="flex flex-col items-center px-6 py-16 text-center">
            <div className="mb-4 rounded-2xl bg-cyan-300/10 p-4 text-cyan-300">
              <BriefcaseBusiness size={25} />
            </div>

            <h3 className="font-semibold">
              No jobs on this page
            </h3>

            <p className="mt-2 text-sm text-slate-400">
              {total === 0
                ? "Your organization has no job openings yet."
                : "Return to an earlier page."}
            </p>
          </div>
        )}

        {data && (
          <div className="flex items-center justify-between border-t border-white/[0.07] px-5 py-3 text-xs text-slate-500">
            <span>
              {total} {total === 1 ? "job" : "jobs"} · Page{" "}
              {page} of {lastPage}
            </span>

            <div className="flex gap-1">
              <button
                type="button"
                disabled={page <= 1}
                onClick={() => {
                  setEditId("");
                  setPage((p) => p - 1);
                }}
                aria-label="Previous page"
                className="rounded-lg p-2 hover:bg-white/5 disabled:opacity-30"
              >
                <ChevronLeft size={17} />
              </button>

              <button
                type="button"
                disabled={page >= lastPage}
                onClick={() => {
                  setEditId("");
                  setPage((p) => p + 1);
                }}
                aria-label="Next page"
                className="rounded-lg p-2 hover:bg-white/5 disabled:opacity-30"
              >
                <ChevronRight size={17} />
              </button>
            </div>
          </div>
        )}
      </div>

      {dialog?.mode === "view" && (
        <JobDetailsDialog
          job={dialog.job}
          onClose={() => setDialog(null)}
        />
      )}

      {canEdit && dialog?.mode === "create" && (
        <JobFormDialog
          onClose={closeForm}
          onSaved={afterSave}
        />
      )}

      {canEdit && dialog?.mode === "status" && (
        <JobStatusDialog
          key={dialog.job.id}
          job={dialog.job}
          onClose={closeForm}
          onSaved={afterSave}
        />
      )}

      {canEdit && dialog?.mode === "screening" && (
        <ScreeningRulesDialog
          key={dialog.job.id}
          job={dialog.job}
          onClose={closeForm}
          onSaved={afterSave}
        />
      )}

      {canEdit && dialog?.mode === "edit" && (
        <JobFormDialog
          key={dialog.job.id}
          job={dialog.job}
          onClose={closeForm}
          onSaved={afterSave}
        />
      )}
    </div>
  );
}
