"use client";

import { useRef, useState } from "react";
import { Mic, Copy, RefreshCw, ShieldCheck } from "lucide-react";
import { ApiError } from "@/lib/api";
import { errorMessage } from "@/lib/errors";
import { useAuth } from "@/lib/auth-context";
import type { Interview } from "@/lib/interviews";
import {
  createVoice,
  reportVoice,
  revokeVoice,
  type VoiceReport,
} from "@/lib/voice-interviews";

const button =
  "rounded-lg border border-white/10 px-4 py-2 text-sm hover:bg-white/5 disabled:opacity-40";

const field =
  "w-full rounded-lg border border-white/10 bg-[#090e18] p-3 text-sm outline-none focus:border-cyan-400/50";

function SessionControls({
  interview,
  canManage,
}: {
  interview: Interview;
  canManage: boolean;
}) {
  const [questions, setQuestions] = useState(
    "Introduce yourself and describe your technical experience.\nExplain a technical project you have worked on.\nHow do you approach solving a difficult problem?",
  );

  const [report, setReport] = useState<VoiceReport | null>(null);
  const [link, setLink] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  const lock = useRef(false);

  const eligible =
    interview.status === "scheduled" &&
    interview.mode === "online";

  const currentReport =
    report?.interview_revision === interview.revision;

  async function execute(
    action: "create" | "refresh" | "revoke",
  ) {
    if (lock.current) return;

    lock.current = true;
    setBusy(true);
    setError("");
    setMessage("");

    try {
      if (action === "create") {
        if (!eligible || !canManage) {
          throw new Error("Choose an eligible online interview.");
        }

        const items = questions
          .split(/\r?\n/)
          .map(item => item.trim())
          .filter(Boolean);

        if (
          items.length < 1 ||
          items.length > 20 ||
          items.some(item => item.length < 5 || item.length > 1000)
        ) {
          throw new Error(
            "Enter 1 to 20 questions, each between 5 and 1000 characters.",
          );
        }

        const created = await createVoice(
          interview.id,
          interview.revision,
          items,
        );

        const { candidate_token, ...safeReport } = created;

        setReport(safeReport);

        setLink(
          `${window.location.origin}/voice-interview#${encodeURIComponent(candidate_token)}`,
        );

        setMessage("Session created. Copy the private link now.");
      } else if (action === "refresh") {
        const updated = await reportVoice(interview.id);

        setReport(updated);

        if (
          updated.interview_revision !== interview.revision ||
          !["invited", "active"].includes(updated.status)
        ) {
          setLink("");
        }

        setMessage("Interview report refreshed.");
      } else {
        if (!canManage) return;

        if (!window.confirm("Revoke active candidate access for this interview?")) {
          return;
        }

        const result = await revokeVoice(interview.id);

        setLink("");

        setReport(await reportVoice(interview.id));

        setMessage(`${result.revoked} session(s) revoked.`);
      }
    } catch (err) {
      if (
        action === "refresh" &&
        err instanceof ApiError &&
        err.status === 404
      ) {
        setReport(null);
        setLink("");
        setMessage("No voice session exists for this interview.");
      } else {
        setError(
          err instanceof Error
            ? err.message
            : errorMessage(err),
        );
      }
    } finally {
      lock.current = false;
      setBusy(false);
    }
  }

  async function copyLink() {
    try {
      await navigator.clipboard.writeText(link);
      setMessage("Private candidate link copied.");
    } catch {
      setMessage("Select and copy the link manually.");
    }
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <button
          type="button"
          disabled={busy || !canManage}
          onClick={() => void execute("refresh")}
          className={button}
        >
          <RefreshCw size={14} className="mr-2 inline" />
          Refresh report
        </button>

        {canManage && report &&
          ["invited", "active"].includes(report.status) && (
            <button
              type="button"
              disabled={busy}
              onClick={() => void execute("revoke")}
              className={`${button} text-red-300`}
            >
              Revoke access
            </button>
          )}
      </div>

      {eligible && canManage && !currentReport && (
        <div className="space-y-3">
          <label className="block text-sm text-slate-300">
            Interview questions, one per line
            <textarea
              rows={6}
              value={questions}
              maxLength={20020}
              disabled={busy}
              onChange={event => setQuestions(event.target.value)}
              className={`${field} mt-2`}
            />
          </label>

          <button
            type="button"
            disabled={busy}
            onClick={() => void execute("create")}
            className="rounded-lg bg-cyan-300 px-4 py-2.5 text-sm font-semibold text-slate-950 disabled:opacity-40"
          >
            Create voice interview session
          </button>

          <p className="text-xs text-slate-400">
            One session per interview revision. No email will be sent.
          </p>
        </div>
      )}

      {!eligible && (
        <p className="text-sm text-slate-400">
          New voice sessions require a scheduled online interview.
        </p>
      )}

      {link && (
        <div className="space-y-3 rounded-xl border border-cyan-400/20 bg-cyan-400/5 p-4">
          <p className="text-sm font-medium text-cyan-300">
            Private candidate invitation
          </p>

          <input
            aria-label="Private candidate link"
            className={field}
            value={link}
            readOnly
            onFocus={event => event.target.select()}
          />

          <button
            type="button"
            className={button}
            onClick={() => void copyLink()}
          >
            <Copy size={14} className="mr-2 inline" />
            Copy candidate link
          </button>

          <p className="text-xs text-slate-400">
            Anyone holding this link can access the session.
            Share privately. The access token cannot be retrieved later.
          </p>
        </div>
      )}

      {report && (
        <div className="space-y-4 rounded-xl border border-white/10 p-4">
          <div className="flex flex-wrap justify-between gap-3">
            <div>
              <p className="text-xs text-slate-400">Session status</p>
              <p className="mt-1 font-medium capitalize">{report.status}</p>
            </div>

            <div>
              <p className="text-xs text-slate-400">Confirmed answers</p>
              <p className="mt-1 font-medium">
                {report.answers.length} / {report.questions.length}
              </p>
            </div>

            <div>
              <p className="text-xs text-slate-400">Interview revision</p>
              <p className="mt-1 font-medium">{report.interview_revision}</p>
            </div>
          </div>

          {!currentReport && (
            <p className="text-sm text-amber-300">
              This report belongs to an earlier interview revision.
            </p>
          )}

          <p className="text-xs text-slate-400">
            Expires: {new Date(report.expires_at).toLocaleString()}
          </p>

          <div className="h-2 overflow-hidden rounded-full bg-white/10">
            <div
              className="h-full rounded-full bg-cyan-300"
              style={{
                width: `${report.questions.length ? report.answers.length / report.questions.length * 100 : 0}%`,
              }}
            />
          </div>

          {report.questions.map((question, index) => {
            const answer = report.answers.find(
              item => item.question_index === index,
            );

            return (
              <article
                key={index}
                className="space-y-2 rounded-lg bg-[#090e18] p-4"
              >
                <p className="text-xs text-cyan-300">
                  Question {index + 1}
                </p>

                <p className="whitespace-pre-wrap break-words text-sm font-medium">
                  {question}
                </p>

                <p className="whitespace-pre-wrap break-words text-sm text-slate-300">
                  {answer?.answer ?? "Awaiting confirmed answer"}
                </p>

                {answer && (
                  <p className="text-xs text-slate-500">
                    Confirmed: {new Date(answer.confirmed_at).toLocaleString()}
                  </p>
                )}
              </article>
            );
          })}

          <p className="flex items-center gap-2 text-sm text-amber-300">
            <ShieldCheck size={16} />
            Human evaluation is required. No automatic hiring decision.
          </p>
        </div>
      )}

      {message && (
        <p role="status" className="text-sm text-cyan-300">{message}</p>
      )}

      {error && (
        <p role="alert" className="text-sm text-red-300">{error}</p>
      )}
    </div>
  );
}

