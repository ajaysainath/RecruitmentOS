
from datetime import datetime, timezone

from bson import ObjectId

from app.services.lifecycle_notifications import require

from app.services.lifecycle_delivery import (
    validate_lifecycle_delivery,
)

from app.services.lifecycle_notification_queue import (
    HELD_STATUS,
)


RELEASED_STATUS = "authorized_mock"


def release_lifecycle_notification(
    db,
    org_id,
    workflow_id,
    notification_id,
):

    require(
        db.name.startswith("recruitmentos_test_"),
        "Lifecycle release restricted to test databases",
    )

    require(
        isinstance(org_id, str)
        and ObjectId.is_valid(org_id),
        "Invalid organization identity",
    )

    require(
        isinstance(workflow_id, ObjectId),
        "Invalid workflow identity",
    )

    require(
        isinstance(notification_id, ObjectId),
        "Invalid notification identity",
    )

    identity = {
        "_id": notification_id,
        "org_id": org_id,
        "workflow_id": workflow_id,
    }

    notification = db.notification_queue.find_one(
        identity
    )

    require(
        notification is not None,
        "Notification unavailable",
    )

    require(
        notification.get("status") == HELD_STATUS,
        "Notification is not eligible for release",
    )

    require(
        notification.get("authorized_at") is None
        and notification.get("authorization_mode") is None,
        "Unexpected authorization metadata",
    )

    validation = validate_lifecycle_delivery(
        db,
        org_id,
        workflow_id,
        notification_id,
    )

    require(
        validation.get("validation_passed") is True,
        "Delivery validation unsuccessful",
    )

    require(
        validation.get("delivery_mode") == "mock_only",
        "Unsupported delivery mode",
    )

    require(
        validation.get("notification_id")
        == str(notification_id),
        "Validated notification identity mismatch",
    )

    latest = db.notification_queue.find_one(
        identity
    )

    require(
        latest == notification,
        "Notification changed before release",
    )

    timestamp = datetime.now(timezone.utc)

    # Match the complete original document to prevent
    # concurrent modifications from being overwritten.

    result = db.notification_queue.update_one(
        {
            **identity,
            "status": HELD_STATUS,
            "$expr": {
                "$eq": [
                    "$$ROOT",
                    {"$literal": notification},
                ],
            },
        },
        {
            "$set": {
                "status": RELEASED_STATUS,
                "authorized_at": timestamp,
                "authorization_mode": "mock_only",
                "authorization_version": 1,
                "updated_at": timestamp,
            },
        },
    )

    require(
        result.modified_count == 1,
        "Notification changed concurrently",
    )

    return {
        "notification_id": str(notification_id),
        "lifecycle_event_id": validation[
            "lifecycle_event_id"
        ],
        "event_type": validation["event_type"],
        "status": RELEASED_STATUS,
        "released": True,
        "delivery_mode": "mock_only",
        "email_sent": False,
    }
