import { api } from "@/lib/api";

export const APPLICATION_STATUSES = [
  "applied",
  "shortlisted",
  "interview",
  "selected",
  "on_hold",
  "rejected",
] as const;

export type ApplicationStatus =
  (typeof APPLICATION_STATUSES)[number];

export const APPLICATION_STATUS_LABELS: Record<
  ApplicationStatus,
  string
> = {
  applied: "Applied",
  shortlisted: "Shortlisted",
  interview: "Interview",
  selected: "Selected",
  on_hold: "On hold",
  rejected: "Rejected",
};

export type Application = {
  id: string;
  job_id: string;
  candidate_id: string;
  status: ApplicationStatus;
  created_at: string;
  updated_at: string;
};

export type ApplicationInput = {
  job_id: string;
  candidate_id: string;
};

export type ApplicationList = {
  items: Application[];
  total: number;
};

export type ScreeningOutcome =
  | "eligible"
  | "ineligible"
  | "needs_review";

export type ScreeningCheck = {
  field: string;
  result: "pass" | "fail" | "unknown";
  reason: string;
};

export type ScreeningPreviewItem = {
  application_id: string;
  candidate_id: string;
  candidate_name: string;
  outcome: ScreeningOutcome;
  checks: ScreeningCheck[];
};

export type BatchScreeningPreview = {
  job_id: string;
  total: number;
  eligible: number;
  ineligible: number;
  needs_review: number;
  results: ScreeningPreviewItem[];
};

export type StoredScreeningItem = {
  application_id: string;
  candidate_id: string;
  outcome: ScreeningOutcome;
  screening_result_id: string;
  newly_created: boolean;
};

export type StoredScreeningResponse = {
  job_id: string;
  total: number;
  eligible: number;
  ineligible: number;
  needs_review: number;
  newly_created: number;
  reused: number;
  results: StoredScreeningItem[];
};

export const SCREENING_OUTCOME_LABELS: Record<
  ScreeningOutcome,
  string
> = {
  eligible: "Eligible",
  ineligible: "Ineligible",
  needs_review: "Needs review",
};

export function listApplications(jobId: string) {
  const params = new URLSearchParams({
    job_id: jobId,
  });

  return api<ApplicationList>(
    `/api/applications?${params}`,
  );
}

export function createApplication(
  input: ApplicationInput,
) {
  return api<Application>("/api/applications", {
    method: "POST",
    body: input,
  });
}

export function previewJobScreening(jobId: string) {
  return api<BatchScreeningPreview>(
    `/api/applications/jobs/${encodeURIComponent(jobId)}/screen-preview`,
    {
      method: "POST",
    },
  );
}

export function runJobScreening(jobId: string) {
  return api<StoredScreeningResponse>(
    `/api/applications/jobs/${encodeURIComponent(jobId)}/screen-run`,
    {
      method: "POST",
    },
  );
}