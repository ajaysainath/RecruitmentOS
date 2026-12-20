
import { api } from "@/lib/api";

export const JOB_STATUSES = [
  "draft",
  "active",
  "paused",
  "closed",
] as const;

export type JobStatus = (typeof JOB_STATUSES)[number];

export const JOB_STATUS_LABELS: Record<JobStatus, string> = {
  draft: "Draft",
  active: "Active",
  paused: "Paused",
  closed: "Closed",
};

export type ScreeningRules = {
  required_skills?: string[];
  minimum_experience?: number;
  maximum_experience?: number | null;
  accepted_qualifications?: string[];
  eligible_locations?: string[];
};

export type JobInput = {
  title: string;
  department?: string | null;
  location?: string | null;
  description?: string | null;
  screening_rules?: ScreeningRules;
};

export type JobUpdate = Partial<JobInput> & {
  status?: JobStatus;
};

export type Job = JobInput & {
  id: string;
  status: JobStatus;
  created_at: string;
  updated_at: string;
};

export type JobList = {
  items: Job[];
  total: number;
  page: number;
  page_size: number;
};

export function listJobs(page = 1, pageSize = 20) {
  const params = new URLSearchParams({
    page: String(page),
    page_size: String(pageSize),
  });

  return api<JobList>(`/api/jobs?${params}`);
}

export function getJob(id: string) {
  return api<Job>(
    `/api/jobs/${encodeURIComponent(id)}`,
  );
}

export function createJob(input: JobInput) {
  return api<Job>("/api/jobs", {
    method: "POST",
    body: input,
  });
}

export function updateJob(id: string, input: JobUpdate) {
  return api<Job>(
    `/api/jobs/${encodeURIComponent(id)}`,
    {
      method: "PATCH",
      body: input,
    },
  );
}
