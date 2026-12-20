
from datetime import datetime

from bson import ObjectId

from app.services.delivery_integrity import (
    verify_delivery_fingerprint,
)


from app.services.lifecycle_notifications import require
from app.services.lifecycle_events import build_event


INVITATION_TYPES = {
    "interview_scheduled": "interview.scheduled",
    "interview_rescheduled": "interview.rescheduled",
}


def validate_interview_delivery_history(db, event):

    require(
        db.name.startswith("recruitmentos_test_"),
        "Historical validation restricted to test databases",
    )

    require(
        event.get("event_type") in {
            "interview.rescheduled",
            "interview.cancelled",
        },
        "Unsupported historical validation event",
    )

    identity = {
        field: event[field]
        for field in (
            "org_id",
            "application_id",
            "candidate_id",
            "job_id",
            "interview_id",
        )
    }

    revision = event["interview_revision"]

    require(
        type(revision) is int and revision >= 2,
        "Invalid interview revision",
    )

    invitations = list(
        db.notification_queue.find({
            **identity,
            "event_type": {
                "$in": list(INVITATION_TYPES),
            },
            "interview_revision": {"$lt": revision},
            "status": "sent_mock",
        }).sort("interview_revision", -1).limit(2)
    )

    require(
        bool(invitations),
        "Previous invitation delivery unavailable",
    )

    invitation = invitations[0]

    verify_delivery_fingerprint(invitation)


    if len(invitations) > 1:

        require(
            invitation["interview_revision"]
            != invitations[1]["interview_revision"],
            "Conflicting historical invitations",
        )

    require(
        invitation.get("delivery_provider") == "mock",
        "Invalid historical delivery provider",
    )

    require(
        invitation.get("authorization_mode") == "mock_only"
        and invitation.get("authorization_version") == 1,
        "Historical authorization unavailable",
    )

    require(
        "sent_at" in invitation
        and invitation["sent_at"] is None,
        "Unexpected real delivery evidence",
    )

    authorized_at = invitation.get("authorized_at")
    delivered_at = invitation.get("mock_sent_at")

    require(
        all(
            isinstance(value, datetime)
            and value.tzinfo is not None
            for value in (
                authorized_at,
                delivered_at,
                event.get("created_at"),
            )
        ),
        "Historical delivery timestamps unavailable",
    )

    require(
        authorized_at <= delivered_at <= event["created_at"],
        "Invalid historical delivery chronology",
    )

    previous_event_id = invitation.get(
        "lifecycle_event_id"
    )

    require(
        isinstance(previous_event_id, ObjectId),
        "Historical event identity unavailable",
    )

    previous_event = db.automation_events.find_one({
        **identity,
        "_id": previous_event_id,
        "status": "processed",
    })

    require(
        previous_event is not None,
        "Processed historical event unavailable",
    )

    require(
        previous_event.get("event_type")
        == INVITATION_TYPES[invitation["event_type"]],
        "Historical event type mismatch",
    )

    require(
        previous_event.get("notification_id")
        == str(invitation["_id"]),
        "Historical notification reference mismatch",
    )

    require(
        previous_event.get("workflow_id")
        == invitation.get("workflow_id"),
        "Historical workflow mismatch",
    )

    require(
        previous_event.get("interview_revision")
        == invitation.get("interview_revision"),
        "Historical revision mismatch",
    )

    collection = previous_event.get("source_collection")

    expected_collection = (
        "interviews"
        if previous_event["event_type"]
        == "interview.scheduled"
        else "interview_actions"
    )

    require(
        collection == expected_collection,
        "Historical source collection mismatch",
    )

    source = db[collection].find_one({
        "_id": previous_event.get("source_id"),
        "org_id": event["org_id"],
    })

    require(
        source is not None,
        "Historical recruiter action unavailable",
    )

    require(
        source.get("notification_status")
        == "event_recorded"
        and source.get("event_id") == previous_event_id,
        "Historical source acknowledgement unavailable",
    )

    try:

        expected = build_event(collection, source)

    except (ValueError, KeyError, TypeError, AttributeError):

        require(False, "Invalid historical recruiter action")

    require(
        all(
            previous_event.get(key) == value
            for key, value in expected.items()
        ),
        "Historical event source mismatch",
    )

    require(
        previous_event["created_at"]
        <= authorized_at,
        "Historical authorization predates event",
    )

    for field in ("source_id", "source_collection"):

        require(
            invitation.get(field)
            == previous_event.get(field),
            "Historical notification source mismatch",
        )

    candidate = db.candidates.find_one({
        "_id": event["candidate_id"],
        "org_id": event["org_id"],
    })

    require(
        candidate is not None
        and bool(candidate.get("email"))
        and candidate["email"]
        == invitation.get("recipient_email"),
        "Historical recipient mismatch",
    )

    for field in ("subject", "body"):

        require(
            isinstance(invitation.get(field), str)
            and bool(invitation[field].strip()),
            "Historical message content unavailable",
        )

    return {
        "validated": True,
        "delivery_mode": "mock_only",
        "previous_notification_id": str(invitation["_id"]),
        "previous_revision": invitation["interview_revision"],
    }
