import logging

from app.services.application_events import (
    record_application_created,
)
from datetime import datetime, timezone

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError

from app.audit import record_audit
from app.db import get_db
from app.deps import OrgContext, require_role
from app.routers.jobs import get_job
from app.schemas.application import (
    ApplicationCreate,
    ApplicationOut,
    ApplicationList,
    ScreeningPreviewItem,
    BatchScreeningPreview,
)
from app.services.screening import evaluate_candidate
from app.schemas.screening_run import (
    StoredScreeningItem,
    StoredScreeningResponse,
)
from app.services.screening_runs import (
    ensure_screening_indexes,
    screen_and_record,
)

router = APIRouter(
    prefix="/api/applications",
    tags=["applications"],
)
logger = logging.getLogger(__name__)

def utc_now():
    return datetime.now(timezone.utc)


def parse_id(value: str) -> ObjectId:
    try:
        return ObjectId(value)
    except (InvalidId, TypeError):
        raise HTTPException(404, "Record not found")


def to_output(doc: dict) -> ApplicationOut:
    return ApplicationOut(
        id=str(doc["_id"]),
        job_id=str(doc["job_id"]),
        candidate_id=str(doc["candidate_id"]),
        status=doc["status"],
        created_at=doc["created_at"],
        updated_at=doc["updated_at"],
    )


@router.post(
    "",
    response_model=ApplicationOut,
    status_code=201,
)
def create_application(
    request: Request,
    body: ApplicationCreate,
    ctx: OrgContext = Depends(require_role("recruiter")),
    db: Database = Depends(get_db),
):
    job = get_job(db, ctx.org_id, body.job_id)

    candidate = db.candidates.find_one({
        "_id": parse_id(body.candidate_id),
        "org_id": ctx.org_id,
    })

    if candidate is None:
        raise HTTPException(404, "Candidate not found")

    # One application per candidate per job.
    db.applications.create_index(
        [("org_id", 1), ("job_id", 1), ("candidate_id", 1)],
        unique=True,
    )

    timestamp = utc_now()

    doc = {
        "org_id": ctx.org_id,
        "job_id": job["_id"],
        "candidate_id": candidate["_id"],
        "status": "applied",
        "created_at": timestamp,
        "updated_at": timestamp,
    }

    try:
        result = db.applications.insert_one(doc)
    except DuplicateKeyError:
        raise HTTPException(
            409,
            "Candidate has already applied for this job",
        )
    try:
        record_application_created(
            db=db,
            org_id=ctx.org_id,
            application=doc,
        )
    except Exception:
        logger.exception(
            "Failed to record application.created event "
            "for application %s",
            result.inserted_id,
        )

    record_audit(
        db,
        "application.create",
        ctx.user_id,
        ctx.org_id,
        request,
        str(result.inserted_id),
    )

    return to_output(doc)

@router.get("", response_model=ApplicationList)
def list_applications(
    job_id: str = Query(...),
    ctx: OrgContext = Depends(require_role("viewer")),
    db: Database = Depends(get_db),
):
    job = get_job(db, ctx.org_id, job_id)

    query = {
        "org_id": ctx.org_id,
        "job_id": job["_id"],
    }

    docs = list(
        db.applications.find(query)
        .sort("created_at", -1)
        .limit(1000)
    )

    return ApplicationList(
        items=[to_output(doc) for doc in docs],
        total=db.applications.count_documents(query),
    )


@router.post(
    "/jobs/{job_id}/screen-preview",
    response_model=BatchScreeningPreview,
)
def screen_job_applications(
    job_id: str,
    ctx: OrgContext = Depends(require_role("recruiter")),
    db: Database = Depends(get_db),
):
    job = get_job(db, ctx.org_id, job_id)

    query = {
        "org_id": ctx.org_id,
        "job_id": job["_id"],
    }

    total = db.applications.count_documents(query)

    if total > 1000:
        raise HTTPException(
            409,
            "Preview supports up to 1000 applications. "
            "Use paginated batch processing for larger jobs.",
        )

    applications = list(db.applications.find(query))

    candidate_ids = [
        application["candidate_id"]
        for application in applications
    ]

    candidates = {
        doc["_id"]: doc
        for doc in db.candidates.find({
            "_id": {"$in": candidate_ids},
            "org_id": ctx.org_id,
        })
    }

    results = []

    for application in applications:
        candidate = candidates.get(application["candidate_id"])

        if candidate is None:
            # A deleted or unavailable profile must not
            # be treated as an automatic rejection.
            results.append(ScreeningPreviewItem(
                application_id=str(application["_id"]),
                candidate_id=str(application["candidate_id"]),
                candidate_name="Unavailable candidate",
                outcome="needs_review",
                checks=[{
                    "field": "candidate",
                    "result": "unknown",
                    "reason": "Candidate profile is unavailable",
                }],
            ))
            continue

        evaluation = evaluate_candidate(
            candidate,
            job["screening_rules"],
        )

        results.append(ScreeningPreviewItem(
            application_id=str(application["_id"]),
            candidate_id=str(candidate["_id"]),
            candidate_name=candidate["name"],
            outcome=evaluation.outcome,
            checks=[
                check.model_dump()
                for check in evaluation.checks
            ],
        ))

    return BatchScreeningPreview(
        job_id=job_id,
        total=len(results),
        eligible=sum(
            item.outcome == "eligible"
            for item in results
        ),
        ineligible=sum(
            item.outcome == "ineligible"
            for item in results
        ),
        needs_review=sum(
            item.outcome == "needs_review"
            for item in results
        ),
        results=results,
    )


