"use client";

import { useEffect, useState } from "react";

import {
  ClipboardList,
  RefreshCw,
  Search,
  ChevronLeft,
  ChevronRight,
  Eye,
  UserPlus,
  ShieldCheck,
} from "lucide-react";

import {
  listApplications,
  APPLICATION_STATUSES,
  APPLICATION_STATUS_LABELS,
  type Application,
  type ApplicationList,
  type ApplicationStatus,
} from "@/lib/applications";

import {
  listJobs,
  type JobList,
} from "@/lib/jobs";

import {
  listCandidates,
  type Candidate,
} from "@/lib/candidates";

import { errorMessage } from "@/lib/errors";
import { useAuth } from "@/lib/auth-context";
import { hasRole } from "@/lib/roles";
import { ApplicationFormDialog } from "@/components/applications/ApplicationFormDialog";
import { ScreeningDialog } from "@/components/applications/ScreeningDialog";
import { RecruitmentDecisionDialog } from "@/components/applications/RecruitmentDecisionDialog";

import {
  ApplicationStatusBadge,
} from "@/components/applications/ApplicationStatusBadge";

import {
  ApplicationDetails,
} from "@/components/applications/ApplicationDetails";

const JOB_PAGE_SIZE = 20;
const TABLE_PAGE_SIZE = 20;

const BUTTON =
  "inline-flex items-center justify-center gap-2 rounded-lg border border-white/10 px-3 py-2 text-sm text-slate-300 hover:bg-white/5 disabled:opacity-30";

const INPUT =
  "rounded-lg border border-white/10 bg-[#101827] px-3 py-2.5 text-sm text-slate-300 outline-none focus:border-cyan-300/50";

type Result<T> = {
  key: string;
  data: T | null;
  error: string | null;
};

type ApplicationData = {
  applications: ApplicationList;
  candidates: Record<string, Candidate>;
  candidateWarning: string | null;
};

async function loadCandidates(
  applications: Application[],
) {
  const remaining = new Set(
    applications.map((item) => item.candidate_id),
  );

  const candidates: Record<string, Candidate> = {};

  let page = 1;
  let warning: string | null = null;

  try {
    while (remaining.size > 0 && page <= 100) {
      const response = await listCandidates({
        page,
        pageSize: 100,
      });

      for (const candidate of response.items) {
        if (remaining.has(candidate.id)) {
          candidates[candidate.id] = candidate;
          remaining.delete(candidate.id);
        }
      }

      if (
        response.items.length === 0 ||
        page * response.page_size >= response.total
      ) {
        break;
      }

      page += 1;
    }

    if (remaining.size > 0) {
      warning =
        "Some candidate profiles could not be resolved. Their application records remain available.";
    }
  } catch {
    warning =
      "Candidate details could not be fully loaded. Refresh to try again.";
  }

  return { candidates, warning };
}

function formatDate(value: string) {
  const date = new Date(value);

  return Number.isNaN(date.getTime())
    ? "Unavailable"
    : date.toLocaleDateString("en-IN", {
        day: "2-digit",
        month: "short",
        year: "numeric",
      });
}

