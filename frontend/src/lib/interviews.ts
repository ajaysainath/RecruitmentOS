import { api } from "@/lib/api";

export type InterviewMode =
  | "online"
  | "offline"
  | "telephone";

export type InterviewStatus =
  | "scheduled"
  | "completed"
  | "cancelled"
  | "no_show";

export type InterviewRoundType =
  | "technical"
  | "hr"
  | "managerial"
  | "assessment"
  | "custom";

export type InterviewOutcome =
  | "passed"
  | "failed"
  | "needs_review"
  | "no_show";

export type InterviewSchedule = {
  request_id: string;
  round_number: number;
  round_name: string;
  round_type: InterviewRoundType;
  mode: InterviewMode;
  scheduled_at: string;
  duration_minutes: number;
  interviewer_name: string;
  meeting_link?: string | null;
  location?: string | null;
  instructions: string;
};

export type Interview = Omit<
  InterviewSchedule,
  "request_id"
> & {
  id: string;
  application_id: string;
  job_id: string;
  candidate_id: string;
  status: InterviewStatus;
  revision: number;
  scheduled_by: string;
  created_at: string;
  updated_at: string;
  notification_status: string;
};

export type InterviewList = {
  items: Interview[];
  total: number;
};

export type InterviewReschedule =
  InterviewSchedule & {
    expected_revision: number;
    reason: string;
  };

export type InterviewCancellation = {
  request_id: string;
  expected_revision: number;
  reason: string;
};

export type InterviewEvaluationInput = {
  request_id: string;
  expected_revision: number;
  outcome: InterviewOutcome;
  score?: number | null;
  feedback: string;
};

export type InterviewEvaluation = {
  id: string;
  interview_id: string;
  application_id: string;
  round_number: number;
  outcome: InterviewOutcome;
  score: number | null;
  feedback: string;
  evaluated_by: string;
  created_at: string;
};

export type InterviewActionResult = {
  action_id: string;
  action: "reschedule" | "cancel" | "evaluate";
  interview: Interview;
  outcome: InterviewOutcome | null;
  evaluation_id: string | null;
  action_notification_status: string;
};

function applicationPath(id: string) {
  return `/api/applications/${encodeURIComponent(id)}/interviews`;
}

function interviewPath(id: string) {
  return `/api/interviews/${encodeURIComponent(id)}`;
}

export function listApplicationInterviews(
  applicationId: string,
) {
  return api<InterviewList>(
    applicationPath(applicationId),
  );
}

export function getInterview(interviewId: string) {
  return api<Interview>(
    interviewPath(interviewId),
  );
}

export function scheduleInterview(
  applicationId: string,
  input: InterviewSchedule,
) {
  return api<Interview>(
    applicationPath(applicationId),
    {
      method: "POST",
      body: input,
    },
  );
}

export function rescheduleInterview(
  interviewId: string,
  input: InterviewReschedule,
) {
  return api<InterviewActionResult>(
    `${interviewPath(interviewId)}/reschedule`,
    {
      method: "POST",
      body: input,
    },
  );
}

export function cancelInterview(
  interviewId: string,
  input: InterviewCancellation,
) {
  return api<InterviewActionResult>(
    `${interviewPath(interviewId)}/cancel`,
    {
      method: "POST",
      body: input,
    },
  );
}

export function evaluateInterview(
  interviewId: string,
  input: InterviewEvaluationInput,
) {
  return api<InterviewActionResult>(
    `${interviewPath(interviewId)}/evaluate`,
    {
      method: "POST",
      body: input,
    },
  );
}

export function getInterviewEvaluation(
  interviewId: string,
) {
  return api<InterviewEvaluation>(
    `${interviewPath(interviewId)}/evaluation`,
  );
}