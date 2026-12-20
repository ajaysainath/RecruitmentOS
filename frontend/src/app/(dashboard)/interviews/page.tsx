"use client";

import { useEffect, useState } from "react";
import InterviewActions from "./interview-actions";
import HiringDecisionPanel from "./hiring-decision-panel";
import VoiceSessionPanel from "./voice-session-panel";

import {
  CalendarDays,
  RefreshCw,
  ChevronLeft,
  ChevronRight,
  Clock,
  UserRound,
  Video,
  MapPin,
} from "lucide-react";

import { listJobs, type JobList } from "@/lib/jobs";

import {
  listApplications,
  APPLICATION_STATUS_LABELS,
  type ApplicationList,
} from "@/lib/applications";

import {
  listCandidates,
  type Candidate,
} from "@/lib/candidates";

import {
  listApplicationInterviews,
  type Interview,
  type InterviewList,
  type InterviewStatus,
} from "@/lib/interviews";

import { errorMessage } from "@/lib/errors";

const PAGE_SIZE = 20;

const PANEL =
  "rounded-2xl border border-white/[0.07] bg-[#101827]";

const BUTTON =
  "inline-flex items-center justify-center gap-2 rounded-lg border border-white/10 px-3 py-2 text-sm text-slate-300 hover:bg-white/5 disabled:opacity-30";

const INPUT =
  "w-full rounded-lg border border-white/10 bg-[#101827] px-3 py-2.5 text-sm text-slate-300 outline-none focus:border-cyan-300/50 disabled:opacity-40";

const STATUS_LABELS: Record<InterviewStatus, string> = {
  scheduled: "Scheduled",
  completed: "Completed",
  cancelled: "Cancelled",
  no_show: "No show",
};

const STATUS_STYLES: Record<InterviewStatus, string> = {
  scheduled:
    "border-blue-400/20 bg-blue-400/10 text-blue-300",
  completed:
    "border-emerald-400/20 bg-emerald-400/10 text-emerald-300",
  cancelled:
    "border-red-400/20 bg-red-400/10 text-red-300",
  no_show:
    "border-amber-400/20 bg-amber-400/10 text-amber-300",
};

type Result<T> = {
  key: string;
  data: T | null;
  error: string | null;
};

type ApplicationData = {
  applications: ApplicationList;
  candidates: Record<string, Candidate>;
  warning: string | null;
};

function emptyResult<T>(): Result<T> {
  return {
    key: "",
    data: null,
    error: null,
  };
}

function formatDate(value: string) {
  const date = new Date(value);

  if (Number.isNaN(date.getTime())) {
    return "Unavailable";
  }

  return date.toLocaleString("en-IN", {
    day: "2-digit",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    timeZoneName: "short",
  });
}

function formatLabel(value: string) {
  return value
    .replaceAll("_", " ")
    .replace(/^./, (character) =>
      character.toUpperCase(),
    );
}

async function loadApplicationData(
  jobId: string,
  isCancelled: () => boolean,
): Promise<ApplicationData> {
  const applications = await listApplications(jobId);

  const remaining = new Set(
    applications.items.map(
      (item) => item.candidate_id,
    ),
  );

  const candidates: Record<string, Candidate> = {};

  let warning: string | null = null;

  try {
    for (
      let page = 1;
      remaining.size > 0 && page <= 100;
      page += 1
    ) {
      if (isCancelled()) break;

      const response = await listCandidates({
        page,
        pageSize: 100,
      });

      if (isCancelled()) break;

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
    }

    if (remaining.size > 0) {
      warning =
        "Some candidate profiles could not be resolved. Application IDs remain available.";
    }
  } catch {
    warning =
      "Candidate details could not be fully loaded.";
  }

  return {
    applications,
    candidates,
    warning,
  };
}

function InterviewStatusBadge({
  status,
}: {
  status: InterviewStatus;
}) {
  return (
    <span
      className={`inline-flex rounded-full border px-2.5 py-1 text-xs font-medium ${
        STATUS_STYLES[status] ??
        "border-white/10 text-slate-300"
      }`}
    >
      {STATUS_LABELS[status] ?? status}
    </span>
  );
}

