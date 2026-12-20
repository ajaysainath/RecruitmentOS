
import logging

from datetime import (
    datetime,
    timezone,
    timedelta,
)

from uuid import uuid4

from bson import ObjectId
from fastapi import HTTPException
from pymongo import ReturnDocument

from app.services.decision_notifications import (
    prepare_decision_notification,
    DECISION_EVENTS,
)

from app.services.decision_delivery import (
    ensure_decision_delivery_indexes,
    validate_decision_delivery,
)


logger = logging.getLogger(__name__)

EVENT_TYPES = list(DECISION_EVENTS)

LEASE_SECONDS = 300
RETRY_SECONDS = 30
MAX_ATTEMPTS = 5


def now():
    return datetime.now(timezone.utc)


def recover_expired_decision_claims(db):

    result = db.automation_events.update_many(
        {
            "event_type": {"$in": EVENT_TYPES},
            "status": "processing",
            "lease_expires_at": {"$lte": now()},
        },
        {
            "$set": {
                "status": "pending",
                "updated_at": now(),
                "next_attempt_at": now(),
            },
            "$unset": {
                "claim_token": "",
                "claimed_at": "",
                "lease_expires_at": "",
            },
        },
    )

    return result.modified_count


def claim_next_decision_event(db):

    timestamp = now()

    return db.automation_events.find_one_and_update(
        {
            "event_type": {"$in": EVENT_TYPES},
            "status": "pending",
            "$or": [
                {
                    "next_attempt_at": {
                        "$exists": False
                    }
                },
                {
                    "next_attempt_at": {
                        "$lte": timestamp
                    }
                },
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
            }
        },
        sort=[("created_at", 1)],
        return_document=ReturnDocument.AFTER,
    )


def finish_event(db, event, status, **fields):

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

    if result.matched_count != 1:
        raise RuntimeError(
            "Decision event processing claim lost"
        )


def defer_event(db, event):

    finish_event(
        db,
        event,
        "pending",
        next_attempt_at=(
            now()
            + timedelta(seconds=RETRY_SECONDS)
        ),
    )

    return "deferred"


def process_decision_event(db, event):

    application = db.applications.find_one({
        "_id": event["application_id"],
        "org_id": event["org_id"],
    })

    if application is None:

        finish_event(
            db,
            event,
            "needs_review",
            reason="Application unavailable",
        )

        return "needs_review"

    decision = application.get(
        "recruitment_decision", {}
    )

    # Event recording may still be completing.
    if (
        decision.get("_id") == event["decision_id"]
        and decision.get("notification_status")
        == "pending_event"
    ):
        return defer_event(db, event)

    workflows = list(
        db.workflows.find({
            "org_id": event["org_id"],
            "job_id": event["job_id"],
            "status": "active",
        }).limit(2)
    )

    if not workflows:
        return defer_event(db, event)

    if len(workflows) != 1:

        finish_event(
            db,
            event,
            "needs_review",
            reason="Conflicting active workflows",
        )

        return "needs_review"

    workflow = workflows[0]

    try:

        result = prepare_decision_notification(
            db,
            event,
            workflow,
        )

    except HTTPException as exc:

        finish_event(
            db,
            event,
            "needs_review",
            reason=str(exc.detail),
        )

        return "needs_review"

    finish_event(
        db,
        event,
        "processed",
        workflow_id=workflow["_id"],
        notification_id=result["notification_id"],
        processed_at=now(),
    )

    return "processed"


def release_held_decision_notifications(
    db,
    batch_size=100,
):

    notifications = list(
        db.notification_queue.find({
            "status": "awaiting_decision_delivery",
            "event_type": {
                "$in": ["shortlisted", "rejected"]
            },
        })
        .sort("created_at", 1)
        .limit(batch_size)
    )

    summary = {
        "found": len(notifications),
        "released": 0,
        "needs_review": 0,
        "waiting": 0,
    }

    for notification in notifications:

        identity = {
            "_id": notification["_id"],
            "org_id": notification["org_id"],
            "status": "awaiting_decision_delivery",
        }

        event = db.automation_events.find_one({
            "_id": notification.get("decision_event_id"),
            "org_id": notification["org_id"],
        })

        if event and event["status"] in {
            "pending",
            "processing",
        }:

            summary["waiting"] += 1
            continue

        try:

            validate_decision_delivery(
                db,
                notification["org_id"],
                notification["workflow_id"],
                notification,
            )

        except HTTPException as exc:

            result = db.notification_queue.update_one(
                identity,
                {
                    "$set": {
                        "status": "needs_review",
                        "review_reason": str(exc.detail),
                        "updated_at": now(),
                    }
                },
            )

            summary["needs_review"] += (
                result.modified_count
            )

            continue

        result = db.notification_queue.update_one(
            identity,
            {
                "$set": {
                    "status": "prepared",
                    "authorized_at": now(),
                    "updated_at": now(),
                }
            },
        )

        summary["released"] += result.modified_count

    return summary


def process_pending_decision_events(
    db,
    batch_size=20,
):

    if not 1 <= batch_size <= 100:
        raise ValueError("Invalid batch size")

    ensure_decision_delivery_indexes(db)

    summary = {
        "found": 0,
        "processed": 0,
        "needs_review": 0,
        "deferred": 0,
        "failed": 0,
        "recovered": (
            recover_expired_decision_claims(db)
        ),
    }

    for _ in range(batch_size):

        event = claim_next_decision_event(db)

        if event is None:
            break

        summary["found"] += 1

        try:

            outcome = process_decision_event(
                db,
                event,
            )

            summary[outcome] += 1

        except Exception:

            logger.exception(
                "Decision event processing failed: %s",
                event["_id"],
            )

            attempts = event.get("attempts", 0) + 1

            try:

                if attempts >= MAX_ATTEMPTS:

                    finish_event(
                        db,
                        event,
                        "needs_review",
                        attempts=attempts,
                        reason="Maximum attempts reached",
                    )

                else:

                    finish_event(
                        db,
                        event,
                        "pending",
                        attempts=attempts,
                        next_attempt_at=(
                            now()
                            + timedelta(
                                seconds=RETRY_SECONDS
                            )
                        ),
                    )

            except RuntimeError:

                logger.warning(
                    "Decision event claim lost: %s",
                    event["_id"],
                )

            summary["failed"] += 1

    summary["notifications"] = (
        release_held_decision_notifications(db)
    )

    return summary
