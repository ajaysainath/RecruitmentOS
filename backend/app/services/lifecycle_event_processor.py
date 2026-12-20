
from datetime import datetime, timezone, timedelta
from uuid import uuid4

from bson import ObjectId
from fastapi import HTTPException
from pymongo import ReturnDocument

from app.services.lifecycle_events import (
    LIFECYCLE_EVENTS,
    EventIntegrityError,
    classify_event,
)

from app.services.lifecycle_notifications import (
    require,
    validate_lifecycle_source,
)

from app.services.lifecycle_notification_queue import (
    prepare_lifecycle_notification,
)


LEASE_SECONDS = 300
RETRY_SECONDS = 30
MAX_ATTEMPTS = 5

EVENT_TYPES = sorted(LIFECYCLE_EVENTS)


def now():

    return datetime.now(timezone.utc)


def ensure_test_database(db):

    require(
        db.name.startswith("recruitmentos_test_"),
        "Lifecycle processor restricted to test databases",
    )


def claim_next_lifecycle_event(db):

    ensure_test_database(db)

    timestamp = now()

    return db.automation_events.find_one_and_update(
        {
            "event_type": {"$in": EVENT_TYPES},
            "status": "pending",
            "$or": [
                {"next_attempt_at": {"$exists": False}},
                {"next_attempt_at": {"$lte": timestamp}},
            ],
        },
        {
            "$set": {
                "status": "processing",
                "claim_token": uuid4().hex,
                "claimed_at": timestamp,
                "updated_at": timestamp,
                "lease_expires_at": (
                    timestamp
                    + timedelta(seconds=LEASE_SECONDS)
                ),
            },
        },
        sort=[
            ("created_at", 1),
            ("_id", 1),
        ],
        return_document=ReturnDocument.AFTER,
    )


def finish_lifecycle_event(db, event, status, **fields):

    ensure_test_database(db)

    require(
        status in {
            "processed",
            "pending",
            "superseded",
            "needs_review",
        },
        "Invalid lifecycle processing outcome",
    )

    result = db.automation_events.update_one(
        {
            "_id": event["_id"],
            "org_id": event["org_id"],
            "event_type": event["event_type"],
            "status": "processing",
            "claim_token": event["claim_token"],
            "lease_expires_at": {"$gt": now()},
        },
        {
            "$set": {
                "status": status,
                "updated_at": now(),
                **fields,
            },
            "$unset": {
                "claim_token": "",
                "claimed_at": "",
                "lease_expires_at": "",
            },
        },
    )

    require(
        result.matched_count == 1,
        "Lifecycle processing claim lost",
    )

    return status


def process_lifecycle_event(db, event):

    ensure_test_database(db)

    require(
        event.get("event_type") in LIFECYCLE_EVENTS,
        "Unsupported lifecycle event",
    )

    require(
        event.get("status") == "processing",
        "Lifecycle event is not claimed",
    )

    current = db.automation_events.find_one({
        "_id": event["_id"],
        "org_id": event["org_id"],
        "status": "processing",
        "claim_token": event["claim_token"],
        "lease_expires_at": {"$gt": now()},
    })

    require(
        current == event,
        "Lifecycle event claim changed",
    )

    try:

        status, reason = classify_event(db, event)

        if status != "pending":

            return finish_lifecycle_event(
                db,
                event,
                status,
                reason=reason,
            )

        validate_lifecycle_source(db, event)

        workflows = list(
            db.workflows.find({
                "org_id": event["org_id"],
                "job_id": event["job_id"],
                "status": "active",
            }).limit(2)
        )

        if not workflows:

            finish_lifecycle_event(
                db,
                event,
                "pending",
                next_attempt_at=(
                    now()
                    + timedelta(seconds=RETRY_SECONDS)
                ),
                reason="Waiting for active workflow",
            )

            return "deferred"

        if len(workflows) != 1:

            return finish_lifecycle_event(
                db,
                event,
                "needs_review",
                reason="Conflicting active workflows",
            )

        result = prepare_lifecycle_notification(
            db,
            event["_id"],
        )

        notification = db.notification_queue.find_one({
            "_id": ObjectId(result["notification_id"]),
            "org_id": event["org_id"],
            "lifecycle_event_id": event["_id"],
            "workflow_id": workflows[0]["_id"],
            "status": "awaiting_lifecycle_delivery",
        })

        require(
            notification is not None,
            "Prepared lifecycle notification unavailable",
        )

        validate_lifecycle_source(db, event)

    except (
        HTTPException,
        EventIntegrityError,
        KeyError,
        TypeError,
        AttributeError,
    ) as exc:

        reason = (
            str(exc.detail)
            if isinstance(exc, HTTPException)
            else str(exc)
        )

        return finish_lifecycle_event(
            db,
            event,
            "needs_review",
            reason=reason,
        )

    return finish_lifecycle_event(
        db,
        event,
        "processed",
        workflow_id=notification["workflow_id"],
        notification_id=str(notification["_id"]),
        processed_at=now(),
    )


def recover_expired_lifecycle_claims(db):

    ensure_test_database(db)

    timestamp = now()

    result = db.automation_events.update_many(
        {
            "event_type": {"$in": EVENT_TYPES},
            "status": "processing",
            "lease_expires_at": {"$lte": timestamp},
        },
        {
            "$set": {
                "status": "pending",
                "next_attempt_at": timestamp,
                "updated_at": timestamp,
            },
            "$unset": {
                "claim_token": "",
                "claimed_at": "",
                "lease_expires_at": "",
            },
        },
    )

    return result.modified_count


def process_pending_lifecycle_events(db, batch_size=20):

    ensure_test_database(db)

    require(
        type(batch_size) is int
        and 1 <= batch_size <= 100,
        "Invalid lifecycle batch size",
    )

    summary = {
        "found": 0,
        "processed": 0,
        "superseded": 0,
        "needs_review": 0,
        "deferred": 0,
        "failed": 0,
        "recovered": recover_expired_lifecycle_claims(db),
    }

    for _ in range(batch_size):

        event = claim_next_lifecycle_event(db)

        if event is None:
            break

        summary["found"] += 1

        try:

            outcome = process_lifecycle_event(db, event)

            summary[outcome] += 1

        except Exception:

            summary["failed"] += 1

            attempts = event.get("attempts", 0) + 1

            try:

                if attempts >= MAX_ATTEMPTS:

                    finish_lifecycle_event(
                        db,
                        event,
                        "needs_review",
                        attempts=attempts,
                        reason="Maximum processing attempts reached",
                    )

                else:

                    finish_lifecycle_event(
                        db,
                        event,
                        "pending",
                        attempts=attempts,
                        next_attempt_at=(
                            now()
                            + timedelta(seconds=RETRY_SECONDS)
                        ),
                    )

            except HTTPException:

                # Another processor owns the event,
                # or the original lease has expired.

                pass

    return summary
