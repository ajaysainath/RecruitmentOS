
from datetime import datetime

from bson import ObjectId

from app.services.lifecycle_notifications import (
    require,
    validate_lifecycle_source,
)


def validate_cancellation_delivery(db, event):

    require(
        db.name.startswith("recruitmentos_test_"),
        "Cancellation validation restricted to test databases",
    )

    require(
        event.get("event_type") == "interview.cancelled",
        "Unsupported cancellation event",
    )

    require(
        event.get("source_collection") == "interview_actions",
        "Invalid cancellation source",
    )

    require(
        isinstance(event.get("_id"), ObjectId),
        "Invalid cancellation event identity",
    )

    persisted = db.automation_events.find_one({
        "_id": event["_id"],
        "org_id": event["org_id"],
    })

    require(
        persisted == event,
        "Cancellation event identity mismatch",
    )

    action = validate_lifecycle_source(db, event)

    require(
        action.get("action") == "cancel",
        "Cancellation approval unavailable",
    )

    identity = {
        "org_id": event["org_id"],
        "application_id": event["application_id"],
        "candidate_id": event["candidate_id"],
        "job_id": event["job_id"],
        "interview_id": event["interview_id"],
    }

    revision = event["interview_revision"]

    require(
        type(revision) is int and revision >= 2,
        "Invalid cancellation revision",
    )

    previous = action.get("previous_snapshot")
    current = action.get("current_snapshot")

    require(
        isinstance(previous, dict)
        and isinstance(current, dict),
        "Cancellation snapshots unavailable",
    )

    for snapshot in (previous, current):

        require(
            snapshot.get("_id") == event["interview_id"],
            "Cancellation snapshot interview mismatch",
        )

        for field in (
            "org_id",
            "application_id",
            "candidate_id",
            "job_id",
        ):

            require(
                snapshot.get(field) == event[field],
                f"Cancellation snapshot mismatch: {field}",
            )

    require(
        previous.get("revision") == revision - 1
        and current.get("revision") == revision,
        "Cancellation snapshot revision mismatch",
    )

    require(
        previous.get("status") == "scheduled"
        and current.get("status") == "cancelled",
        "Invalid cancellation state transition",
    )

    interview = db.interviews.find_one({
        "_id": event["interview_id"],
        "org_id": event["org_id"],
        "application_id": event["application_id"],
        "candidate_id": event["candidate_id"],
        "job_id": event["job_id"],
        "revision": revision,
        "status": "cancelled",
    })

    require(
        interview is not None,
        "Current cancelled interview unavailable",
    )

    for field in (
        "scheduled_at",
        "duration_minutes",
        "round_name",
        "round_number",
        "mode",
        "interviewer_name",
        "meeting_link",
        "location",
        "instructions",
    ):

        require(
            previous.get(field)
            == current.get(field)
            == interview.get(field),
            f"Cancellation schedule mismatch: {field}",
        )

    candidate = db.candidates.find_one({
        "_id": event["candidate_id"],
        "org_id": event["org_id"],
    })

    require(
        candidate is not None,
        "Candidate unavailable",
    )

    recipient = candidate.get("email")

    require(
        isinstance(recipient, str)
        and bool(recipient.strip()),
        "Candidate recipient unavailable",
    )

    # Find previously completed mock invitations.
    # Pending, held and prepared records do not qualify.

    invitations = list(
        db.notification_queue.find({
            **identity,
            "event_type": {
                "$in": [
                    "interview_scheduled",
                    "interview_rescheduled",
                ],
            },
            "interview_revision": {
                "$lt": revision,
            },
            "status": "sent_mock",
            "delivery_provider": "mock",
        }).sort("interview_revision", -1)
    )

    require(
        bool(invitations),
        "No previously completed mock invitation",
    )

    invitation = invitations[0]

    require(
        invitation.get("recipient_email") == recipient,
        "Previous invitation recipient mismatch",
    )

    sent_at = invitation.get("mock_sent_at")

    require(
        isinstance(sent_at, datetime)
        and sent_at.tzinfo is not None
        and sent_at <= event["created_at"],
        "Previous invitation delivery timestamp invalid",
    )

    invitation_event_id = invitation.get(
        "lifecycle_event_id"
    )

    require(
        isinstance(invitation_event_id, ObjectId),
        "Previous invitation event unavailable",
    )

    invitation_event = db.automation_events.find_one({
        **identity,
        "_id": invitation_event_id,
        "status": "processed",
    })

    require(
        invitation_event is not None,
        "Previous invitation event not processed",
    )

    expected_type = {
        "interview_scheduled": "interview.scheduled",
        "interview_rescheduled": "interview.rescheduled",
    }[invitation["event_type"]]

    require(
        invitation_event.get("event_type")
        == expected_type,
        "Previous invitation event type mismatch",
    )

    require(
        invitation_event.get("notification_id")
        == str(invitation["_id"]),
        "Previous invitation notification reference mismatch",
    )

    require(
        invitation_event.get("workflow_id")
        == invitation.get("workflow_id"),
        "Previous invitation workflow mismatch",
    )

    require(
        invitation_event.get("interview_revision")
        == invitation.get("interview_revision"),
        "Previous invitation revision mismatch",
    )

    require(
        isinstance(
            invitation_event.get("created_at"),
            datetime,
        )
        and invitation_event["created_at"] <= sent_at,
        "Previous invitation chronology invalid",
    )

    return {
        "validated": True,
        "delivery_mode": "mock_only",
        "previous_notification_id": str(
            invitation["_id"]
        ),
        "previous_interview_revision": invitation[
            "interview_revision"
        ],
        "cancellation_revision": revision,
    }
