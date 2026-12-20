
import logging
from datetime import datetime, timezone, timedelta
from uuid import uuid4
from pymongo import ReturnDocument
from app.services.notification_queue import (
    prepare_single_application_notification,
)


logger = logging.getLogger(__name__)

MAX_ATTEMPTS = 5
RETRY_DELAY_SECONDS = 30
EVENT_LEASE_SECONDS = 300

def utc_now():
    return datetime.now(timezone.utc)


def update_event(db, event, status, **fields):
    result = db.automation_events.update_one(
        {
            "_id": event["_id"],
            "org_id": event["org_id"],
            "event_type": "application.created",
            "status": "processing",
            "claim_token": event["claim_token"],
        },
        {
            "$set": {
                "status": status,
                "updated_at": utc_now(),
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
        raise RuntimeError("Event processing claim lost")


def process_application_event(db, event):
    
    org_id = event["org_id"]

    application = db.applications.find_one({
        "_id": event["application_id"],
        "org_id": org_id,
        "job_id": event["job_id"],
        "candidate_id": event["candidate_id"],
    })

    if application is None:
        update_event(
            db,
            event,
            "needs_review",
            reason="Application unavailable",
        )
        return "needs_review"

    workflows = list(
        db.workflows.find({
            "org_id": org_id,
            "job_id": event["job_id"],
            "status": "active",
        }).limit(2)
    )

    if not workflows:
        # Wait until a workflow is active before
        # evaluating its authorization period.
        return "deferred"

    if len(workflows) != 1:
        update_event(
            db,
            event,
            "needs_review",
            reason="Conflicting active workflows",
        )
        return "needs_review"

    workflow = workflows[0]

    activated_at = workflow.get("activated_at")

    if activated_at is None:
        update_event(
            db,
            event,
            "needs_review",
            reason="Workflow activation timestamp missing",
        )
        return "needs_review"

    # Do not automatically send notifications for
    # applications outside the current activation period.
    if application["created_at"] <= activated_at:
        update_event(
            db,
            event,
            "needs_review",
            reason="Application predates current activation",
        )
        return "needs_review"

    rule = next(
        (
            rule
            for rule in workflow["rules"]
            if rule["event"] == "application_received"
        ),
        None,
    )

    if rule is None:
        update_event(
            db,
            event,
            "skipped",
            reason="Application received rule not configured",
        )
        return "skipped"

    # Recheck the activation period before preparation.
    current_workflow = db.workflows.find_one({
        "_id": workflow["_id"],
        "org_id": org_id,
        "status": "active",
        "activated_at": activated_at,
    })

    if current_workflow is None:
        return "deferred"

    result = prepare_single_application_notification(
        db=db,
        org_id=org_id,
        workflow=current_workflow,
        application_id=application["_id"],
    )

    update_event(
        db,
        event,
        "processed",
        workflow_id=workflow["_id"],
        notification_id=result["notification_id"],
        processed_at=utc_now(),
    )

    return "processed"
def recover_expired_events(db):
    result = db.automation_events.update_many(
        {
            "event_type": "application.created",
            "status": "processing",
            "lease_expires_at": {
                "$lte": utc_now()
            },
        },
        {
            "$set": {
                "status": "pending",
                "updated_at": utc_now(),
                "next_attempt_at": utc_now(),
            },
            "$unset": {
                "claim_token": "",
                "claimed_at": "",
                "lease_expires_at": "",
            },
        },
    )

    return result.modified_count


def claim_next_event(db):
    timestamp = utc_now()

    return db.automation_events.find_one_and_update(
        {
            "event_type": "application.created",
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
                "lease_expires_at": timestamp + timedelta(
                    seconds=EVENT_LEASE_SECONDS
                ),
            }
        },
        sort=[("created_at", 1)],
        return_document=ReturnDocument.AFTER,
    )

def process_pending_application_events(
    db,
    batch_size=20,
):
    recovered = recover_expired_events(db)

    summary = {
        "found": 0,
        "processed": 0,
        "skipped": 0,
        "needs_review": 0,
        "deferred": 0,
        "failed": 0,
        "recovered": recovered,
    }

    for _ in range(batch_size):
        event = claim_next_event(db)

        if event is None:
            break

        summary["found"] += 1

        try:
            outcome = process_application_event(
                db,
                event,
            )

            if outcome == "deferred":
                update_event(
                    db,
                    event,
                    "pending",
                    next_attempt_at=utc_now() + timedelta(
                        seconds=RETRY_DELAY_SECONDS
                    ),
                )

            summary[outcome] += 1

        except Exception:
            attempts = event.get("attempts", 0) + 1

            logger.exception(
                "Application event processing failed: %s",
                event["_id"],
            )

            try:
                if attempts >= MAX_ATTEMPTS:
                    update_event(
                        db,
                        event,
                        "needs_review",
                        attempts=attempts,
                        reason="Maximum processing attempts reached",
                    )

                else:
                    update_event(
                        db,
                        event,
                        "pending",
                        attempts=attempts,
                        next_attempt_at=utc_now() + timedelta(
                            seconds=RETRY_DELAY_SECONDS
                        ),
                    )

            except RuntimeError:
                logger.warning(
                    "Event claim lost: %s",
                    event["_id"],
                )

            summary["failed"] += 1

    return summary
