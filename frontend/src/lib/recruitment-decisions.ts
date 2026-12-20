import { api } from "@/lib/api";

import type {
  ApplicationStatus,
  ScreeningOutcome,
  ScreeningCheck,
} from "@/lib/applications";

export type RecruitmentDecisionType =
  | "shortlisted"
  | "rejected";

export type RecruitmentDecisionCreate = {
  decision: RecruitmentDecisionType;
  screening_result_id: string;
  reason: string;
};

export type RecruitmentDecision = {
  decision_id: string;
  application_id: string;
  screening_result_id: string;
  previous_status: string;
  status: RecruitmentDecisionType;
  screening_outcome: string;
  reason: string;
  decided_by: string;
  decided_at: string;
  notification_status: string;
};

export type ScreeningEvidence = {
  screening_result_id: string;
  application_id: string;
  candidate_id: string;
  job_id: string;
  application_status: ApplicationStatus;
  outcome: ScreeningOutcome;
  checks: ScreeningCheck[];
  created_at: string;
  allowed_decisions: RecruitmentDecisionType[];
};

export const RECRUITMENT_DECISION_LABELS: Record<
  RecruitmentDecisionType,
  string
> = {
  shortlisted: "Shortlist candidate",
  rejected: "Reject candidate",
};

function applicationPath(applicationId: string) {
  return `/api/applications/${encodeURIComponent(applicationId)}`;
}

export function getScreeningEvidence(
  applicationId: string,
): Promise<ScreeningEvidence> {
  return api<ScreeningEvidence>(
    `${applicationPath(applicationId)}/screening-results`,
  );
}

export function getRecruitmentDecision(
  applicationId: string,
): Promise<RecruitmentDecision> {
  return api<RecruitmentDecision>(
    `${applicationPath(applicationId)}/decision`,
  );
}

export function createRecruitmentDecision(
  applicationId: string,
  input: RecruitmentDecisionCreate,
): Promise<RecruitmentDecision> {
  return api<RecruitmentDecision>(
    `${applicationPath(applicationId)}/decision`,
    {
      method: "POST",
      body: input,
    },
  );
}