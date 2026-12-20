import { api } from "@/lib/api";
export type DraftInput = {request_id:string; name:string; job_id:string; template_id:string; application_ids:string[]};
export type Recipient = {application_id:string; name:string; email:string; subject:string; body:string};
export type Preview = {job_title:string; recipient_count:number; recipients:Recipient[]};
export type Campaign = {id:string; name:string; job_title:string; status:string; recipient_count:number; created_at:string};
export const listCampaigns = (page=1) => api<{items:Campaign[];total:number}>(`/api/campaigns?page=${page}`);
export const previewCampaign = (body:DraftInput) => api<Preview>("/api/campaigns/preview",{method:"POST",body});
export const createCampaign = (body:DraftInput) => api<Campaign & Preview>("/api/campaigns",{method:"POST",body});
export const getCampaign = (id:string) => api<Campaign & Preview>(`/api/campaigns/${encodeURIComponent(id)}`);