@router.post(
    "/jobs/{job_id}/screen-run",
    response_model=StoredScreeningResponse,
)
def run_and_store_screening(
    job_id: str,
    request: Request,
    ctx: OrgContext = Depends(require_role("recruiter")),
    db: Database = Depends(get_db),
):
    job = get_job(db, ctx.org_id, job_id)

    query = {
        "org_id": ctx.org_id,
        "job_id": job["_id"],
    }

    total = db.applications.count_documents(query)

    if total > 1000:
        raise HTTPException(
            409,
            "This endpoint supports up to 1000 applications",
        )

    # For this milestone, stop processing if a candidate
    # profile is missing. Do not create a rejection event.
    applications = list(db.applications.find(query))

    candidate_ids = [
        application["candidate_id"]
        for application in applications
    ]

    candidates = {
        doc["_id"]: doc
        for doc in db.candidates.find({
            "_id": {"$in": candidate_ids},
            "org_id": ctx.org_id,
        })
    }

    if any(
        application["candidate_id"] not in candidates
        for application in applications
    ):
        raise HTTPException(
            409,
            "Some candidate profiles are unavailable. "
            "Resolve them before running screening.",
        )

    ensure_screening_indexes(db)

    results = []

    for application in applications:
        candidate = candidates[application["candidate_id"]]

        stored, created = screen_and_record(
            db=db,
            org_id=ctx.org_id,
            job=job,
            application=application,
            candidate=candidate,
        )

        results.append(StoredScreeningItem(
            application_id=str(application["_id"]),
            candidate_id=str(candidate["_id"]),
            outcome=stored["outcome"],
            screening_result_id=str(stored["_id"]),
            newly_created=created,
        ))

    record_audit(
        db,
        "screening.batch_run",
        ctx.user_id,
        ctx.org_id,
        request,
        job_id,
    )

    return StoredScreeningResponse(
        job_id=job_id,
        total=len(results),
        eligible=sum(
            item.outcome == "eligible"
            for item in results
        ),
        ineligible=sum(
            item.outcome == "ineligible"
            for item in results
        ),
        needs_review=sum(
            item.outcome == "needs_review"
            for item in results
        ),
        newly_created=sum(
            item.newly_created for item in results
        ),
        reused=sum(
            not item.newly_created for item in results
        ),
        results=results,
    )
@router.get("/{application_id}/screening-results")
def get_application_screening_results(
    application_id: str,
    ctx: OrgContext = Depends(require_role("recruiter")),
    db: Database = Depends(get_db),
):
    from app.services.screening_runs import fingerprint

    application = db.applications.find_one({
        "_id": parse_id(application_id),
        "org_id": ctx.org_id,
    })

    if application is None:
        raise HTTPException(404, "Application not found")

    candidate = db.candidates.find_one({
        "_id": application["candidate_id"],
        "org_id": ctx.org_id,
    })

    if candidate is None:
        raise HTTPException(409, "Candidate profile is unavailable")

    job = db.jobs.find_one({
        "_id": application["job_id"],
        "org_id": ctx.org_id,
    })

    if job is None:
        raise HTTPException(404, "Job not found")

    digest = fingerprint(
        candidate,
        job["screening_rules"],
    )

    result = db.screening_results.find_one({
        "org_id": ctx.org_id,
        "application_id": application["_id"],
        "candidate_id": candidate["_id"],
        "job_id": job["_id"],
        "fingerprint": digest,
    })

    if result is None:
        raise HTTPException(
            404,
            "No current screening result. Run screening again.",
        )

    checks = result["checks"]
    outcome = result["outcome"]

    has_unknown = any(
        check["result"] == "unknown"
        for check in checks
    )

    allowed_decisions = []

    if (
        application["status"] in {"applied", "on_hold"}
        and not application.get("recruitment_decision")
        and not has_unknown
    ):
        if outcome == "eligible":
            allowed_decisions = [
                "shortlisted",
                "rejected",
            ]

        elif outcome == "ineligible":
            allowed_decisions = ["rejected"]

    return {
        "screening_result_id": str(result["_id"]),
        "application_id": str(application["_id"]),
        "candidate_id": str(candidate["_id"]),
        "job_id": str(job["_id"]),
        "application_status": application["status"],
        "outcome": outcome,
        "checks": checks,
        "created_at": result["created_at"],
        "allowed_decisions": allowed_decisions,
    }