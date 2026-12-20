
from datetime import datetime, timezone, timedelta
from uuid import uuid4

from bson import ObjectId
from fastapi import HTTPException
from pymongo import ReturnDocument

from app.services.decision_delivery import (
    validate_decision_delivery,
)


NOTIFICATION_LEASE_SECONDS = 300


def now():
    return datetime.now(timezone.utc)


def recover_interrupted_notifications(db):
    timestamp = now()

    result = db.notification_queue.update_many(
        {
            "status": "processing_mock",
            "$or": [
                {
                    "lease_expires_at": {
                        "$lte": timestamp,
                    }
                },
                {
                    "lease_expires_at": {
                        "$exists": False,
                    },
                    "processing_started_at": {
                        "$lte": timestamp - timedelta(
                            seconds=NOTIFICATION_LEASE_SECONDS
                        )
                    },
                },
            ],
        },
        {
            "$set": {
                "status": "needs_review",
                "review_reason": "Interrupted mock delivery",
                "updated_at": timestamp,
            },
            "$unset": {
                "processing_started_at": "",
                "claim_token": "",
                "lease_expires_at": "",
            },
        },
    )

    return result.modified_count


def validate_delivery(
    db,
    org_id,
    workflow_id,
    notification,
):
    event_type = notification.get("event_type")

    if event_type in {"shortlisted", "rejected"}:
        return validate_decision_delivery(
            db,
            org_id,
            workflow_id,
            notification,
        )

    if event_type != "application_received":
        raise HTTPException(
            409,
            "Unsupported notification event type",
        )

    workflow = db.workflows.find_one({
        "_id": workflow_id,
        "org_id": org_id,
        "status": "active",
    })

    if workflow is None:
        raise HTTPException(
            409,
            "Workflow must be active for delivery",
        )

    activated_at = workflow.get("activated_at")

    if (
        activated_at is None
        or notification.get("workflow_activated_at")
        != activated_at
    ):
        raise HTTPException(
            409,
            "Notification activation period requires review",
        )

    if notification.get("job_id") != workflow["job_id"]:
        raise HTTPException(
            409,
            "Notification job does not match workflow",
        )

    active_count = db.workflows.count_documents({
        "org_id": org_id,
        "job_id": workflow["job_id"],
        "status": "active",
    })

    if active_count != 1:
        raise HTTPException(
            409,
            "Conflicting active workflows",
        )

    rule_exists = any(
        rule["event"] == notification["event_type"]
        and rule["template_id"] == notification["template_id"]
        for rule in workflow["rules"]
    )

    if not rule_exists:
        raise HTTPException(
            409,
            "Notification no longer matches workflow",
        )

    template = db.email_templates.find_one({
        "_id": notification["template_id"],
        "org_id": org_id,
        "template_type": notification["event_type"],
    })

    if template is None:
        raise HTTPException(
            409,
            "Configured template is unavailable",
        )

    application = db.applications.find_one({
        "_id": notification["application_id"],
        "org_id": org_id,
        "job_id": workflow["job_id"],
        "candidate_id": notification["candidate_id"],
    })

    if application is None:
        raise HTTPException(
            409,
            "Original application is unavailable",
        )

    if (
        application.get("created_at") is None
        or application["created_at"] <= activated_at
    ):
        raise HTTPException(
            409,
            "Application predates workflow activation",
        )

    candidate = db.candidates.find_one({
        "_id": notification["candidate_id"],
        "org_id": org_id,
    })

    if (
        candidate is None
        or not candidate.get("email")
        or candidate["email"] != notification["recipient_email"]
    ):
        raise HTTPException(
            409,
            "Recipient requires verification",
        )

    return workflow


def process_mock_notification(
    db,
    org_id: str,
    workflow_id: ObjectId,
    notification_id: str,
):
    if not ObjectId.is_valid(notification_id):
        raise HTTPException(
            404,
            "Notification not found",
        )

    identity = {
        "_id": ObjectId(notification_id),
        "org_id": org_id,
        "workflow_id": workflow_id,
    }

    notification = db.notification_queue.find_one(identity)

    if notification is None:
        raise HTTPException(
            404,
            "Notification not found",
        )

    if notification["status"] == "sent_mock":
        return {
            "notification_id": notification_id,
            "status": "sent_mock",
            "processed": False,
            "message": "Already mock delivered. Duplicate skipped.",
        }

    if notification["status"] != "prepared":
        raise HTTPException(
            409,
            "Notification is not available for mock delivery",
        )

    validate_delivery(
        db,
        org_id,
        workflow_id,
        notification,
    )

    timestamp = now()
    claim_token = uuid4().hex

    claimed = db.notification_queue.find_one_and_update(
        {
            **identity,
            "status": "prepared",
        },
        {
            "$set": {
                "status": "processing_mock",
                "processing_started_at": timestamp,
                "claim_token": claim_token,
                "lease_expires_at": timestamp + timedelta(
                    seconds=NOTIFICATION_LEASE_SECONDS
                ),
            }
        },
        return_document=ReturnDocument.AFTER,
    )

    if claimed is None:
        raise HTTPException(
            409,
            "Notification was already claimed or processed",
        )

    claim_filter = {
        **identity,
        "status": "processing_mock",
        "claim_token": claim_token,
    }

    try:
        validate_delivery(
            db,
            org_id,
            workflow_id,
            claimed,
        )

    except HTTPException as exc:
        db.notification_queue.update_one(
            claim_filter,
            {
                "$set": {
                    "status": "needs_review",
                    "review_reason": str(exc.detail),
                    "updated_at": now(),
                },
                "$unset": {
                    "claim_token": "",
                    "processing_started_at": "",
                    "lease_expires_at": "",
                },
            },
        )
        raise

    # Mock delivery only.
    # No external provider or real email.

    result = db.notification_queue.update_one(
        {
            **claim_filter,
            "lease_expires_at": {"$gt": now()},
        },
        {
            "$set": {
                "status": "sent_mock",
                "mock_sent_at": now(),
                "delivery_provider": "mock",
                "updated_at": now(),
            },
            "$unset": {
                "claim_token": "",
                "processing_started_at": "",
                "lease_expires_at": "",
            },
        },
    )

    if result.modified_count != 1:
        raise HTTPException(
            409,
            "Mock delivery claim expired or changed",
        )

    return {
        "notification_id": notification_id,
        "status": "sent_mock",
        "processed": True,
        "provider": "mock",
        "recipient_email": claimed["recipient_email"],
        "subject": claimed["subject"],
        "message": "Mock delivery completed. No real email was sent.",
    }