function InterviewCard({
  interview,
}: {
  interview: Interview;
}) {
  return (
    <article className={`${PANEL} p-5`}>
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <p className="text-xs font-medium uppercase tracking-wider text-cyan-300">
            Round {interview.round_number}
          </p>

          <h3 className="mt-2 text-lg font-semibold">
            {interview.round_name}
          </h3>

          <p className="mt-1 text-sm text-slate-400">
            {formatLabel(interview.round_type)}
            {" | "}
            {formatLabel(interview.mode)}
          </p>
        </div>

        <InterviewStatusBadge
          status={interview.status}
        />
      </div>

      <div className="mt-5 grid gap-4 sm:grid-cols-2">
        <div className="flex items-start gap-3">
          <CalendarDays
            size={18}
            className="mt-1 shrink-0 text-slate-500"
          />

          <div>
            <p className="text-xs text-slate-400">
              Scheduled time
            </p>

            <p className="mt-1 text-sm">
              {formatDate(interview.scheduled_at)}
            </p>
          </div>
        </div>

        <div className="flex items-start gap-3">
          <Clock
            size={18}
            className="mt-1 shrink-0 text-slate-500"
          />

          <div>
            <p className="text-xs text-slate-400">
              Duration
            </p>

            <p className="mt-1 text-sm">
              {interview.duration_minutes} minutes
            </p>
          </div>
        </div>

        <div className="flex items-start gap-3">
          <UserRound
            size={18}
            className="mt-1 shrink-0 text-slate-500"
          />

          <div>
            <p className="text-xs text-slate-400">
              Interviewer
            </p>

            <p className="mt-1 text-sm">
              {interview.interviewer_name}
            </p>
          </div>
        </div>

        <div className="flex items-start gap-3">
          <Video
            size={18}
            className="mt-1 shrink-0 text-slate-500"
          />

          <div>
            <p className="text-xs text-slate-400">
              Interview mode
            </p>

            <p className="mt-1 text-sm">
              {formatLabel(interview.mode)}
            </p>
          </div>
        </div>
      </div>

      {interview.meeting_link && (
        <div className="mt-5 rounded-xl border border-white/[0.07] bg-white/[0.02] p-4">
          <p className="text-xs text-slate-400">
            Meeting link
          </p>

          <p className="mt-2 break-all text-sm text-cyan-300">
            {interview.meeting_link}
          </p>
        </div>
      )}

      {interview.location && (
        <div className="mt-4 flex items-start gap-3">
          <MapPin
            size={18}
            className="mt-1 shrink-0 text-slate-500"
          />

          <div>
            <p className="text-xs text-slate-400">
              Location
            </p>

            <p className="mt-1 whitespace-pre-wrap break-words text-sm">
              {interview.location}
            </p>
          </div>
        </div>
      )}

      {interview.instructions && (
        <div className="mt-5 rounded-xl border border-white/[0.07] p-4">
          <p className="text-xs text-slate-400">
            Instructions
          </p>

          <p className="mt-2 whitespace-pre-wrap break-words text-sm text-slate-300">
            {interview.instructions}
          </p>
        </div>
      )}

      <div className="mt-5 flex flex-wrap gap-x-6 gap-y-2 border-t border-white/[0.07] pt-4 text-xs text-slate-400">
        <span>
          Revision: {interview.revision}
        </span>

        <span>
          Notification:{" "}
          {formatLabel(
            interview.notification_status ??
              "unavailable",
          )}
        </span>

        <span>
          Updated:{" "}
          {formatDate(interview.updated_at)}
        </span>
      </div>
    </article>
  );
}

