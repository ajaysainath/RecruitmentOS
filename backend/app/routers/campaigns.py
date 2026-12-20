from datetime import datetime, timezone
from hashlib import sha256
from uuid import UUID
from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field, field_validator
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError
from app.db import get_db
from app.deps import OrgContext, require_role
from app.audit import record_audit
from app.services.email_templates import render_template

router = APIRouter(prefix="/api/campaigns", tags=["campaigns"])

class DraftInput(BaseModel):
    request_id: UUID
    name: str = Field(min_length=2, max_length=100)
    job_id: str
    template_id: str
    application_ids: list[str] = Field(min_length=1, max_length=50)

    @field_validator("name")
    @classmethod
    def clean_name(cls, value):
        value = value.strip()
        if len(value) < 2:
            raise ValueError("Name is too short")
        return value


def oid(value):
    if not ObjectId.is_valid(value):
        raise HTTPException(422, "Invalid record ID")
    return ObjectId(value)


def scoped(collection, org, value):
    doc = collection.find_one({"_id": oid(value), "org_id": org})
    if not doc:
        raise HTTPException(404, "Record not found")
    return doc


def public(doc, detail=False):
    result = {k: doc[k] for k in ("name", "job_id", "template_id", "job_title", "status", "created_at", "recipient_count")}
    result["id"] = doc["_id"]
    if detail:
        result["recipients"] = doc["recipients"]
    return result


def build_preview(db, org, body):
    job = scoped(db.jobs, org, body.job_id)
    template = scoped(db.email_templates, org, body.template_id)
    if not template.get("is_active") or template["template_type"] != "application_received":
        raise HTTPException(409, "Choose an active application received template")
    organization = db.organizations.find_one({"_id": oid(org)})
    if not organization:
        raise HTTPException(409, "Organization unavailable")
    ids = [oid(value) for value in body.application_ids]
    if len(set(ids)) != len(ids):
        raise HTTPException(422, "Duplicate applications")
    recipients = []
    emails = set()
    for app_id in ids:
        application = scoped(db.applications, org, str(app_id))
        if application["job_id"] != job["_id"] or application["status"] != "applied":
            raise HTTPException(409, "Only applied candidates for this job are eligible")
        candidate = scoped(db.candidates, org, str(application["candidate_id"]))
        email = candidate["email"].strip()
        if not email or "@" not in email or any(c in email for c in "\r\n") or email.casefold() in emails:
            raise HTTPException(409, "Invalid or duplicate recipient")
        emails.add(email.casefold())
        values = {"candidate_name": candidate["name"], "job_title": job["title"], "company_name": organization["name"]}
        subject = render_template(template["subject"], values, template["template_type"])
        if "\r" in subject or "\n" in subject:
            raise HTTPException(422, "Invalid subject")
        recipients.append({"application_id": str(app_id), "email": email, "name": candidate["name"], "subject": subject, "body": render_template(template["body"], values, template["template_type"])})
    return {"job_title": job["title"], "recipients": recipients, "recipient_count": len(recipients)}

@router.post("/preview")
def preview(body: DraftInput, ctx: OrgContext = Depends(require_role("recruiter")), db: Database = Depends(get_db)):
    return build_preview(db, ctx.org_id, body)

@router.post("", status_code=201)
def create(body: DraftInput, request: Request, ctx: OrgContext = Depends(require_role("recruiter")), db: Database = Depends(get_db)):
    key = sha256(f"{ctx.org_id}:{body.request_id}".encode()).hexdigest()
    payload = body.model_dump(mode="json")
    query = {"_id": key, "org_id": ctx.org_id}
    existing = db.campaign_drafts.find_one(query)
    if not existing:
        doc = {"_id": key, "org_id": ctx.org_id, "input": payload, "name": body.name, "job_id": body.job_id, "template_id": body.template_id, "status": "draft", "created_at": datetime.now(timezone.utc), **build_preview(db, ctx.org_id, body)}
        try:
            db.campaign_drafts.insert_one(doc)
        except DuplicateKeyError:
            pass
        else:
            record_audit(db, "campaign.draft_created", ctx.user_id, ctx.org_id, request, key)
        existing = db.campaign_drafts.find_one(query)
    if not existing or existing["input"] != payload:
        raise HTTPException(409, "Request ID already used with different input")
    return public(existing, True)

@router.get("")
def listing(page: int = Query(1, ge=1), ctx: OrgContext = Depends(require_role("viewer")), db: Database = Depends(get_db)):
    query = {"org_id": ctx.org_id}
    return {"items": [public(d) for d in db.campaign_drafts.find(query).sort([("created_at", -1), ("_id", -1)]).skip((page-1)*20).limit(20)], "total": db.campaign_drafts.count_documents(query)}

@router.get("/{campaign_id}")
def detail(campaign_id: str, ctx: OrgContext = Depends(require_role("recruiter")), db: Database = Depends(get_db)):
    doc = db.campaign_drafts.find_one({"_id": campaign_id, "org_id": ctx.org_id})
    if not doc:
        raise HTTPException(404, "Campaign not found")
    return public(doc, True)
