import { api } from "@/lib/api";
import type { EventType } from "@/lib/workflows";
export type TemplateInput = { name: string; template_type: EventType; subject: string; body: string };
export type EmailTemplate = TemplateInput & { id: string; is_active: boolean; created_at: string; updated_at: string };
export const listTemplates = () => api<{items: EmailTemplate[]; total: number}>("/api/email-templates");
export const createTemplate = (body: TemplateInput) => api<EmailTemplate>("/api/email-templates", {method: "POST", body});
export const updateTemplate = (id: string, body: Partial<Omit<TemplateInput, "template_type">> & {is_active?: boolean}) => api<EmailTemplate>(`/api/email-templates/${encodeURIComponent(id)}`, {method: "PATCH", body});
export const previewTemplate = (id: string) => api<{subject: string; body: string}>(`/api/email-templates/${encodeURIComponent(id)}/preview`, {method: "POST", body: {}});
