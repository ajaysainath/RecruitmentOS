import re
from datetime import datetime, timezone

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError

from app.audit import record_audit
from app.db import get_db
from app.deps import OrgContext, require_role
from app.schemas.candidate import (
    STATUSES,
    CandidateCreate,
    CandidateList,
    CandidateOut,
    CandidateStats,
    CandidateStatus,
    CandidateUpdate,
    StatusChange,
)

router = APIRouter(prefix="/api/candidates", tags=["candidates"])

DUPLICATE_EMAIL = "A candidate with this email already exists"


def _now() -> datetime:
    return datetime.now(timezone.utc)



def _to_out(doc: dict) -> CandidateOut:
    return CandidateOut(
        id=str(doc["_id"]),
        name=doc["name"],
        email=doc["email"],
        phone=doc.get("phone"),
        status=doc["status"],
        source=doc.get("source"),
        notes=doc.get("notes"),

        # Screening information
        skills=doc.get("skills") or [],
        experience_years=doc.get("experience_years"),
        qualification=doc.get("qualification"),
        location=doc.get("location"),

        status_history=[
            StatusChange(**h)
            for h in doc.get("status_history", [])
        ],
        created_at=doc["created_at"],
        updated_at=doc["updated_at"],
    )



def _get_or_404(db: Database, org_id: str, candidate_id: str) -> dict:
    """Fetch a candidate, always scoped to the caller's organization."""
    try:
        oid = ObjectId(candidate_id)
    except InvalidId:
        raise HTTPException(404, "Candidate not found")
    doc = db.candidates.find_one({"_id": oid, "org_id": org_id})
    if doc is None:
        raise HTTPException(404, "Candidate not found")
    return doc


@router.get("", response_model=CandidateList)
def list_candidates(
    q: str | None = Query(default=None, max_length=100),
    status_filter: CandidateStatus | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    ctx: OrgContext = Depends(require_role("viewer")),
    db: Database = Depends(get_db),
) -> CandidateList:
    query: dict = {"org_id": ctx.org_id}
    if status_filter:
        query["status"] = status_filter
    if q and q.strip():
        pattern = re.escape(q.strip())
        query["$or"] = [
            {"name": {"$regex": pattern, "$options": "i"}},
            {"email": {"$regex": pattern, "$options": "i"}},
        ]

    total = db.candidates.count_documents(query)
    cursor = (
        db.candidates.find(query)
        .sort([("created_at", -1), ("_id", -1)])
        .skip((page - 1) * page_size)
        .limit(page_size)
    )
    return CandidateList(
        items=[_to_out(doc) for doc in cursor], total=total, page=page, page_size=page_size
    )


@router.get("/stats", response_model=CandidateStats)
def candidate_stats(
    ctx: OrgContext = Depends(require_role("viewer")),
    db: Database = Depends(get_db),
) -> CandidateStats:
    counts = {s: 0 for s in STATUSES}
    pipeline = [
        {"$match": {"org_id": ctx.org_id}},
        {"$group": {"_id": "$status", "count": {"$sum": 1}}},
    ]
    for row in db.candidates.aggregate(pipeline):
        counts[row["_id"]] = row["count"]
    return CandidateStats(total=sum(counts.values()), by_status=counts)


@router.post("", response_model=CandidateOut, status_code=201)
def create_candidate(
    request: Request,
    body: CandidateCreate,
    ctx: OrgContext = Depends(require_role("recruiter")),
    db: Database = Depends(get_db),
) -> CandidateOut:
    now = _now()
    doc = {
        "org_id": ctx.org_id,
        "name": body.name,
        "email": body.email.lower(),
        "phone": body.phone,
        "status": body.status,
        "source": body.source,
        "notes": body.notes,
        "status_history": [{"status": body.status, "at": now, "by": ctx.user_id}],
        "created_by": ctx.user_id,
        "created_at": now,
        "updated_at": now,
        "skills": body.skills,
        "experience_years": body.experience_years,
        "qualification": body.qualification,
        "location": body.location,

    }
    try:
        inserted = db.candidates.insert_one(doc)
    except DuplicateKeyError:
        raise HTTPException(409, DUPLICATE_EMAIL)

    record_audit(db, "candidate.create", ctx.user_id, ctx.org_id, request, str(inserted.inserted_id))
    return _to_out(doc)


@router.get("/{candidate_id}", response_model=CandidateOut)
def get_candidate(
    candidate_id: str,
    ctx: OrgContext = Depends(require_role("viewer")),
    db: Database = Depends(get_db),
) -> CandidateOut:
    return _to_out(_get_or_404(db, ctx.org_id, candidate_id))


@router.patch("/{candidate_id}", response_model=CandidateOut)
def update_candidate(
    candidate_id: str,
    request: Request,
    body: CandidateUpdate,
    ctx: OrgContext = Depends(require_role("recruiter")),
    db: Database = Depends(get_db),
) -> CandidateOut:
    current = _get_or_404(db, ctx.org_id, candidate_id)
    changes = body.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(422, "No fields to update")
    if "email" in changes:
        changes["email"] = changes["email"].lower()

    now = _now()
    update: dict = {"$set": {**changes, "updated_at": now}}
    status_changed = "status" in changes and changes["status"] != current["status"]
    if status_changed:
        update["$push"] = {"status_history": {"status": changes["status"], "at": now, "by": ctx.user_id}}

    try:
        db.candidates.update_one({"_id": current["_id"], "org_id": ctx.org_id}, update)
    except DuplicateKeyError:
        raise HTTPException(409, DUPLICATE_EMAIL)

    action = "candidate.status_change" if status_changed else "candidate.update"
    record_audit(db, action, ctx.user_id, ctx.org_id, request, candidate_id)
    return _to_out(db.candidates.find_one({"_id": current["_id"]}))


@router.delete("/{candidate_id}", status_code=204)
def delete_candidate(
    candidate_id: str,
    request: Request,
    ctx: OrgContext = Depends(require_role("admin")),
    db: Database = Depends(get_db),
) -> Response:
    current = _get_or_404(db, ctx.org_id, candidate_id)
    db.candidates.delete_one({"_id": current["_id"], "org_id": ctx.org_id})
    record_audit(db, "candidate.delete", ctx.user_id, ctx.org_id, request, candidate_id)
    return Response(status_code=204)