
from datetime import datetime, timezone

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pymongo.database import Database
from app.services.screening import ScreeningResult, evaluate_candidate
from app.audit import record_audit
from app.db import get_db
from app.deps import OrgContext, require_role
from app.schemas.jobs import (
    JobCreate,
    JobList,
    JobOut,
    JobUpdate,
)

router = APIRouter(prefix="/api/jobs", tags=["jobs"])


def now_utc():
    return datetime.now(timezone.utc)


def to_output(doc: dict) -> JobOut:
    return JobOut(
        id=str(doc["_id"]),
        title=doc["title"],
        department=doc.get("department"),
        location=doc.get("location"),
        description=doc.get("description"),
        screening_rules=doc["screening_rules"],
        status=doc["status"],
        created_at=doc["created_at"],
        updated_at=doc["updated_at"],
    )


def get_job(db: Database, org_id: str, job_id: str):
    try:
        oid = ObjectId(job_id)
    except (InvalidId, TypeError):
        raise HTTPException(404, "Job not found")

    job = db.jobs.find_one({
        "_id": oid,
        "org_id": org_id,
    })

    if job is None:
        raise HTTPException(404, "Job not found")

    return job


@router.post("", response_model=JobOut, status_code=201)
def create_job(
    request: Request,
    body: JobCreate,
    ctx: OrgContext = Depends(require_role("recruiter")),
    db: Database = Depends(get_db),
):
    timestamp = now_utc()

    doc = {
        **body.model_dump(),
        "org_id": ctx.org_id,
        "status": "draft",
        "created_by": ctx.user_id,
        "created_at": timestamp,
        "updated_at": timestamp,
    }

    result = db.jobs.insert_one(doc)

    record_audit(
        db,
        "job.create",
        ctx.user_id,
        ctx.org_id,
        request,
        str(result.inserted_id),
    )

    return to_output(doc)


@router.get("", response_model=JobList)
def list_jobs(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    ctx: OrgContext = Depends(require_role("viewer")),
    db: Database = Depends(get_db),
):
    query = {"org_id": ctx.org_id}

    total = db.jobs.count_documents(query)

    cursor = (
        db.jobs.find(query)
        .sort([("created_at", -1), ("_id", -1)])
        .skip((page - 1) * page_size)
        .limit(page_size)
    )

    return JobList(
        items=[to_output(doc) for doc in cursor],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/{job_id}", response_model=JobOut)
def get_job_details(
    job_id: str,
    ctx: OrgContext = Depends(require_role("viewer")),
    db: Database = Depends(get_db),
):
    return to_output(get_job(db, ctx.org_id, job_id))


@router.patch("/{job_id}", response_model=JobOut)
def update_job(
    job_id: str,
    request: Request,
    body: JobUpdate,
    ctx: OrgContext = Depends(require_role("recruiter")),
    db: Database = Depends(get_db),
):
    job = get_job(db, ctx.org_id, job_id)

    changes = body.model_dump(exclude_unset=True)

    if not changes:
        raise HTTPException(422, "No fields to update")

    # An active job cannot have its screening rules changed.
    # Pause it first, then update the requirements.
    if (
        "screening_rules" in changes
        and job["status"] == "active"
    ):
        raise HTTPException(
            409,
            "Pause the job before editing screening rules",
        )

    changes["updated_at"] = now_utc()

    db.jobs.update_one(
        {"_id": job["_id"], "org_id": ctx.org_id},
        {"$set": changes},
    )

    record_audit(
        db,
        "job.update",
        ctx.user_id,
        ctx.org_id,
        request,
        job_id,
    )

    updated = db.jobs.find_one({
        "_id": job["_id"],
        "org_id": ctx.org_id,
    })

    return to_output(updated)


@router.post(
    "/{job_id}/screen/{candidate_id}",
    response_model=ScreeningResult,
)
def screen_candidate(
    job_id: str,
    candidate_id: str,
    ctx: OrgContext = Depends(require_role("recruiter")),
    db: Database = Depends(get_db),
):
    job = get_job(db, ctx.org_id, job_id)

    try:
        candidate_oid = ObjectId(candidate_id)
    except (InvalidId, TypeError):
        raise HTTPException(404, "Candidate not found")

    candidate = db.candidates.find_one({
        "_id": candidate_oid,
        "org_id": ctx.org_id,
    })

    if candidate is None:
        raise HTTPException(404, "Candidate not found")

    return evaluate_candidate(
        candidate,
        job["screening_rules"],
    )
