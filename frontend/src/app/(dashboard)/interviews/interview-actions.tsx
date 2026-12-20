"use client";

import { useRef, useState, type FormEvent } from "react";
import { scheduleInterview, rescheduleInterview, cancelInterview, evaluateInterview, getInterviewEvaluation, type Interview, type InterviewSchedule, type InterviewEvaluation, type InterviewOutcome } from "@/lib/interviews";
import { errorMessage } from "@/lib/errors";

type Action = "schedule" | "reschedule" | "cancel" | "evaluate" | "history";
const field = "w-full rounded-lg border border-white/10 bg-[#101827] p-2 text-sm text-slate-200";
const button = "rounded-lg border border-white/10 px-4 py-2 text-sm hover:bg-white/5 disabled:opacity-40";
function isFutureInterviewTime(date: Date): boolean {
  return Number.isFinite(date.getTime()) && date.getTime() > Date.now();
}

function localTime(value: string) {
  const date = new Date(value);
  return new Date(date.getTime() - date.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
}
export default function InterviewActions({ applicationId, applicationStatus, interviews, onChanged }: { applicationId: string; applicationStatus: string; interviews: Interview[]; onChanged: () => void }) {
  const [action, setAction] = useState<Action | "">("");
  const [id, setId] = useState("");
  const [mode, setMode] = useState<InterviewSchedule["mode"]>("online");
  const [outcome, setOutcome] = useState<InterviewOutcome>("passed");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [evaluation, setEvaluation] = useState<InterviewEvaluation | null>(null);
  const lock = useRef(false);
  const retry = useRef<{ payload: string; id: string } | null>(null);
  const selected = interviews.find(item => item.id === id);
  const canSchedule = ["shortlisted", "interview"].includes(applicationStatus);
  const nextRound = Math.max(0, ...interviews.map(item => item.round_number)) + 1;
  const scheduling = action === "schedule" || action === "reschedule";
  function reset(next: Action | "", target = "") {
    setAction(next); setId(target); setError(""); setEvaluation(null);
    setMode(interviews.find(item => item.id === target)?.mode ?? "online"); setOutcome("passed"); retry.current = null;
  }
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (lock.current) return;
    lock.current = true; setBusy(true); setError("");
    const data = new FormData(event.currentTarget);
    const str = (name: string) => String(data.get(name) ?? "").trim();
    function requestId(payload: object) {
      const key = JSON.stringify({ action, applicationId, id, payload });
      if (retry.current?.payload !== key) retry.current = { payload: key, id: crypto.randomUUID() };
      return retry.current.id;
    }
    try {
      if (action === "history" && selected) { setEvaluation(await getInterviewEvaluation(selected.id)); return; }
      if (action === "schedule" && !canSchedule) throw new Error("Application is not eligible for scheduling.");
      if (action !== "schedule" && (!selected || selected.status !== "scheduled")) throw new Error("Select a scheduled interview.");
      if (scheduling) {
        const date = new Date(str("scheduled_at"));
        if (!isFutureInterviewTime(date)) throw new Error("Choose a future interview time.");
        if (mode === "online") {
          const url = new URL(str("meeting_link"));
          if (url.protocol !== "https:" || !url.hostname || url.username || url.password) throw new Error("Use a valid HTTPS meeting link without credentials.");
        }
        const payload = { round_number: Number(str("round_number")), round_name: str("round_name"), round_type: str("round_type") as InterviewSchedule["round_type"], mode, scheduled_at: date.toISOString(), duration_minutes: Number(str("duration_minutes")), interviewer_name: str("interviewer_name"), meeting_link: mode === "online" ? str("meeting_link") : null, location: mode === "offline" ? str("location") : null, instructions: str("instructions") };
        if (action === "schedule") await scheduleInterview(applicationId, { ...payload, request_id: requestId(payload) });
        else if (selected) { const input = { ...payload, expected_revision: selected.revision, reason: str("reason") }; await rescheduleInterview(selected.id, { ...input, request_id: requestId(input) }); }
      } else if (action === "cancel" && selected) {
        const input = { expected_revision: selected.revision, reason: str("reason") }; await cancelInterview(selected.id, { ...input, request_id: requestId(input) });
      } else if (action === "evaluate" && selected) {
        const input = { expected_revision: selected.revision, outcome, score: outcome === "no_show" || !str("score") ? null : Number(str("score")), feedback: str("feedback") }; await evaluateInterview(selected.id, { ...input, request_id: requestId(input) });
      } else throw new Error("Choose an action.");
      reset(""); onChanged();
    } catch (err) { setError(errorMessage(err)); }
    finally { lock.current = false; setBusy(false); }
  }
  return <section className="rounded-2xl border border-white/10 bg-[#101827] p-5 space-y-4">
    <h2 className="font-medium">Interview actions</h2>
    <fieldset disabled={busy} className="space-y-4 disabled:opacity-60">
      <div className="flex flex-wrap gap-2">
        <button type="button" className={button} disabled={!canSchedule || nextRound > 20} onClick={() => reset("schedule")}>Schedule interview</button>
        {(["reschedule", "cancel", "evaluate", "history"] as const).map(item => <button type="button" key={item} className={button} disabled={!interviews.some(i => item === "history" ? ["completed", "no_show"].includes(i.status) : i.status === "scheduled")} onClick={() => reset(item)}>{item === "history" ? "Evaluation history" : item[0].toUpperCase() + item.slice(1)}</button>)}
      </div>
      {action && <form onSubmit={submit} className="space-y-4">
        <h3 className="font-medium capitalize">{action}</h3>
        {action !== "schedule" && <label className="block text-sm">Interview<select required className={field} value={id} onChange={e => reset(action, e.target.value)}><option value="">Choose interview</option>{interviews.filter(i => action === "history" ? ["completed", "no_show"].includes(i.status) : i.status === "scheduled").map(i => <option key={i.id} value={i.id}>Round {i.round_number}: {i.round_name} (revision {i.revision})</option>)}</select></label>}
        {(action === "schedule" || selected) && <div key={`${action}:${id}`} className="grid gap-3 sm:grid-cols-2">
          {scheduling && <>
            <label>Round number<input className={field} name="round_number" type="number" min={1} max={20} required defaultValue={selected?.round_number ?? nextRound} readOnly={action === "reschedule"}/></label>
            <label>Round name<input className={field} name="round_name" required minLength={2} maxLength={100} defaultValue={selected?.round_name ?? "Technical Interview"}/></label>
            <label>Round type<select className={field} name="round_type" defaultValue={selected?.round_type ?? "technical"}>{["technical", "hr", "managerial", "assessment", "custom"].map(v => <option key={v}>{v}</option>)}</select></label>
            <label>Mode<select className={field} value={mode} onChange={e => setMode(e.target.value as InterviewSchedule["mode"])}>{["online", "offline", "telephone"].map(v => <option key={v}>{v}</option>)}</select></label>
            <label>Scheduled time (local)<input className={field} name="scheduled_at" type="datetime-local" required defaultValue={selected ? localTime(selected.scheduled_at) : ""}/></label>
            <label>Duration (minutes)<input className={field} name="duration_minutes" type="number" min={15} max={480} required defaultValue={selected?.duration_minutes ?? 30}/></label>
            <label>Interviewer<input className={field} name="interviewer_name" required minLength={2} maxLength={150} defaultValue={selected?.interviewer_name}/></label>
            {mode === "online" && <label>Meeting link<input className={field} name="meeting_link" type="url" required maxLength={2000} defaultValue={selected?.meeting_link ?? ""}/></label>}
            {mode === "offline" && <label>Location<input className={field} name="location" required maxLength={500} defaultValue={selected?.location ?? ""}/></label>}
            <label className="sm:col-span-2">Instructions<textarea className={field} name="instructions" maxLength={3000} defaultValue={selected?.instructions ?? ""}/></label>
          </>}
          {(action === "cancel" || action === "reschedule") && <label className="sm:col-span-2">Reason<textarea className={field} name="reason" required minLength={10} maxLength={1000}/></label>}
          {action === "evaluate" && <><label>Outcome<select className={field} value={outcome} onChange={e => setOutcome(e.target.value as InterviewOutcome)}>{["passed", "failed", "needs_review", "no_show"].map(v => <option key={v}>{v}</option>)}</select></label>{outcome !== "no_show" && <label>Score (optional)<input className={field} name="score" type="number" min={0} max={100} step="any"/></label>}<label className="sm:col-span-2">Feedback<textarea className={field} name="feedback" required minLength={10} maxLength={5000}/></label></>}
        </div>}
        <div className="flex gap-2"><button className={button} type="submit" disabled={action !== "schedule" && !selected}>{busy ? "Working..." : action === "history" ? "Load evaluation" : "Confirm " + action}</button><button className={button} type="button" onClick={() => reset("")}>Close</button></div>
      </form>}
    </fieldset>
    {error && <p role="alert" className="text-red-300 text-sm">{error}</p>}
    {evaluation && <div className="space-y-2 text-sm"><p>Outcome: {evaluation.outcome}</p><p>Score: {evaluation.score ?? "N/A"}</p><p className="whitespace-pre-wrap break-words">{evaluation.feedback}</p><p>Evaluated: {new Date(evaluation.created_at).toLocaleString()}</p></div>}
  </section>;
}

