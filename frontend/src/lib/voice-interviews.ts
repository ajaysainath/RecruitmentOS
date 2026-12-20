import { api, ApiError } from "@/lib/api";

export type VoiceReport = {
  session_id: string;
  interview_id: string;
  interview_revision: number;
  status: string;
  questions: string[];
  answers: {
    question_index: number;
    question: string;
    answer: string;
    confirmed_at: string;
  }[];
  expires_at: string;
  evaluation_required: boolean;
};

export type VoiceState = {
  status: string;
  consent_required: boolean;
  question_index: number;
  total_questions: number;
  question: string | null;
  expires_at: string;
  privacy_notice: string;
};

const path = (id: string) =>
  `/api/interviews/${encodeURIComponent(id)}/voice-session`;

export const reportVoice = (id: string) =>
  api<VoiceReport>(path(id));

export const createVoice = (
  id: string,
  revision: number,
  questions: string[],
) =>
  api<VoiceReport & { candidate_token: string }>(
    path(id),
    {
      method: "POST",
      body: {
        expected_revision: revision,
        questions,
      },
    },
  );

export const revokeVoice = (id: string) =>
  api<{ revoked: number }>(
    path(id) + "/revoke",
    { method: "POST" },
  );

async function candidate<T>(
  token: string,
  action: "session" | "consent" | "answer" | "transcribe",
  body?: object | Blob,
): Promise<T> {
  const base = (
    process.env.NEXT_PUBLIC_API_URL ??
    "http://localhost:8000"
  ).replace(/\/+$/, "");

  const headers: Record<string, string> = {
    "X-Candidate-Token": token,
    Accept: "application/json",
  };

  if (body) {
    headers["Content-Type"] =
      body instanceof Blob
        ? "audio/wav"
        : "application/json";
  }

  const controller = new AbortController();

  const timer = setTimeout(
    () => controller.abort(),
    action === "transcribe" ? 135000 : 30000,
  );

  try {
    const res = await fetch(
      `${base}/api/voice/${action}`,
      {
        method: body ? "POST" : "GET",
        headers,
        body:
          body instanceof Blob
            ? body
            : body
              ? JSON.stringify(body)
              : undefined,
        credentials: "omit",
        cache: "no-store",
        redirect: "error",
        signal: controller.signal,
      },
    );

    const data = await res.json();

    if (!res.ok) {
      throw new ApiError(
        res.status,
        typeof data.detail === "string"
          ? data.detail
          : "Request rejected.",
      );
    }

    return data as T;
  } catch (err) {
    if (err instanceof ApiError) throw err;

    throw new ApiError(
      0,
      "Connection failed or timed out. Please retry.",
    );
  } finally {
    clearTimeout(timer);
  }
}

export const candidateSession = (token: string) =>
  candidate<VoiceState>(token, "session");

export const candidateConsent = (token: string) =>
  candidate<VoiceState>(
    token,
    "consent",
    { accepted: true },
  );

export const candidateAnswer = (
  token: string,
  request_id: string,
  question_index: number,
  answer: string,
) =>
  candidate<VoiceState>(
    token,
    "answer",
    {
      request_id,
      question_index,
      answer,
    },
  );

export const candidateTranscribe = (
  token: string,
  audio: Blob,
) =>
  candidate<{
    text: string;
    question_index: number;
    confirmation_required: boolean;
  }>(token, "transcribe", audio);
