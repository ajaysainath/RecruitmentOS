import { api } from "@/lib/api";

export type DashboardSummary = {
  generated_at: string;
  candidates: number;
  jobs: number;
  active_jobs: number;
  applications: number;
  interviews: number;
  selected: number;
  rejected: number;
  active_workflows: number;
  campaign_drafts: number;
  application_statuses: Record<string, number>;
  notification_statuses: Record<string, number>;
  notifications_total: number;
  real_sent: number;
  mock_sent: number;
  selection_rate: number | null;
  recent_activity: {
    id: string;
    action: string;
    created_at: string | null;
  }[];
};

export type AccountSettings = {
  profile: {
    name: string;
    email: string;
    role: string;
  };
  organization: {
    id: string;
    name: string;
    type: string | null;
    email_quota_monthly: number | null;
    created_at: string | null;
  };
};

export function getDashboardSummary() {
  return api<DashboardSummary>("/api/dashboard/summary");
}

export function getAccountSettings() {
  return api<AccountSettings>("/api/settings");
}