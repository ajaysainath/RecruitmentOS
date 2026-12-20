
from datetime import datetime, timezone

from pymongo.errors import DuplicateKeyError

from app.services.application_events import (
    ensure_application_event_indexes,
)


DECISION_EVENT_TYPES = {
    "shortlisted": "application.shortlisted",
    "rejected": "application.rejected",
}


def utc_now():
    return datetime.now(timezone.utc)


def record_decision_event(db, application):

    decision = application.get("recruitment_decision")

    if not decision:
        raise ValueError("Recruitment decision is missing")

    decision_type = decision["decision"]

    if decision_type not in DECISION_EVENT_TYPES:
        raise ValueError("Unsupported recruitment decision")

    if application["status"] != decision_type:
        raise ValueError(
            "Application status does not match decision"
        )

    event_type = DECISION_EVENT_TYPES[decision_type]

    event_key = (
        f"{event_type}:"
        f"{application['org_id']}:"
        f"{application['_id']}:"
        f"{decision['_id']}"
    )

    event = {
        "event_key": event_key,
        "event_type": event_type,
        "org_id": application["org_id"],
        "application_id": application["_id"],
        "job_id": application["job_id"],
        "candidate_id": application["candidate_id"],
        "decision_id": decision["_id"],
        "decision": decision_type,
        "screening_result_id": (
            decision["screening_result_id"]
        ),
        "screening_outcome": (
            decision["screening_outcome"]
        ),
        "decided_by": decision["decided_by"],
        "source": "recruiter_approved_decision",
        "status": "pending",
        "attempts": 0,
        "created_at": decision["decided_at"],
        "recorded_at": utc_now(),
    }

    ensure_application_event_indexes(db)

    try:
        result = db.automation_events.update_one(
            {"event_key": event_key},
            {"$setOnInsert": event},
            upsert=True,
        )

        created = result.upserted_id is not None

    except DuplicateKeyError:
        created = False

    stored = db.automation_events.find_one({
        "event_key": event_key,
        "org_id": application["org_id"],
        "application_id": application["_id"],
        "decision_id": decision["_id"],
        "event_type": event_type,
    })

    if stored is None:
        raise RuntimeError(
            "Decision event could not be retrieved"
        )

    db.applications.update_one(
        {
            "_id": application["_id"],
            "org_id": application["org_id"],
            "status": decision_type,
            "recruitment_decision._id": decision["_id"],
            "recruitment_decision.notification_status": (
                "pending_event"
            ),
        },
        {
            "$set": {
                "recruitment_decision.notification_status": (
                    "event_recorded"
                ),
                "recruitment_decision.event_id": (
                    stored["_id"]
                ),
                "recruitment_decision.event_recorded_at": (
                    utc_now()
                ),
            }
        },
    )

    return {
        "event_id": str(stored["_id"]),
        "event_type": event_type,
        "created": created,
    }


def recover_pending_decision_events(
    db,
    batch_size=100,
):

    if not 1 <= batch_size <= 500:
        raise ValueError(
            "Batch size must be between 1 and 500"
        )

    ensure_application_event_indexes(db)

    applications = list(
        db.applications.find({
            "recruitment_decision.notification_status": (
                "pending_event"
            ),
        })
        .sort("recruitment_decision.decided_at", 1)
        .limit(batch_size)
    )

    summary = {
        "found": len(applications),
        "created": 0,
        "duplicates_skipped": 0,
        "needs_review": 0,
    }

    for application in applications:

        try:
            result = record_decision_event(
                db,
                application,
            )

            if result["created"]:
                summary["created"] += 1
            else:
                summary["duplicates_skipped"] += 1

        except (ValueError, KeyError, TypeError):

            updated = db.applications.update_one(
                {
                    "_id": application["_id"],
                    "org_id": application["org_id"],
                    "recruitment_decision.notification_status": (
                        "pending_event"
                    ),
                },
                {
                    "$set": {
                        "recruitment_decision.notification_status": (
                            "needs_review"
                        ),
                        "recruitment_decision.review_reason": (
                            "Invalid recruitment decision data"
                        ),
                    }
                },
            )

            summary["needs_review"] += (
                updated.modified_count
            )

    return summary