export default function VoiceSessionPanel({
  interviews,
}: {
  interviews: Interview[];
}) {
  const { user } = useAuth();
  const [selectedId, setSelectedId] = useState("");

  const canManage = ["owner", "admin", "recruiter"].includes(
    user?.memberships[0]?.role ?? "",
  );

  const selected = interviews.find(
    item => item.id === selectedId,
  );

  if (!canManage) return null;

  return (
    <section className="space-y-4 rounded-2xl border border-white/10 bg-[#101827] p-5">
      <div className="flex items-center gap-3">
        <Mic size={22} className="text-cyan-300" />
        <div>
          <h2 className="font-medium">Voice AI Interview</h2>
          <p className="mt-1 text-sm text-slate-400">
            Configure questions and review candidate-confirmed transcripts.
          </p>
        </div>
      </div>

      <label className="block text-sm text-slate-400">
        Interview round
        <select
          value={selectedId}
          onChange={event => setSelectedId(event.target.value)}
          className={`${field} mt-2`}
        >
          <option value="">Choose interview</option>

          {interviews.map(item => (
            <option key={item.id} value={item.id}>
              Round {item.round_number}: {item.round_name} ({item.status})
            </option>
          ))}
        </select>
      </label>

      {selected && (
        <SessionControls
          key={`${selected.id}:${selected.revision}`}
          interview={selected}
          canManage={canManage}
        />
      )}
    </section>
  );
}
