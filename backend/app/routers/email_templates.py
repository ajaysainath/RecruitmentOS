
from datetime import datetime, timezone

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, Request
from pymongo.database import Database
from app.audit import record_audit
from app.db import get_db
from app.deps import OrgContext, require_role
from app.schemas.email_template import (
    EmailTemplateCreate,
    EmailTemplateUpdate,
    EmailTemplateOut,
    EmailTemplateList,
    EmailTemplatePreviewRequest,
    EmailTemplatePreviewResponse,
)
from app.services.email_templates import (
    validate_template,
    render_template,
)



router = APIRouter(
    prefix="/api/email-templates",
    tags=["email-templates"],
)


def now():
    return datetime.now(timezone.utc)


def to_out(doc):
    return EmailTemplateOut(
        id=str(doc["_id"]),
        name=doc["name"],
        template_type=doc["template_type"],
        subject=doc["subject"],
        body=doc["body"],
        is_active=doc["is_active"],
        created_at=doc["created_at"],
        updated_at=doc["updated_at"],
    )


def find_template(db, org_id, template_id):
    if not ObjectId.is_valid(template_id):
        raise HTTPException(404, "Template not found")

    doc = db.email_templates.find_one({
        "_id": ObjectId(template_id),
        "org_id": org_id,
    })

    if doc is None:
        raise HTTPException(404, "Template not found")

    return doc


@router.post("", response_model=EmailTemplateOut, status_code=201)
def create_template(
    body: EmailTemplateCreate,
    request: Request,
    ctx: OrgContext = Depends(require_role("recruiter")),
    db: Database = Depends(get_db),
):
    validate_template(body.subject, body.template_type)
    validate_template(body.body, body.template_type)

    timestamp = now()

    doc = {
        "org_id": ctx.org_id,
        **body.model_dump(),
        "is_active": False,
        "created_at": timestamp,
        "updated_at": timestamp,
    }

    result = db.email_templates.insert_one(doc)
    doc["_id"] = result.inserted_id

    record_audit(
        db,
        "email_template.created",
        ctx.user_id,
        ctx.org_id,
        request,
        str(doc["_id"]),
    )

    return to_out(doc)


@router.get("", response_model=EmailTemplateList)
def list_templates(
    ctx: OrgContext = Depends(require_role("viewer")),
    db: Database = Depends(get_db),
):
    query = {"org_id": ctx.org_id}

    docs = list(
        db.email_templates.find(query).sort("created_at", -1)
    )

    return EmailTemplateList(
        items=[to_out(doc) for doc in docs],
        total=len(docs),
    )


@router.get("/{template_id}", response_model=EmailTemplateOut)
def get_template(
    template_id: str,
    ctx: OrgContext = Depends(require_role("viewer")),
    db: Database = Depends(get_db),
):
    return to_out(find_template(db, ctx.org_id, template_id))


@router.patch("/{template_id}", response_model=EmailTemplateOut)
def update_template(
    template_id: str,
    body: EmailTemplateUpdate,
    request: Request,
    ctx: OrgContext = Depends(require_role("recruiter")),
    db: Database = Depends(get_db),
):
    existing = find_template(db, ctx.org_id, template_id)

    changes = body.model_dump(exclude_unset=True)

    if not changes:
        raise HTTPException(400, "No changes provided")

    if any(value is None for value in changes.values()):
        raise HTTPException(
            422,
            "Template fields cannot be set to null",
        )

    validate_template(
        changes.get("subject", existing["subject"]),
        existing["template_type"],
    )

    validate_template(
        changes.get("body", existing["body"]),
        existing["template_type"],
    )

    changes["updated_at"] = now()

    db.email_templates.update_one(
        {
            "_id": ObjectId(template_id),
            "org_id": ctx.org_id,
        },
        {"$set": changes},
    )

    updated = find_template(db, ctx.org_id, template_id)

    record_audit(
        db,
        "email_template.updated",
        ctx.user_id,
        ctx.org_id,
        request,
        template_id,
    )

    return to_out(updated)


@router.post(
    "/{template_id}/preview",
    response_model=EmailTemplatePreviewResponse,
)
def preview_template(
    template_id: str,
    body: EmailTemplatePreviewRequest,
    ctx: OrgContext = Depends(require_role("viewer")),
    db: Database = Depends(get_db),
):
    doc = find_template(db, ctx.org_id, template_id)

    values = body.model_dump()

    return EmailTemplatePreviewResponse(
        subject=render_template(
            doc["subject"], values, doc["template_type"]
        ),
        body=render_template(
            doc["body"], values, doc["template_type"]
        ),
    )
