
from datetime import datetime, timezone

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, Request
from pymongo.database import Database

from app.audit import record_audit
from app.db import get_db

from app.services.workflow_uniqueness import (
    verify_active_workflow_index,
    activate_workflow_safely,
)

from app.deps import OrgContext, require_role
from app.routers.jobs import get_job
from app.schemas.workflow import (
    WorkflowCreate,
    WorkflowOut,
    WorkflowList,
)
from app.services.notification_queue import (
    prepare_application_notifications,
)
from app.services.mock_email_sender import (
    process_mock_notification,
)
from app.services.notification_worker import (
    process_notification_batch,
)


router = APIRouter(
    prefix="/api/workflows",
    tags=["workflows"],
)


def now():
    return datetime.now(timezone.utc)


def to_out(doc):
    return WorkflowOut(
        id=str(doc["_id"]),
        name=doc["name"],
        job_id=str(doc["job_id"]),
        rules=[
            {
                "event": rule["event"],
                "template_id": str(rule["template_id"]),
            }
            for rule in doc["rules"]
        ],
        status=doc["status"],
        created_at=doc["created_at"],
        updated_at=doc["updated_at"],
    )


def get_workflow(db, org_id, workflow_id):
    if not ObjectId.is_valid(workflow_id):
        raise HTTPException(404, "Workflow not found")

    workflow = db.workflows.find_one({
        "_id": ObjectId(workflow_id),
        "org_id": org_id,
    })

    if workflow is None:
        raise HTTPException(404, "Workflow not found")

    return workflow


@router.post("", response_model=WorkflowOut, status_code=201)
def create_workflow(
    body: WorkflowCreate,
    request: Request,
    ctx: OrgContext = Depends(require_role("recruiter")),
    db: Database = Depends(get_db),
):
    get_job(db, ctx.org_id, body.job_id)

    # Verify every template belongs to this organization
    # and matches its configured event type.
    for rule in body.rules:
        if not ObjectId.is_valid(rule.template_id):
            raise HTTPException(422, "Invalid template ID")

        template = db.email_templates.find_one({
            "_id": ObjectId(rule.template_id),
            "org_id": ctx.org_id,
        })

        if template is None:
            raise HTTPException(404, "Email template not found")

        if template["template_type"] != rule.event:
            raise HTTPException(
                422,
                "Template type does not match workflow event",
            )

    timestamp = now()

    doc = {
        "org_id": ctx.org_id,
        "name": body.name,
        "job_id": ObjectId(body.job_id),
        "rules": [
            {
                "event": rule.event,
                "template_id": ObjectId(rule.template_id),
            }
            for rule in body.rules
        ],
        "status": "draft",
        "created_at": timestamp,
        "updated_at": timestamp,
    }

    result = db.workflows.insert_one(doc)
    doc["_id"] = result.inserted_id

    record_audit(
        db,
        "workflow.created",
        ctx.user_id,
        ctx.org_id,
        request,
        str(doc["_id"]),
    )

    return to_out(doc)


@router.get("", response_model=WorkflowList)
def list_workflows(
    ctx: OrgContext = Depends(require_role("viewer")),
    db: Database = Depends(get_db),
):
    docs = list(
        db.workflows.find({
            "org_id": ctx.org_id,
        }).sort("created_at", -1)
    )

    return WorkflowList(
        items=[to_out(doc) for doc in docs],
        total=len(docs),
    )


@router.get("/{workflow_id}", response_model=WorkflowOut)
def read_workflow(
    workflow_id: str,
    ctx: OrgContext = Depends(require_role("viewer")),
    db: Database = Depends(get_db),
):
    return to_out(
        get_workflow(db, ctx.org_id, workflow_id)
    )



@router.post(
    "/{workflow_id}/activate",
    response_model=WorkflowOut,
)
def activate_workflow(
    workflow_id: str,
    request: Request,
    ctx: OrgContext = Depends(require_role("admin")),
    db: Database = Depends(get_db),
):
    workflow = get_workflow(db, ctx.org_id, workflow_id)

    verify_active_workflow_index(db)


    if not workflow["rules"]:
        raise HTTPException(
            409,
            "Configure at least one workflow rule first",
        )

    # Do not allow conflicting active workflows
    # for the same organization and job.
    conflicting_workflow = db.workflows.find_one({
        "org_id": ctx.org_id,
        "job_id": workflow["job_id"],
        "status": "active",
        "_id": {"$ne": workflow["_id"]},
    })

    if conflicting_workflow is not None:
        raise HTTPException(
            409,
            "Another workflow is already active for this job",
        )

    # Repeated activation must not reset the timestamp.
    if workflow["status"] == "active":
        return to_out(workflow)

    timestamp = now()

    changed = activate_workflow_safely(
        db,
        workflow,
        timestamp,
    )

    if not changed:

        return to_out(
            get_workflow(
                db,
                ctx.org_id,
                workflow_id,
            )
        )

    record_audit(
        db,
        "workflow.activated",
        ctx.user_id,
        ctx.org_id,
        request,
        workflow_id,
    )

    return to_out(
        get_workflow(db, ctx.org_id, workflow_id)
    )



