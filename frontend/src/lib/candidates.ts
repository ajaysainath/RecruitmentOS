import { api } from "@/lib/api";

export const STATUSES = [
  "applied",
  "shortlisted",
  "interview",
  "selected",
  "on_hold",
  "rejected",
] as const;

export type CandidateStatus = (typeof STATUSES)[number];

export const STATUS_LABELS: Record<CandidateStatus, string> = {
  applied: "Applied",
  shortlisted: "Shortlisted",
  interview: "Interview",
  selected: "Selected",
  on_hold: "On hold",
  rejected: "Rejected",
};

export type StatusChange = { status: CandidateStatus; at: string; by: string };

export type Candidate = {
  skills: string[];
  experience_years: number | null;
  qualification: string | null;
  location: string | null;
  id: string;
  name: string;
  email: string;
  phone: string | null;
  status: CandidateStatus;
  source: string | null;
  notes: string | null;
  status_history: StatusChange[];
  created_at: string;
  updated_at: string;
};

export type CandidateInput = {
  skills: string[];
  experience_years: number | null;
  qualification: string | null;
  location: string | null;
  name: string;
  email: string;
  phone: string | null;
  status: CandidateStatus;
  source: string | null;
  notes: string | null;
};

export type CandidateList = {
  items: Candidate[];
  total: number;
  page: number;
  page_size: number;
};

export type CandidateStats = {
  total: number;
  by_status: Record<CandidateStatus, number>;
};

type ListParams = {
  q?: string;
  status?: CandidateStatus | "";
  page?: number;
  pageSize?: number;
};

export function listCandidates({ q, status, page = 1, pageSize = 20 }: ListParams = {}) {
  const params = new URLSearchParams({ page: String(page), page_size: String(pageSize) });
  if (q) params.set("q", q);
  if (status) params.set("status", status);
  return api<CandidateList>(`/api/candidates?${params}`);
}

export const getCandidateStats = () => api<CandidateStats>("/api/candidates/stats");

export const createCandidate = (input: CandidateInput) =>
  api<Candidate>("/api/candidates", { method: "POST", body: input });

export const updateCandidate = (id: string, input: Partial<CandidateInput>) =>
  api<Candidate>(`/api/candidates/${id}`, { method: "PATCH", body: input });

export const deleteCandidate = (id: string) =>
  api<void>(`/api/candidates/${id}`, { method: "DELETE" });