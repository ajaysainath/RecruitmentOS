
from bson import ObjectId

from app.services.lifecycle_notifications import (
    EVENT_TEMPLATE_MAP,
    require,
)

from app.services.lifecycle_notification_queue import (
    prepare_lifecycle_notification,
    HELD_STATUS,
)


def validate_lifecycle_delivery(
    db,
    org_id,
    workflow_id,
    notification_id,
    *, allow_authorized=False,
):

    require(
        db.name.startswith("recruitmentos_test_"),
        "Delivery validation restricted to test databases",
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

    notification = db.notification_queue.find_one({
        "_id": notification_id,
        "org_id": org_id,
        "workflow_id": workflow_id,
    })

    require(
        notification is not None,
        "Notification unavailable",
    )

    require(
        (notification.get("status") == HELD_STATUS or (allow_authorized and notification.get("status") == "authorized_mock")),
        "Notification is not held for authorization",
    )

    require(
        "sent_at" in notification
        and notification["sent_at"] is None,
        "Notification already delivered or invalid",
    )

    require(
        notification.get("delivery_provider") is None
        and notification.get("mock_sent_at") is None,
        "Unexpected delivery metadata",
    )

    event_id = notification.get("lifecycle_event_id")

    require(
        isinstance(event_id, ObjectId),
        "Lifecycle event identity unavailable",
    )

    event = db.automation_events.find_one({
        "_id": event_id,
        "org_id": org_id,
    })

    require(
        event is not None,
        "Lifecycle event unavailable",
    )

    require(
        event.get("event_type") in EVENT_TEMPLATE_MAP,
        "Unsupported lifecycle event",
    )

    require(
        event.get("status") == "processed",
        "Lifecycle event has not completed processing",
    )

    require(
        event.get("workflow_id") == workflow_id,
        "Event workflow reference mismatch",
    )

    require(
        event.get("notification_id")
        == str(notification_id),
        "Event notification reference mismatch",
    )

    require(
        notification.get("event_type")
        == EVENT_TEMPLATE_MAP[event["event_type"]],
        "Notification event type mismatch",
    )

    for field in (
        "application_id",
        "candidate_id",
        "job_id",
        "source_id",
        "source_collection",
        "interview_id",
        "interview_revision",
    ):

        require(
            notification.get(field) == event.get(field),
            f"Notification identity mismatch: {field}",
        )

    # Rebuild and verify the expected message without
    # creating or modifying notification records.

    verified = prepare_lifecycle_notification(
        db,
        event_id,
        verify_only=True,
    )

    require(
        verified["notification_id"]
        == str(notification_id),
        "Notification reference changed",
    )

    require(
        verified["created"] is False,
        "Verification must not create notifications",
    )

    if event["event_type"] in {
        "interview.rescheduled",
        "interview.cancelled",
    }:
        from app.services.interview_transition_policy import (
            validate_interview_transition,
        )

        validate_interview_transition(db, event)

    if event["event_type"] == "interview.cancelled":

        from app.services.cancellation_delivery import (
            validate_cancellation_delivery,
        )

        validate_cancellation_delivery(db, event)

    elif event["event_type"].startswith("hiring."):

        from app.services.hiring_delivery_evidence import (
            validate_hiring_evidence,
        )

        validate_hiring_evidence(db, event)

    latest_notification = db.notification_queue.find_one({
        "_id": notification_id,
        "org_id": org_id,
        "workflow_id": workflow_id,
    })

    require(
        latest_notification == notification,
        "Notification changed during validation",
    )

    latest_event = db.automation_events.find_one({
        "_id": event_id,
        "org_id": org_id,
    })

    require(
        latest_event == event,
        "Lifecycle event changed during validation",
    )

    return {
        "notification_id": str(notification_id),
        "lifecycle_event_id": str(event_id),
        "event_type": notification["event_type"],
        "validation_passed": True,
        "released": False,
        "status": HELD_STATUS,
        "delivery_mode": "mock_only",
    }
