"use client";
import { useEffect, useRef, useState } from "react";
import { useAuth } from "@/lib/auth-context";
import { hasRole } from "@/lib/roles";
import { errorMessage } from "@/lib/errors";
import { EVENTS, eventLabel, type EventType } from "@/lib/workflows";
import { listTemplates, createTemplate, updateTemplate, previewTemplate, type EmailTemplate, type TemplateInput } from "@/lib/email-templates";
const panel = "rounded-2xl border border-white/10 bg-[#101827] p-5 space-y-4";
const field = "w-full rounded-lg border border-white/10 bg-[#0d1422] p-3 text-sm";
const button = "rounded-lg border border-white/10 px-4 py-2 text-sm hover:bg-white/5 disabled:opacity-40";
const empty: TemplateInput = {name: "", template_type: "application_received", subject: "", body: ""};
export default function TemplatesPage() {
  const {user} = useAuth();
  const canEdit = hasRole(user?.memberships[0]?.role, "recruiter");
  const [reload, setReload] = useState(0);
  const [result, setResult] = useState<{key: number; items?: EmailTemplate[]; error?: string}>({key: -1});
  const [form, setForm] = useState<TemplateInput>(empty);
  const [editId, setEditId] = useState("");
  const [busy, setBusy] = useState(false);
  const lock = useRef(false);
  const [failure, setFailure] = useState("");
  const [message, setMessage] = useState("");
  const [preview, setPreview] = useState<{subject: string; body: string; name: string} | null>(null);
  useEffect(() => {let cancelled = false; listTemplates().then(d => {if (!cancelled) setResult({key: reload, items: d.items});}).catch((err: unknown) => {if (!cancelled) setResult({key: reload, error: errorMessage(err)});}); return () => {cancelled = true;};}, [reload]);
  const loading = result.key !== reload;
  async function run(action: () => Promise<void>) {if (lock.current) return; lock.current = true; setBusy(true); setFailure(""); setMessage(""); try {await action();} catch (err) {setFailure(errorMessage(err));} finally {lock.current = false; setBusy(false);}}
  return <div className="space-y-6"><header className="flex justify-between gap-3"><div><h1 className="text-3xl font-semibold">Email templates</h1><p className="mt-2 text-sm text-slate-400">Manage reusable recruitment messages. No emails are sent here.</p></div><button className={button} disabled={busy || loading} onClick={() => setReload(n => n + 1)}>Refresh</button></header>
  {failure && <p role="alert" className="text-red-300">{failure}</p>}{message && <p role="status" className="text-emerald-300">{message}</p>}
  {canEdit && <form className={panel} onSubmit={e => {e.preventDefault(); if (!canEdit || busy || form.name.trim().length < 2 || !form.subject.trim() || !form.body.trim()) return; void run(async () => {const values = {name: form.name.trim(), subject: form.subject.trim(), body: form.body.trim()}; if (editId) await updateTemplate(editId, values); else await createTemplate({...values, template_type: form.template_type}); setForm(empty); setEditId(""); setMessage("Template saved."); setReload(n => n + 1);});}}><h2>{editId ? "Edit template" : "Create template"}</h2><fieldset disabled={busy} className="space-y-3"><label className="block">Name<input className={field} required minLength={2} maxLength={100} value={form.name} onChange={e => setForm(f => ({...f, name: e.target.value}))}/></label><label className="block">Event<select className={field} disabled={!!editId} value={form.template_type} onChange={e => setForm(f => ({...f, template_type: e.target.value as EventType}))}>{EVENTS.map(event => <option key={event} value={event}>{eventLabel(event)}</option>)}</select></label><label className="block">Subject<input className={field} required maxLength={200} value={form.subject} onChange={e => setForm(f => ({...f, subject: e.target.value}))}/></label><label className="block">Body<textarea className={field} rows={7} required maxLength={10000} value={form.body} onChange={e => setForm(f => ({...f, body: e.target.value}))}/></label><p className="text-xs text-slate-400">Placeholders: {"{candidate_name}, {job_title}, {company_name}"}. Interview lifecycle templates also support interview_date, interview_time, interview_duration, interview_round, interview_mode, interviewer_name, meeting_link, interview_location and interview_instructions inside single braces.</p><div className="flex gap-2"><button className={button}>Save template</button>{editId && <button type="button" className={button} onClick={() => {setEditId(""); setForm(empty);}}>Cancel edit</button>}</div></fieldset></form>}
  {preview && <section className={panel}><div className="flex justify-between"><h2>Sample preview: {preview.name}</h2><button className={button} onClick={() => setPreview(null)}>Close</button></div><p className="font-medium">{preview.subject}</p><p className="whitespace-pre-wrap break-words">{preview.body}</p></section>}
  <section className={panel}><h2>All templates</h2>{loading ? <p>Loading...</p> : result.error ? <p role="alert" className="text-red-300">{result.error}</p> : <>{!result.items?.length && <p>No templates yet.</p>}{result.items?.map(t => <article key={t.id} className="rounded-xl border border-white/10 p-4 space-y-3"><div className="flex justify-between"><h3>{t.name}</h3><span className="text-slate-400">{t.is_active ? "Active" : "Inactive"}</span></div><p className="capitalize text-sm text-slate-400">{eventLabel(t.template_type)}</p><p className="break-words">{t.subject}</p><div className="flex flex-wrap gap-2"><button className={button} disabled={busy} onClick={() => void run(async () => setPreview({...await previewTemplate(t.id), name: t.name}))}>Preview</button>{canEdit && <><button className={button} disabled={busy} onClick={() => {setEditId(t.id); setForm({name:t.name, template_type:t.template_type, subject:t.subject, body:t.body});}}>Edit</button><button className={button} disabled={busy} onClick={() => {if (window.confirm(`${t.is_active ? "Deactivate" : "Activate"} template ${t.name}? This may affect mapped workflows.`)) void run(async () => {await updateTemplate(t.id, {is_active: !t.is_active}); setReload(n => n + 1); setMessage("Template status updated.");});}}>{t.is_active ? "Deactivate" : "Activate"}</button></>}</div></article>)}</>}</section></div>;
}
