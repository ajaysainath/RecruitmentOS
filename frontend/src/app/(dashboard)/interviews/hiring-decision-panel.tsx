"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { ApiError } from "@/lib/api";
import { errorMessage } from "@/lib/errors";
import { getInterviewEvaluation, type Interview, type InterviewEvaluation } from "@/lib/interviews";
import { createHiringDecision, getHiringDecision, type HiringDecision, type HiringDecisionType } from "@/lib/hiring-decisions";
import { useAuth } from "@/lib/auth-context";
import { hasRole } from "@/lib/roles";

const button = "rounded-lg border border-white/10 px-4 py-2 text-sm hover:bg-white/5 disabled:opacity-40";
const field = "w-full rounded-lg border border-white/10 bg-[#101827] p-3 text-sm text-slate-200";
type Review = { decision: HiringDecision | null; evaluations: InterviewEvaluation[]; error: string };

export default function HiringDecisionPanel({ applicationId, applicationStatus, interviews, total, onChanged }: { applicationId: string; applicationStatus: string; interviews: Interview[]; total: number; onChanged: () => void }) {
  const { user } = useAuth();
  const allowed = hasRole(user?.memberships[0]?.role, "recruiter");
  const [review, setReview] = useState<Review | null>(null);
  const [reason, setReason] = useState("");
  const [confirmed, setConfirmed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const lock = useRef(false);
  const retry = useRef<{ payload: string; id: string } | null>(null);
  const signature = JSON.stringify(interviews.map(i => ({ id: i.id, status: i.status })));
  useEffect(() => {
    if (!allowed) return;
    let cancelled = false;
    async function load() {
      try {
        let decision: HiringDecision | null = null;
        try { decision = await getHiringDecision(applicationId); }
        catch (err) { if (!(err instanceof ApiError && err.status === 404)) throw err; }
        const rounds = JSON.parse(signature) as Pick<Interview, "id" | "status">[];
        const evaluations = await Promise.all(rounds.filter(i => i.status === "completed" || i.status === "no_show").map(i => getInterviewEvaluation(i.id)));
        if (!cancelled) setReview({ decision, evaluations, error: "" });
      } catch (err) {
        if (!cancelled) setReview({ decision: null, evaluations: [], error: errorMessage(err) });
      }
    }
    void load();
    return () => { cancelled = true; };
  }, [allowed, applicationId, signature, attempt]);
  const rounds = [...interviews].sort((a,b) => a.round_number - b.round_number);
  const current = rounds[rounds.length - 1];
  const evaluations = review?.evaluations ?? [];
  const outcomes = rounds.map(i => evaluations.find(e => e.interview_id === i.id && e.application_id === applicationId && e.round_number === i.round_number)?.outcome);
  const complete = rounds.length > 0 && rounds.length === total && rounds.every((i,n) => i.status === "completed" && i.round_number === n+1 && i.application_id === applicationId && (outcomes[n] === "passed" || outcomes[n] === "failed"));
  const eligible: HiringDecisionType | null = complete && outcomes.slice(0,-1).every(o => o === "passed") ? (outcomes[outcomes.length - 1] === "passed" ? "selected" : "rejected") : null;
  const canSubmit = allowed && applicationStatus === "interview" && !!review && !review.error && !review.decision && !!eligible && !!current;
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (lock.current || !canSubmit || !eligible || !current || !confirmed || reason.trim().length < 10 || reason.trim().length > 3000) return;
    lock.current = true; setBusy(true); setError("");
    try {
      const input = { decision: eligible, expected_interview_id: current.id, expected_interview_revision: current.revision, reason: reason.trim() };
      const payload = JSON.stringify(input);
      if (retry.current?.payload !== payload) retry.current = { payload, id: crypto.randomUUID() };
      await createHiringDecision(applicationId, { ...input, request_id: retry.current.id });
      onChanged();
    } catch (err) { setError(errorMessage(err)); }
    finally { lock.current = false; setBusy(false); }
  }
  if (!allowed) return null;
  return <section className="rounded-2xl border border-white/10 bg-[#101827] p-5 space-y-4">
    <h2 className="font-medium">Final hiring decision</h2>
    {!review ? <p className="text-sm text-slate-400">Loading hiring review...</p> : review.error ? <div className="space-y-2"><p role="alert" className="text-sm text-red-300">{review.error}</p><button type="button" className={button} onClick={() => { setReview(null); setAttempt(n => n+1); }}>Retry review</button></div> : <>
      {review.decision && <div className="space-y-2 rounded-xl border border-white/10 p-4 text-sm"><p className="font-semibold capitalize">Final decision: {review.decision.decision}</p><p className="whitespace-pre-wrap break-words">{review.decision.reason}</p><p>Decided by: {review.decision.decided_by}</p><p>Decided at: {new Date(review.decision.decided_at).toLocaleString()}</p><p>Notification: {review.decision.notification_status.replaceAll("_", " ")}</p></div>}
      {rounds.map(i => { const e = evaluations.find(e => e.interview_id === i.id); return <div key={i.id} className="rounded-xl border border-white/10 p-3 space-y-1 text-sm"><p className="font-medium">Round {i.round_number}: {i.round_name}</p><p className="text-slate-400">{i.status.replaceAll("_", " ")}{e ? ` | ${e.outcome} | Score: ${e.score ?? "N/A"}` : ""}</p>{e && <p className="whitespace-pre-wrap break-words">{e.feedback}</p>}</div>; })}
      {!review.decision && (canSubmit ? <form onSubmit={submit} className="space-y-3"><fieldset disabled={busy} className="space-y-3"><p className="text-sm text-cyan-300">Available decision: {eligible}</p><label className="block text-sm">Decision reason<textarea className={field} required minLength={10} maxLength={3000} value={reason} onChange={e => { setReason(e.target.value); setConfirmed(false); }}/></label><label className="flex items-start gap-2 text-sm"><input type="checkbox" required checked={confirmed} onChange={e => setConfirmed(e.target.checked)}/>I have reviewed every round and confirm this final decision. It cannot be changed through this panel.</label><button className={button} type="submit" disabled={!confirmed || reason.trim().length < 10}>{busy ? "Recording..." : eligible === "selected" ? "Confirm selection" : "Confirm rejection"}</button></fieldset></form> : <p className="text-sm text-slate-400">{applicationStatus === "interview" ? "Final decision unavailable until all rounds have verified, resolved evaluations." : "No final interview hiring decision is available for this application."}</p>)}
    </>}
    {error && <p role="alert" className="text-sm text-red-300">{error}</p>}
  </section>;
}