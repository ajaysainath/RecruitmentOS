
from datetime import datetime, timezone

from pymongo.errors import DuplicateKeyError


def utc_now():
    return datetime.now(timezone.utc)


def ensure_application_event_indexes(db):
    db.automation_events.create_index(
        [("event_key", 1)],
        unique=True,
    )

    db.automation_events.create_index([
        ("event_type", 1),
        ("status", 1),
        ("created_at", 1),
    ])


def record_application_created(
    db,
    org_id,
    application,
    *,
    recovered=False,
):
    ensure_application_event_indexes(db)

    event_key = (
        f"application.created:"
        f"{org_id}:"
        f"{application['_id']}"
    )

    event = {
        "event_key": event_key,
        "org_id": org_id,
        "job_id": application["job_id"],
        "application_id": application["_id"],
        "candidate_id": application["candidate_id"],
        "event_type": "application.created",
        "status": (
            "needs_review" if recovered else "pending"
        ),
        "created_at": application["created_at"],
        "recorded_at": utc_now(),
        "attempts": 0,
        "source": (
            "reconciliation"
            if recovered
            else "application_submission"
        ),
    }

    if recovered:
        event.update({
            "recovered_at": utc_now(),
            "reason": (
                "Missing historical application event. "
                "Automatic delivery authorization "
                "requires review."
            ),
        })

    try:
        result = db.automation_events.update_one(
            {"event_key": event_key},
            {"$setOnInsert": event},
            upsert=True,
        )

        return result.upserted_id is not None

    except DuplicateKeyError:
        return False


def recover_missing_application_events(
    db,
    batch_size=100,
):
    if not 1 <= batch_size <= 500:
        raise ValueError(
            "Batch size must be between 1 and 500"
        )

    ensure_application_event_indexes(db)

    pipeline = [
        {
            "$match": {
                "org_id": {"$type": "string"},
                "job_id": {"$type": "objectId"},
                "candidate_id": {"$type": "objectId"},
                "created_at": {"$type": "date"},
            }
        },
        {
            "$addFields": {
                "expected_event_key": {
                    "$concat": [
                        "application.created:",
                        "$org_id",
                        ":",
                        {"$toString": "$_id"},
                    ]
                }
            }
        },
        {
            "$lookup": {
                "from": "automation_events",
                "localField": "expected_event_key",
                "foreignField": "event_key",
                "as": "existing_events",
            }
        },
        {
            "$match": {
                "existing_events.0": {
                    "$exists": False,
                }
            }
        },
        {
            "$sort": {
                "created_at": 1,
            }
        },
        {
            "$limit": batch_size,
        },
        {
            "$project": {
                "existing_events": 0,
                "expected_event_key": 0,
            }
        },
    ]

    applications = list(
        db.applications.aggregate(pipeline)
    )

    summary = {
        "found": len(applications),
        "recovered": 0,
        "duplicates_skipped": 0,
        "needs_review": 0,
    }

    for application in applications:

        created = record_application_created(
            db=db,
            org_id=application["org_id"],
            application=application,
            recovered=True,
        )

        if created:
            summary["recovered"] += 1
            summary["needs_review"] += 1

        else:
            summary["duplicates_skipped"] += 1

    return summary
