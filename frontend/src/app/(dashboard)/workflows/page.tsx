"use client";
import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useAuth } from "@/lib/auth-context";
import { hasRole } from "@/lib/roles";
import { errorMessage } from "@/lib/errors";
import { listJobs, type Job } from "@/lib/jobs";
import { listTemplates, type EmailTemplate } from "@/lib/email-templates";
import { EVENTS, eventLabel, listWorkflows, createWorkflow, changeWorkflowStatus, type Workflow, type EventType } from "@/lib/workflows";
const panel = "rounded-2xl border border-white/10 bg-[#101827] p-5 space-y-4";
const field = "w-full rounded-lg border border-white/10 bg-[#0d1422] p-3 text-sm";
const button = "rounded-lg border border-white/10 px-4 py-2 text-sm hover:bg-white/5 disabled:opacity-40";
async function allJobs() {
  const first = await listJobs(1, 20);
  const jobs = [...first.items];
  for (let page = 2; page <= Math.ceil(first.total / first.page_size); page++) jobs.push(...(await listJobs(page, 20)).items);
  return jobs;
}
type Data = { workflows: Workflow[]; jobs: Job[]; templates: EmailTemplate[] };
export default function WorkflowsPage() {
  const { user } = useAuth();
  const role = user?.memberships[0]?.role;
  const canEdit = hasRole(role, "recruiter");
  const canAdmin = hasRole(role, "admin");
  const [reload, setReload] = useState(0);
  const [result, setResult] = useState<{key: number; data?: Data; error?: string}>({key: -1});
  const [name, setName] = useState("");
  const [jobId, setJobId] = useState("");
  const [rules, setRules] = useState<Partial<Record<EventType, string>>>({});
  const [busy, setBusy] = useState(false);
  const lock = useRef(false);
  const [message, setMessage] = useState("");
  const [failure, setFailure] = useState("");
  useEffect(() => {
    let cancelled = false;
    Promise.all([listWorkflows(), allJobs(), listTemplates()]).then(([w, jobs, t]) => {
      if (!cancelled) setResult({key: reload, data: {workflows: w.items, jobs, templates: t.items}});
    }).catch((err: unknown) => { if (!cancelled) setResult({key: reload, error: errorMessage(err)}); });
    return () => { cancelled = true; };
  }, [reload]);
  const data = result.key === reload ? result.data : undefined;
  const loading = result.key !== reload;
  const mapped = EVENTS.flatMap(event => rules[event] ? [{event, template_id: rules[event]!}] : []);
  const valid = !!data && name.trim().length >= 2 && name.trim().length <= 100 && data.jobs.some(j => j.id === jobId) && mapped.length > 0 && mapped.every(r => data.templates.some(t => t.id === r.template_id && t.template_type === r.event && t.is_active));
  async function mutate(action: () => Promise<unknown>, success: string) {
    if (lock.current) return;
    lock.current = true; setBusy(true); setFailure(""); setMessage("");
    try { await action(); setMessage(success); setReload(n => n + 1); }
    catch (err) { setFailure(errorMessage(err)); }
    finally { lock.current = false; setBusy(false); }
  }
  return <div className="space-y-6">
    <header className="flex flex-wrap justify-between gap-3"><div><h1 className="text-3xl font-semibold">Workflows</h1><p className="mt-2 text-sm text-slate-400">Configure job-specific recruitment automation.</p></div><button className={button} disabled={busy || loading} onClick={() => setReload(n => n + 1)}>Refresh</button></header>
    <p className="text-sm text-slate-400">Configuration only. This page does not process or send emails.</p>
    {message && <p role="status" className="text-emerald-300">{message}</p>}{failure && <p role="alert" className="text-red-300">{failure}</p>}
    {loading ? <p>Loading workflows...</p> : result.error ? <p role="alert" className="text-red-300">{result.error}</p> : data && <>
      <div className="grid gap-3 sm:grid-cols-4">{(["total", "draft", "active", "paused"] as const).map(s => <div key={s} className={panel}><p className="capitalize text-sm text-slate-400">{s}</p><p className="text-2xl">{s === "total" ? data.workflows.length : data.workflows.filter(w => w.status === s).length}</p></div>)}</div>
      {canEdit && <form className={panel} onSubmit={e => {e.preventDefault(); if (!valid || busy) return; void mutate(async () => {await createWorkflow({name: name.trim(), job_id: jobId, rules: mapped}); setName(""); setJobId(""); setRules({});}, "Workflow saved as draft.");}}>
        <h2 className="font-semibold">Create workflow</h2><fieldset disabled={busy} className="space-y-4 disabled:opacity-60">
        <label className="block space-y-1"><span>Workflow name</span><input className={field} value={name} onChange={e => setName(e.target.value)} required minLength={2} maxLength={100}/></label>
        <label className="block space-y-1"><span>Job opening</span><select className={field} value={jobId} onChange={e => setJobId(e.target.value)} required><option value="">Select job</option>{data.jobs.map(j => <option key={j.id} value={j.id}>{j.title} ({j.status})</option>)}</select></label>
        <div className="flex justify-between gap-2"><h3>Event rules</h3><Link href="/templates" className="text-cyan-300 text-sm">Manage templates</Link></div>
        <p className="text-xs text-slate-400">Choose active templates matching each event. Unmapped events are omitted. Legacy events and dedicated lifecycle events are distinct.</p>
        {EVENTS.map(event => <label key={event} className="grid items-center gap-2 sm:grid-cols-2"><span className="capitalize text-sm">{eventLabel(event)}</span><select className={field} value={rules[event] ?? ""} onChange={e => setRules(old => ({...old, [event]: e.target.value}))}><option value="">Not configured</option>{data.templates.filter(t => t.template_type === event && t.is_active).map(t => <option key={t.id} value={t.id}>{t.name}</option>)}</select></label>)}
        <button className={button} disabled={!valid || busy}>Save as draft</button></fieldset></form>}
      <section className={panel}><h2 className="font-semibold">All workflows</h2>{!data.workflows.length && <p className="text-slate-400">No workflows yet.</p>}{data.workflows.map(w => {const conflict = data.workflows.some(other => other.id !== w.id && other.job_id === w.job_id && other.status === "active"); const inactive = w.rules.some(r => !data.templates.some(t => t.id === r.template_id && t.is_active && t.template_type === r.event)); return <article key={w.id} className="rounded-xl border border-white/10 p-4 space-y-3"><div className="flex justify-between gap-2"><h3>{w.name}</h3><span className="capitalize text-cyan-300">{w.status}</span></div><p className="text-sm text-slate-400">{data.jobs.find(j => j.id === w.job_id)?.title ?? w.job_id}</p>{w.rules.map(r => <p key={r.event} className="text-sm"><span className="capitalize">{eventLabel(r.event)}</span>: {data.templates.find(t => t.id === r.template_id)?.name ?? "Unavailable template"}</p>)}{inactive && <p className="text-amber-300 text-sm">A mapped template is inactive or unavailable.</p>}{conflict && <p className="text-amber-300 text-sm">Another workflow is active for this job.</p>}{canAdmin && <button className={button} disabled={busy || (w.status !== "active" && (conflict || inactive || !w.rules.length))} onClick={() => {const action = w.status === "active" ? "pause" : "activate"; if (window.confirm(`${action} workflow ${w.name}?`)) void mutate(() => changeWorkflowStatus(w.id, action), "Workflow status updated.");}}>{w.status === "active" ? "Pause" : "Activate"}</button>}</article>;})}</section>
    </>}
  </div>;
}
