
from datetime import datetime, timezone

from bson import ObjectId
from fastapi import HTTPException
from pymongo import ReturnDocument

from app.services.screening_runs import fingerprint


ALLOWED_TRANSITIONS = {
    "applied": {"shortlisted", "rejected"},
    "on_hold": {"shortlisted", "rejected"},
}


def utc_now():
    return datetime.now(timezone.utc)


def parse_id(value, label):
    if not ObjectId.is_valid(value):
        raise HTTPException(
            404,
            f"{label} not found",
        )

    return ObjectId(value)


def to_output(application):
    decision = application["recruitment_decision"]

    return {
        "decision_id": str(decision["_id"]),
        "application_id": str(application["_id"]),
        "screening_result_id": str(
            decision["screening_result_id"]
        ),
        "previous_status": decision["previous_status"],
        "status": decision["decision"],
        "screening_outcome": decision["screening_outcome"],
        "reason": decision["reason"],
        "decided_by": decision["decided_by"],
        "decided_at": decision["decided_at"],
        "notification_status": decision["notification_status"],
    }


def record_recruitment_decision(
    db,
    org_id,
    user_id,
    application_id,
    screening_result_id,
    decision,
    reason,
):
    if decision not in {"shortlisted", "rejected"}:
        raise HTTPException(422, "Invalid recruitment decision")

    reason = reason.strip()

    if not 10 <= len(reason) <= 2000:
        raise HTTPException(422, "Invalid decision reason")

    application_oid = parse_id(
        application_id,
        "Application",
    )

    screening_oid = parse_id(
        screening_result_id,
        "Screening result",
    )

    application = db.applications.find_one({
        "_id": application_oid,
        "org_id": org_id,
    })

    if application is None:
        raise HTTPException(404, "Application not found")

    existing = application.get("recruitment_decision")

    if existing:
        if (
            existing["decision"] == decision
            and existing["screening_result_id"] == screening_oid
            and existing["reason"] == reason
            and existing["decided_by"] == user_id
            and application["status"] == decision
        ):
            return to_output(application)

        raise HTTPException(
            409,
            "A recruitment decision already exists",
        )

    previous_status = application["status"]

    allowed = ALLOWED_TRANSITIONS.get(
        previous_status,
        set(),
    )

    if decision not in allowed:
        raise HTTPException(
            409,
            "Application status transition is not allowed",
        )

    screening = db.screening_results.find_one({
        "_id": screening_oid,
        "org_id": org_id,
        "application_id": application_oid,
        "job_id": application["job_id"],
        "candidate_id": application["candidate_id"],
    })

    if screening is None:
        raise HTTPException(
            404,
            "Matching screening result not found",
        )

    candidate = db.candidates.find_one({
        "_id": application["candidate_id"],
        "org_id": org_id,
    })

    if candidate is None:
        raise HTTPException(
            409,
            "Candidate profile is unavailable",
        )

    job = db.jobs.find_one({
        "_id": application["job_id"],
        "org_id": org_id,
    })

    if job is None:
        raise HTTPException(404, "Job not found")

    current_fingerprint = fingerprint(
        candidate,
        job["screening_rules"],
    )

    if screening["fingerprint"] != current_fingerprint:
        raise HTTPException(
            409,
            "Screening result is outdated. Run screening again.",
        )

    outcome = screening["outcome"]

    if outcome == "needs_review":
        raise HTTPException(
            409,
            "Resolve screening uncertainties before deciding",
        )

    if any(
        check.get("result") == "unknown"
        for check in screening.get("checks", [])
    ):
        raise HTTPException(
            409,
            "Unverified screening information requires review",
        )

    if outcome not in {"eligible", "ineligible"}:
        raise HTTPException(
            409,
            "Unsupported screening outcome",
        )

    if decision == "shortlisted" and outcome != "eligible":
        raise HTTPException(
            409,
            "Candidate must meet eligibility requirements",
        )

    timestamp = utc_now()
    decision_id = ObjectId()

    decision_document = {
        "_id": decision_id,
        "decision": decision,
        "previous_status": previous_status,
        "screening_result_id": screening_oid,
        "screening_outcome": outcome,
        "screening_fingerprint": current_fingerprint,
        "reason": reason,
        "decided_by": user_id,
        "decided_at": timestamp,
        "notification_status": "pending_event",
    }

    updated = db.applications.find_one_and_update(
        {
            "_id": application_oid,
            "org_id": org_id,
            "status": previous_status,
            "updated_at": application["updated_at"],
            "recruitment_decision": {"$exists": False},
        },
        {
            "$set": {
                "status": decision,
                "updated_at": timestamp,
                "recruitment_decision": decision_document,
            }
        },
        return_document=ReturnDocument.AFTER,
    )

    if updated is None:
        raise HTTPException(
            409,
            "Application changed concurrently. Reload and retry.",
        )

    return to_output(updated)


def get_recruitment_decision(
    db,
    org_id,
    application_id,
):
    application = db.applications.find_one({
        "_id": parse_id(application_id, "Application"),
        "org_id": org_id,
    })

    if application is None:
        raise HTTPException(404, "Application not found")

    if not application.get("recruitment_decision"):
        raise HTTPException(
            404,
            "Recruitment decision not found",
        )

    return to_output(application)