export default function ApplicationsPage() {
  const { user } = useAuth();

  const canAssign = hasRole(
    user?.memberships[0]?.role,
    "recruiter",
  );

  const [assignOpen, setAssignOpen] = useState(false);
  const [screeningOpen, setScreeningOpen] = useState(false);
  const [notice, setNotice] = useState("");
  const [jobPage, setJobPage] = useState(1);
  const [jobId, setJobId] = useState("");
  const [reload, setReload] = useState(0);

  const [search, setSearch] = useState("");

  const [status, setStatus] =
    useState<ApplicationStatus | "">("");

  const [tablePage, setTablePage] = useState(1);

  const [selected, setSelected] =
    useState<Application | null>(null);

  const [decisionApplication, setDecisionApplication] =
    useState<Application | null>(null);

  const [jobsResult, setJobsResult] =
    useState<Result<JobList>>({
      key: "",
      data: null,
      error: null,
    });

  const [applicationResult, setApplicationResult] =
    useState<Result<ApplicationData>>({
      key: "",
      data: null,
      error: null,
    });

  const jobsKey = `${jobPage}:${reload}`;

  useEffect(() => {
    let cancelled = false;

    listJobs(jobPage, JOB_PAGE_SIZE)
      .then((data) => {
        if (!cancelled) {
          setJobsResult({
            key: jobsKey,
            data,
            error: null,
          });
        }
      })
      .catch((err: unknown) => {
        if (!cancelled) {
          setJobsResult({
            key: jobsKey,
            data: null,
            error: errorMessage(err),
          });
        }
      });

    return () => {
      cancelled = true;
    };
  }, [jobPage, jobsKey]);

  const jobsLoading = jobsResult.key !== jobsKey;

  const jobs = jobsLoading
    ? null
    : jobsResult.data;

  const jobsError = jobsLoading
    ? null
    : jobsResult.error;

  const selectedJob = jobs?.items.find(
    (job) => job.id === jobId,
  );

  const activeJobId = selectedJob?.id ?? "";

  const applicationKey = `${activeJobId}:${reload}`;

  useEffect(() => {
    if (!activeJobId) return;

    let cancelled = false;

    async function load() {
      try {
        const applications =
          await listApplications(activeJobId);

        if (cancelled) return;

        const { candidates, warning } =
          await loadCandidates(applications.items);

        if (!cancelled) {
          setApplicationResult({
            key: applicationKey,
            data: {
              applications,
              candidates,
              candidateWarning: warning,
            },
            error: null,
          });
        }
      } catch (err: unknown) {
        if (!cancelled) {
          setApplicationResult({
            key: applicationKey,
            data: null,
            error: errorMessage(err),
          });
        }
      }
    }

    void load();

    return () => {
      cancelled = true;
    };
  }, [activeJobId, applicationKey]);

  const loading =
    !!activeJobId &&
    applicationResult.key !== applicationKey;

  const data =
    !activeJobId || loading
      ? null
      : applicationResult.data;

  const error =
    !activeJobId || loading
      ? null
      : applicationResult.error;

  const applications =
    data?.applications.items ?? [];

  const query = search.trim().toLowerCase();

  const filtered = applications.filter((item) => {
    const candidate =
      data?.candidates[item.candidate_id];

    const matchesStatus =
      !status || item.status === status;

    const searchable = [
      candidate?.name ?? "",
      candidate?.email ?? "",
      item.id,
      item.candidate_id,
    ]
      .join(" ")
      .toLowerCase();

    return (
      matchesStatus &&
      (!query || searchable.includes(query))
    );
  });

  const lastTablePage = Math.max(
    1,
    Math.ceil(filtered.length / TABLE_PAGE_SIZE),
  );

  const currentTablePage = Math.min(
    tablePage,
    lastTablePage,
  );

  const visible = filtered.slice(
    (currentTablePage - 1) * TABLE_PAGE_SIZE,
    currentTablePage * TABLE_PAGE_SIZE,
  );

  const lastJobPage = Math.max(
    1,
    Math.ceil(
      (jobs?.total ?? 0) / JOB_PAGE_SIZE,
    ),
  );

  function resetFilters() {
    setSearch("");
    setStatus("");
    setTablePage(1);
    setSelected(null);
    setDecisionApplication(null);
  }

  function refresh() {
    setSelected(null);
    setDecisionApplication(null);
    setReload((value) => value + 1);
  }

  function changeJobPage(nextPage: number) {
    setJobId("");
    resetFilters();
    setJobPage(nextPage);
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight sm:text-3xl">
            Applications
          </h1>

          <p className="mt-2 text-sm text-slate-400">
            Track candidate applications across job
            openings.
          </p>
        </div>

        <button
          type="button"
          onClick={refresh}
          disabled={loading || jobsLoading}
          className={BUTTON}
        >
          <RefreshCw
            size={16}
            className={
              loading || jobsLoading
                ? "animate-spin"
                : ""
            }
          />
          Refresh
        </button>
      </div>

      {notice && (
        <div
          role="status"
          className="flex items-center justify-between rounded-xl border border-emerald-400/20 bg-emerald-400/10 p-4 text-sm text-emerald-300"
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

      <section className="rounded-2xl border border-white/[0.07] bg-[#101827] p-5">
        <label
          htmlFor="application-job"
          className="text-sm font-medium"
        >
          Select job opening
        </label>

        <div className="mt-3 flex flex-wrap items-center gap-3">
          <select
            id="application-job"
            value={activeJobId}
            disabled={
              jobsLoading ||
              !jobs?.items.length
            }
            onChange={(event) => {
              setJobId(event.target.value);
              resetFilters();
            }}
            className={`${INPUT} w-full sm:max-w-md`}
          >
            <option value="">
              {jobsLoading
                ? "Loading jobs..."
                : "Choose a job"}
            </option>

            {jobs?.items.map((job) => (
              <option
                key={job.id}
                value={job.id}
              >
                {job.title} ({job.status})
              </option>
            ))}
          </select>

          {jobs && (
            <div className="flex items-center gap-2">
              <button
                type="button"
                aria-label="Previous jobs page"
                disabled={jobPage <= 1}
                onClick={() =>
                  changeJobPage(jobPage - 1)
                }
                className={BUTTON}
              >
                <ChevronLeft size={16} />
              </button>

              <span className="text-xs text-slate-400">
                Page {jobPage} of {lastJobPage}
              </span>

              <button
                type="button"
                aria-label="Next jobs page"
                disabled={jobPage >= lastJobPage}
                onClick={() =>
                  changeJobPage(jobPage + 1)
                }
                className={BUTTON}
              >
                <ChevronRight size={16} />
              </button>
            </div>
          )}
        </div>

        {jobsError && (
          <p
            role="alert"
            className="mt-3 text-sm text-red-300"
          >
            {jobsError}
          </p>
        )}

        {jobs?.total === 0 && (
          <p className="mt-3 text-sm text-slate-400">
            No job openings are available.
          </p>
        )}

        {canAssign && selectedJob && (
          <button
            type="button"
            disabled={loading || !data}
            onClick={() => {
              setNotice("");
              setAssignOpen(true);
            }}
            className="mt-4 flex items-center gap-2 rounded-xl bg-cyan-300 px-4 py-3 text-sm font-semibold text-[#07111c] hover:bg-cyan-200 disabled:opacity-40"
          >
            <UserPlus size={17} />
            Assign candidate
          </button>
        )}

        {canAssign && selectedJob && (
          <button
            type="button"
            disabled={
              loading ||
              !data ||
              applications.length === 0 ||
              data.applications.total > 1000
            }
            onClick={() => {
              setNotice("");
              setScreeningOpen(true);
            }}
            className="mt-3 flex items-center gap-2 rounded-xl border border-cyan-300/30 px-4 py-3 text-sm font-semibold text-cyan-300 hover:bg-cyan-300/10 disabled:opacity-40"
          >
            <ShieldCheck size={17} />
            Screen applications
          </button>
        )}

        {selectedJob && (
          <p className="mt-3 text-xs text-slate-400">
            {selectedJob.department ??
              "No department"}
            {" | "}
            {selectedJob.location ??
              "No location"}
          </p>
        )}
      </section>

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {[
          {
            label: "Total applications",
            value: data?.applications.total,
          },
          {
            label: "Applied (loaded)",
            value: data
              ? applications.filter(
                  (item) =>
                    item.status === "applied",
                ).length
              : undefined,
          },
          {
            label: "Interview (loaded)",
            value: data
              ? applications.filter(
                  (item) =>
                    item.status === "interview",
                ).length
              : undefined,
          },
          {
            label: "Selected (loaded)",
            value: data
              ? applications.filter(
                  (item) =>
                    item.status === "selected",
                ).length
              : undefined,
          },
        ].map((item) => (
          <div
            key={item.label}
            className="rounded-2xl border border-white/[0.07] bg-[#101827] p-5"
          >
            <div className="flex items-center justify-between">
              <p className="text-sm text-slate-400">
                {item.label}
              </p>

              <ClipboardList
                size={19}
                className="text-cyan-300"
              />
            </div>

            <p className="mt-4 text-3xl font-semibold">
              {item.value ?? "N/A"}
            </p>
          </div>
        ))}
      </div>

      {data &&
        data.applications.total >
          applications.length && (
          <div
            role="status"
            className="rounded-xl border border-amber-400/20 bg-amber-400/10 p-4 text-sm text-amber-300"
          >
            Showing {applications.length} of{" "}
            {data.applications.total} applications.
            The backend currently returns a maximum
            of 1,000 records per job. Search and
            status counts cover loaded records only.
          </div>
        )}

      {data?.candidateWarning && (
        <div
          role="status"
          className="rounded-xl border border-amber-400/20 bg-amber-400/10 p-4 text-sm text-amber-300"
        >
          {data.candidateWarning}
        </div>
      )}

      <section className="overflow-hidden rounded-2xl border border-white/[0.07] bg-[#101827]">
        <div className="flex flex-wrap items-center justify-between gap-4 border-b border-white/[0.07] p-5">
          <h2 className="font-medium">
            Application records
          </h2>

          <div className="flex flex-wrap items-center gap-3">
            <div className="relative">
              <Search
                size={16}
                className="absolute left-3 top-3 text-slate-500"
              />

              <input
                aria-label="Search applications"
                value={search}
                disabled={!data}
                onChange={(event) => {
                  setSearch(event.target.value);
                  setTablePage(1);
                }}
                placeholder="Search candidates..."
                className={`${INPUT} w-56 pl-9`}
              />
            </div>

            <select
              aria-label="Filter application status"
              value={status}
              disabled={!data}
              onChange={(event) => {
                setStatus(
                  event.target.value as
                    | ApplicationStatus
                    | "",
                );

                setTablePage(1);
              }}
              className={INPUT}
            >
              <option value="">
                All statuses
              </option>

              {APPLICATION_STATUSES.map(
                (value) => (
                  <option
                    key={value}
                    value={value}
                  >
                    {
                      APPLICATION_STATUS_LABELS[
                        value
                      ]
                    }
                  </option>
                ),
              )}
            </select>
          </div>
        </div>

        {jobsLoading || loading ? (
          <div
            aria-busy="true"
            className="space-y-4 p-5"
          >
            {Array.from(
              { length: 4 },
              (_, index) => (
                <div
                  key={index}
                  className="h-12 animate-pulse rounded-lg bg-white/[0.04]"
                />
              ),
            )}
          </div>
        ) : error || jobsError ? (
          <div className="space-y-4 p-12 text-center">
            <p
              role="alert"
              className="text-sm text-red-300"
            >
              {error ?? jobsError}
            </p>

            <button
              type="button"
              onClick={refresh}
              className={BUTTON}
            >
              Try again
            </button>
          </div>
        ) : !selectedJob ? (
          <div className="p-16 text-center">
            <ClipboardList
              size={32}
              className="mx-auto mb-4 text-cyan-300"
            />

            <h3 className="font-medium">
              Select a job opening
            </h3>

            <p className="mt-2 text-sm text-slate-400">
              Choose a job to view its applications.
            </p>
          </div>
        ) : visible.length === 0 ? (
          <div className="p-16 text-center">
            <h3 className="font-medium">
              {applications.length === 0
                ? "No applications yet"
                : "No matching applications"}
            </h3>

            <p className="mt-2 text-sm text-slate-400">
              {applications.length === 0
                ? "Applications for this job will appear here."
                : "Try changing your search or filters."}
            </p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-white/[0.07] text-xs text-slate-400">
                <tr>
                  <th className="px-5 py-4">
                    Candidate
                  </th>
                  <th className="px-5 py-4">
                    Status
                  </th>
                  <th className="px-5 py-4">
                    Applied date
                  </th>
                  <th className="px-5 py-4">
                    Last updated
                  </th>
                  <th className="px-5 py-4 text-right">
                    Actions
                  </th>
                </tr>
              </thead>

              <tbody className="divide-y divide-white/[0.05]">
                {visible.map((item) => {
                  const candidate =
                    data?.candidates[
                      item.candidate_id
                    ];

                  return (
                    <tr
                      key={item.id}
                      className="hover:bg-white/[0.02]"
                    >
                      <td className="px-5 py-4">
                        <p className="font-medium">
                          {candidate?.name ??
                            "Candidate details unavailable"}
                        </p>

                        <p className="mt-1 text-xs text-slate-400">
                          {candidate?.email ??
                            item.candidate_id}
                        </p>
                      </td>

                      <td className="px-5 py-4">
                        <ApplicationStatusBadge
                          status={item.status}
                        />
                      </td>

                      <td className="whitespace-nowrap px-5 py-4 text-slate-400">
                        {formatDate(
                          item.created_at,
                        )}
                      </td>

                      <td className="whitespace-nowrap px-5 py-4 text-slate-400">
                        {formatDate(
                          item.updated_at,
                        )}
                      </td>

                      <td className="px-5 py-4 text-right">
                        <button
                          type="button"
                          onClick={() =>
                            setSelected(item)
                          }
                          className={BUTTON}
                        >
                          <Eye size={15} />
                          View
                        </button>

                        {canAssign &&
                          candidate &&
                          (item.status === "applied" ||
                            item.status === "on_hold") && (
                            <button
                              type="button"
                              onClick={() => {
                                setNotice("");
                                setSelected(null);
                                setDecisionApplication(item);
                              }}
                              className={`${BUTTON} ml-2 text-cyan-300`}
                            >
                              <ShieldCheck size={15} />
                              Review decision
                            </button>
                          )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}

        {data && (
          <div className="flex flex-wrap items-center justify-between gap-3 border-t border-white/[0.07] px-5 py-3 text-xs text-slate-400">
            <span>
              {filtered.length} matching
              applications | Page{" "}
              {currentTablePage} of{" "}
              {lastTablePage}
            </span>

            <div className="flex gap-2">
              <button
                type="button"
                aria-label="Previous applications page"
                disabled={currentTablePage <= 1}
                onClick={() =>
                  setTablePage(
                    currentTablePage - 1,
                  )
                }
                className={BUTTON}
              >
                <ChevronLeft size={16} />
              </button>

              <button
                type="button"
                aria-label="Next applications page"
                disabled={
                  currentTablePage >= lastTablePage
                }
                onClick={() =>
                  setTablePage(
                    currentTablePage + 1,
                  )
                }
                className={BUTTON}
              >
                <ChevronRight size={16} />
              </button>
            </div>
          </div>
        )}
      </section>

      {canAssign && assignOpen && selectedJob && (
        <ApplicationFormDialog
          key={selectedJob.id}
          job={selectedJob}
          onClose={() => {
            setAssignOpen(false);
            refresh();
          }}
          onSaved={() => {
            setAssignOpen(false);
            resetFilters();
            setNotice("Candidate assigned successfully.");
            refresh();
          }}
        />
      )}

      {canAssign && screeningOpen && selectedJob && (
        <ScreeningDialog
          key={selectedJob.id}
          job={selectedJob}
          onClose={() => {
            setScreeningOpen(false);
            refresh();
          }}
        />
      )}

      {canAssign &&
        decisionApplication &&
        selectedJob &&
        data &&
        decisionApplication.job_id === selectedJob.id && (
          <RecruitmentDecisionDialog
            key={decisionApplication.id}
            application={decisionApplication}
            candidateName={
              data.candidates[
                decisionApplication.candidate_id
              ]?.name ?? "Candidate details unavailable"
            }
            jobTitle={selectedJob.title}
            onClose={() => {
              setDecisionApplication(null);
              refresh();
            }}
            onSaved={() => {
              setDecisionApplication(null);
              resetFilters();
              setNotice(
                "Recruitment decision recorded successfully.",
              );
              refresh();
            }}
          />
        )}

      {selected && selectedJob && data && (
        <ApplicationDetails
          key={selected.id}
          application={selected}
          candidate={
            data.candidates[
              selected.candidate_id
            ]
          }
          job={selectedJob}
          onClose={() => setSelected(null)}
        />
      )}
    </div>
  );
}