@router.post(
    "/{workflow_id}/pause",
    response_model=WorkflowOut,
)
def pause_workflow(
    workflow_id: str,
    request: Request,
    ctx: OrgContext = Depends(require_role("admin")),
    db: Database = Depends(get_db),
):
    workflow = get_workflow(db, ctx.org_id, workflow_id)

    if workflow["status"] == "paused":
        return to_out(workflow)

    timestamp = now()

    db.workflows.update_one(
        {
            "_id": workflow["_id"],
            "org_id": ctx.org_id,
        },
        {
            "$set": {
                "status": "paused",
                "paused_at": timestamp,
                "updated_at": timestamp,
            }
        },
    )

    record_audit(
        db,
        "workflow.paused",
        ctx.user_id,
        ctx.org_id,
        request,
        workflow_id,
    )

    return to_out(
        get_workflow(db, ctx.org_id, workflow_id)
    )


@router.post("/{workflow_id}/prepare-notifications")
def prepare_workflow_notifications(
    workflow_id: str,
    request: Request,
    ctx: OrgContext = Depends(require_role("admin")),
    db: Database = Depends(get_db),
):
    workflow = get_workflow(
        db,
        ctx.org_id,
        workflow_id,
    )

    result = prepare_application_notifications(
        db=db,
        org_id=ctx.org_id,
        workflow=workflow,
    )

    record_audit(
        db,
        "workflow.notifications_prepared",
        ctx.user_id,
        ctx.org_id,
        request,
        workflow_id,
    )

    return result


@router.get("/{workflow_id}/notifications")
def list_workflow_notifications(
    workflow_id: str,
    ctx: OrgContext = Depends(require_role("viewer")),
    db: Database = Depends(get_db),
):
    workflow = get_workflow(
        db,
        ctx.org_id,
        workflow_id,
    )

    docs = list(
        db.notification_queue.find({
            "org_id": ctx.org_id,
            "workflow_id": workflow["_id"],
        }).sort("created_at", -1).limit(100)
    )

    items = []

    for doc in docs:
        items.append({
            "id": str(doc["_id"]),
            "application_id": str(doc["application_id"]),
            "candidate_id": str(doc["candidate_id"]),
            "recipient_email": doc["recipient_email"],
            "event_type": doc["event_type"],
            "subject": doc["subject"],
            "body": doc["body"],
            "status": doc["status"],
            "created_at": doc["created_at"],
            "mock_sent_at": doc.get("mock_sent_at"),
            "delivery_provider": doc.get("delivery_provider"),
        })

    return {
        "workflow_id": workflow_id,
        "total": db.notification_queue.count_documents({
            "org_id": ctx.org_id,
            "workflow_id": workflow["_id"],
        }),
        "items": items,
    }

@router.post(
    "/{workflow_id}/notifications/{notification_id}/mock-send"
)
def mock_send_workflow_notification(
    workflow_id: str,
    notification_id: str,
    request: Request,
    ctx: OrgContext = Depends(require_role("admin")),
    db: Database = Depends(get_db),
):
    workflow = get_workflow(
        db,
        ctx.org_id,
        workflow_id,
    )

    result = process_mock_notification(
        db=db,
        org_id=ctx.org_id,
        workflow_id=workflow["_id"],
        notification_id=notification_id,
    )

    if result["processed"]:
        record_audit(
            db,
            "notification.mock_delivered",
            ctx.user_id,
            ctx.org_id,
            request,
            notification_id,
        )

    return result


@router.post("/{workflow_id}/process-batch")
def process_workflow_batch(
    workflow_id: str,
    request: Request,
    batch_size: int = 10,
    ctx: OrgContext = Depends(require_role("admin")),
    db: Database = Depends(get_db),
):
    workflow = get_workflow(
        db,
        ctx.org_id,
        workflow_id,
    )

    result = process_notification_batch(
        db=db,
        org_id=ctx.org_id,
        workflow_id=workflow["_id"],
        batch_size=batch_size,
    )

    record_audit(
        db,
        "workflow.batch_processed",
        ctx.user_id,
        ctx.org_id,
        request,
        workflow_id,
    )

    return result
