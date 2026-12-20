import { api } from "@/lib/api";

export type HiringDecisionType =
  | "selected"
  | "rejected";

export type HiringDecisionCreate = {
  request_id: string;
  decision: HiringDecisionType;
  expected_interview_id: string;
  expected_interview_revision: number;
  reason: string;
};

export type HiringDecision = {
  id: string;
  application_id: string;
  candidate_id: string;
  job_id: string;
  decision: HiringDecisionType;
  previous_status: string;
  final_status: HiringDecisionType;
  interview_ids: string[];
  evaluation_ids: string[];
  total_rounds: number;
  reason: string;
  decided_by: string;
  decided_at: string;
  notification_status: string;
};

function decisionPath(applicationId: string) {
  return `/api/applications/${encodeURIComponent(applicationId)}/hiring-decision`;
}

export function getHiringDecision(
  applicationId: string,
) {
  return api<HiringDecision>(
    decisionPath(applicationId),
  );
}

export function createHiringDecision(
  applicationId: string,
  input: HiringDecisionCreate,
) {
  return api<HiringDecision>(
    decisionPath(applicationId),
    {
      method: "POST",
      body: input,
    },
  );
}