export default function InterviewsPage() {
  const [jobPage, setJobPage] = useState(1);
  const [jobId, setJobId] = useState("");
  const [applicationId, setApplicationId] =
    useState("");

  const [search, setSearch] = useState("");
  const [reload, setReload] = useState(0);

  const [statusFilter, setStatusFilter] =
    useState<InterviewStatus | "">("");

  const [jobsResult, setJobsResult] =
    useState<Result<JobList>>(
      emptyResult<JobList>,
    );

  const [applicationsResult, setApplicationsResult] =
    useState<Result<ApplicationData>>(
      emptyResult<ApplicationData>,
    );

  const [interviewsResult, setInterviewsResult] =
    useState<Result<InterviewList>>(
      emptyResult<InterviewList>,
    );

  const jobsKey = `${jobPage}:${reload}`;

  useEffect(() => {
    let cancelled = false;

    listJobs(jobPage, PAGE_SIZE)
      .then((data) => {
        if (!cancelled) {
          setJobsResult({
            key: jobsKey,
            data,
            error: null,
          });
        }
      })
      .catch((error: unknown) => {
        if (!cancelled) {
          setJobsResult({
            key: jobsKey,
            data: null,
            error: errorMessage(error),
          });
        }
      });

    return () => {
      cancelled = true;
    };
  }, [jobPage, jobsKey]);

  const jobsLoading =
    jobsResult.key !== jobsKey;

  const jobs = jobsLoading
    ? null
    : jobsResult.data;

  const selectedJob = jobs?.items.find(
    (job) => job.id === jobId,
  );

  const activeJobId = selectedJob?.id ?? "";

  const applicationsKey =
    `${activeJobId}:${reload}`;

  useEffect(() => {
    if (!activeJobId) return;

    let cancelled = false;

    loadApplicationData(
      activeJobId,
      () => cancelled,
    )
      .then((data) => {
        if (!cancelled) {
          setApplicationsResult({
            key: applicationsKey,
            data,
            error: null,
          });
        }
      })
      .catch((error: unknown) => {
        if (!cancelled) {
          setApplicationsResult({
            key: applicationsKey,
            data: null,
            error: errorMessage(error),
          });
        }
      });

    return () => {
      cancelled = true;
    };
  }, [activeJobId, applicationsKey]);

  const applicationsLoading =
    !!activeJobId &&
    applicationsResult.key !== applicationsKey;

  const applicationData =
    !activeJobId || applicationsLoading
      ? null
      : applicationsResult.data;

  const applications =
    applicationData?.applications.items ?? [];

  const selectedApplication = applications.find(
    (item) => item.id === applicationId,
  );

  const activeApplicationId =
    selectedApplication?.id ?? "";

  const selectedCandidate = selectedApplication
    ? applicationData?.candidates[
        selectedApplication.candidate_id
      ]
    : undefined;

  const interviewsKey =
    `${activeApplicationId}:${reload}`;

  useEffect(() => {
    if (!activeApplicationId) return;

    let cancelled = false;

    listApplicationInterviews(
      activeApplicationId,
    )
      .then((data) => {
        if (!cancelled) {
          setInterviewsResult({
            key: interviewsKey,
            data,
            error: null,
          });
        }
      })
      .catch((error: unknown) => {
        if (!cancelled) {
          setInterviewsResult({
            key: interviewsKey,
            data: null,
            error: errorMessage(error),
          });
        }
      });

    return () => {
      cancelled = true;
    };
  }, [activeApplicationId, interviewsKey]);

  const interviewsLoading =
    !!activeApplicationId &&
    interviewsResult.key !== interviewsKey;

  const interviewData =
    !activeApplicationId || interviewsLoading
      ? null
      : interviewsResult.data;

  const interviews = interviewData?.items ?? [];

  const visibleInterviews = interviews
    .filter(
      (item) =>
        !statusFilter ||
        item.status === statusFilter,
    )
    .sort(
      (a, b) =>
        a.round_number - b.round_number ||
        a.scheduled_at.localeCompare(
          b.scheduled_at,
        ),
    );

  const query = search.trim().toLowerCase();

  const filteredApplications =
    applications.filter((item) => {
      if (item.id === applicationId) {
        return true;
      }

      const candidate =
        applicationData?.candidates[
          item.candidate_id
        ];

      return [
        candidate?.name ?? "",
        candidate?.email ?? "",
        item.id,
        item.candidate_id,
        item.status,
      ]
        .join(" ")
        .toLowerCase()
        .includes(query);
    });

  const lastJobPage = Math.max(
    1,
    Math.ceil(
      (jobs?.total ?? 0) / PAGE_SIZE,
    ),
  );

  const loading =
    jobsLoading ||
    applicationsLoading ||
    interviewsLoading;

  const error =
    (!jobsLoading
      ? jobsResult.error
      : null) ??
    (activeJobId && !applicationsLoading
      ? applicationsResult.error
      : null) ??
    (activeApplicationId && !interviewsLoading
      ? interviewsResult.error
      : null);

  function resetApplicationSelection() {
    setApplicationId("");
    setSearch("");
    setStatusFilter("");
  }

  function changeJobPage(page: number) {
    setJobPage(page);
    setJobId("");
    resetApplicationSelection();
  }

  function refresh() {
    setReload((value) => value + 1);
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight sm:text-3xl">
            Interviews
          </h1>

          <p className="mt-2 text-sm text-slate-400">
            Track interview rounds, schedules and
            candidate interview progress.
          </p>
        </div>

        <button
          type="button"
          onClick={refresh}
          disabled={loading}
          className={BUTTON}
        >
          <RefreshCw
            size={16}
            className={
              loading ? "animate-spin" : ""
            }
          />

          Refresh
        </button>
      </div>

      <section className={`${PANEL} p-5`}>
        <h2 className="font-medium">
          Select application
        </h2>

        <div className="mt-5 grid gap-5 lg:grid-cols-2">
          <div>
            <label
              htmlFor="interview-job"
              className="mb-2 block text-sm text-slate-400"
            >
              Job opening
            </label>

            <select
              id="interview-job"
              value={activeJobId}
              disabled={
                jobsLoading ||
                !jobs?.items.length
              }
              onChange={(event) => {
                setJobId(event.target.value);
                resetApplicationSelection();
              }}
              className={INPUT}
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
              <div className="mt-3 flex items-center gap-3">
                <button
                  type="button"
                  aria-label="Previous jobs page"
                  disabled={jobPage <= 1}
                  onClick={() =>
                    changeJobPage(jobPage - 1)
                  }
                  className={BUTTON}
                >
                  <ChevronLeft size={15} />
                </button>

                <span className="text-xs text-slate-400">
                  Page {jobPage} of {lastJobPage}
                </span>

                <button
                  type="button"
                  aria-label="Next jobs page"
                  disabled={
                    jobPage >= lastJobPage
                  }
                  onClick={() =>
                    changeJobPage(jobPage + 1)
                  }
                  className={BUTTON}
                >
                  <ChevronRight size={15} />
                </button>
              </div>
            )}
          </div>

          <div>
            <label
              htmlFor="interview-candidate-search"
              className="mb-2 block text-sm text-slate-400"
            >
              Search candidates
            </label>

            <input
              id="interview-candidate-search"
              value={search}
              disabled={!applicationData}
              onChange={(event) =>
                setSearch(event.target.value)
              }
              placeholder="Search name, email or status..."
              className={INPUT}
            />

            <label
              htmlFor="interview-application"
              className="mb-2 mt-4 block text-sm text-slate-400"
            >
              Candidate application
            </label>

            <select
              id="interview-application"
              value={activeApplicationId}
              disabled={
                !applicationData ||
                applicationsLoading ||
                filteredApplications.length === 0
              }
              onChange={(event) => {
                setApplicationId(
                  event.target.value,
                );

                setStatusFilter("");
              }}
              className={INPUT}
            >
              <option value="">
                {applicationsLoading
                  ? "Loading applications..."
                  : !activeJobId
                    ? "Select a job first"
                    : "Choose a candidate"}
              </option>

              {filteredApplications.map(
                (item) => {
                  const candidate =
                    applicationData?.candidates[
                      item.candidate_id
                    ];

                  return (
                    <option
                      key={item.id}
                      value={item.id}
                    >
                      {candidate?.name ??
                        item.candidate_id}
                      {" | "}
                      {
                        APPLICATION_STATUS_LABELS[
                          item.status
                        ]
                      }
                    </option>
                  );
                },
              )}
            </select>
          </div>
        </div>

        {applicationData?.warning && (
          <p
            role="status"
            className="mt-4 text-sm text-amber-300"
          >
            {applicationData.warning}
          </p>
        )}

        {applicationData &&
          applicationData.applications.total >
            applications.length && (
            <p
              role="status"
              className="mt-4 text-sm text-amber-300"
            >
              Showing {applications.length} of{" "}
              {applicationData.applications.total}{" "}
              applications. Search covers loaded
              records only.
            </p>
          )}

        {applicationData &&
          applications.length === 0 && (
            <p className="mt-4 text-sm text-slate-400">
              No applications are available for
              this job.
            </p>
          )}

        {applicationData &&
          applications.length > 0 &&
          filteredApplications.length === 0 && (
            <p className="mt-4 text-sm text-slate-400">
              No matching candidates.
            </p>
          )}
      </section>

      {selectedApplication && (
        <section className={`${PANEL} p-5`}>
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div>
              <p className="text-xs text-slate-400">
                Selected candidate
              </p>

              <h2 className="mt-2 text-lg font-semibold">
                {selectedCandidate?.name ??
                  "Candidate details unavailable"}
              </h2>

              <p className="mt-1 text-sm text-slate-400">
                {selectedCandidate?.email ??
                  selectedApplication.candidate_id}
              </p>

              <p className="mt-2 text-sm text-slate-400">
                {selectedJob?.title}
              </p>
            </div>

            <div>
              <p className="text-xs text-slate-400">
                Application status
              </p>

              <p className="mt-2 text-sm font-medium text-cyan-300">
                {
                  APPLICATION_STATUS_LABELS[
                    selectedApplication.status
                  ]
                }
              </p>
            </div>
          </div>

          <p className="mt-4 break-all border-t border-white/[0.07] pt-3 text-xs text-slate-500">
            Application ID:{" "}
            {selectedApplication.id}
          </p>
        </section>
      )}

      {selectedApplication && interviewData && !loading && !error && (
        <InterviewActions
          key={activeApplicationId}
          applicationId={activeApplicationId}
          applicationStatus={selectedApplication.status}
          interviews={interviews}
          onChanged={refresh}
        />
      )}

      {selectedApplication && interviewData && !loading && !error && (
        <>
          <VoiceSessionPanel
            key={`voice:${interviewsKey}`}
            interviews={interviews}
          />
          <HiringDecisionPanel
          key={interviewsKey}
          applicationId={activeApplicationId}
          applicationStatus={selectedApplication.status}
          interviews={interviews}
          total={interviewData.total}
          onChanged={refresh}
        />
        </>
      )}

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {[
          {
            label: "Total interviews",
            value: interviewData?.total,
          },
          {
            label: "Scheduled (loaded)",
            value: interviewData
              ? interviews.filter(
                  (item) =>
                    item.status === "scheduled",
                ).length
              : undefined,
          },
          {
            label: "Completed (loaded)",
            value: interviewData
              ? interviews.filter(
                  (item) =>
                    item.status === "completed",
                ).length
              : undefined,
          },
          {
            label: "Cancelled (loaded)",
            value: interviewData
              ? interviews.filter(
                  (item) =>
                    item.status === "cancelled",
                ).length
              : undefined,
          },
        ].map((item) => (
          <div
            key={item.label}
            className={`${PANEL} p-5`}
          >
            <div className="flex items-center justify-between gap-2">
              <p className="text-sm text-slate-400">
                {item.label}
              </p>

              <CalendarDays
                size={18}
                className="text-cyan-300"
              />
            </div>

            <p className="mt-4 text-3xl font-semibold">
              {item.value ?? "N/A"}
            </p>
          </div>
        ))}
      </div>

      <section className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <h2 className="font-medium">
            Interview rounds
          </h2>

          <select
            aria-label="Filter interview status"
            value={statusFilter}
            disabled={!interviewData}
            onChange={(event) =>
              setStatusFilter(
                event.target.value as
                  | InterviewStatus
                  | "",
              )
            }
            className={`${INPUT} sm:w-48`}
          >
            <option value="">
              All statuses
            </option>

            {Object.entries(
              STATUS_LABELS,
            ).map(([value, label]) => (
              <option
                key={value}
                value={value}
              >
                {label}
              </option>
            ))}
          </select>
        </div>

        {interviewData &&
          interviewData.total >
            interviews.length && (
            <p
              role="status"
              className="text-sm text-amber-300"
            >
              Showing {interviews.length} of{" "}
              {interviewData.total} interviews.
            </p>
          )}

        {loading ? (
          <div
            aria-busy="true"
            className={`${PANEL} space-y-4 p-5`}
          >
            {[1, 2, 3].map((item) => (
              <div
                key={item}
                className="h-20 animate-pulse rounded-xl bg-white/[0.04]"
              />
            ))}
          </div>
        ) : error ? (
          <div
            className={`${PANEL} space-y-4 p-10 text-center`}
          >
            <p
              role="alert"
              className="text-sm text-red-300"
            >
              {error}
            </p>

            <button
              type="button"
              onClick={refresh}
              className={BUTTON}
            >
              Try again
            </button>
          </div>
        ) : !selectedApplication ? (
          <div
            className={`${PANEL} p-16 text-center`}
          >
            <CalendarDays
              size={36}
              className="mx-auto mb-4 text-cyan-300"
            />

            <h3 className="font-medium">
              Select a candidate application
            </h3>

            <p className="mt-2 text-sm text-slate-400">
              Choose a job and candidate to view
              interview records.
            </p>
          </div>
        ) : visibleInterviews.length === 0 ? (
          <div
            className={`${PANEL} p-16 text-center`}
          >
            <CalendarDays
              size={36}
              className="mx-auto mb-4 text-slate-500"
            />

            <h3 className="font-medium">
              {interviews.length === 0
                ? "No interviews scheduled"
                : "No matching interviews"}
            </h3>

            <p className="mt-2 text-sm text-slate-400">
              {interviews.length === 0
                ? "Interview rounds for this application will appear here."
                : "Try changing the status filter."}
            </p>
          </div>
        ) : (
          <div className="grid gap-4 xl:grid-cols-2">
            {visibleInterviews.map(
              (interview) => (
                <InterviewCard
                  key={interview.id}
                  interview={interview}
                />
              ),
            )}
          </div>
        )}
      </section>
    </div>
  );
}
