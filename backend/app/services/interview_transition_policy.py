
from bson import ObjectId

from app.services.lifecycle_notifications import (
    require,
    validate_lifecycle_source,
)

from app.services.interview_delivery_history import (
    validate_interview_delivery_history,
)


SCHEDULE_FIELDS = (
    "scheduled_at",
    "duration_minutes",
    "round_name",
    "round_number",
    "round_type",
    "mode",
    "interviewer_name",
    "meeting_link",
    "location",
    "instructions",
)


def validate_interview_transition(db, event):

    require(
        db.name.startswith("recruitmentos_test_"),
        "Transition validation restricted to test databases",
    )

    event_type = event.get("event_type")

    require(
        event_type in {
            "interview.rescheduled",
            "interview.cancelled",
        },
        "Unsupported interview transition",
    )

    require(
        event.get("source_collection")
        == "interview_actions",
        "Invalid transition source",
    )

    action = validate_lifecycle_source(db, event)

    expected_action = (
        "reschedule"
        if event_type == "interview.rescheduled"
        else "cancel"
    )

    require(
        action.get("action") == expected_action,
        "Interview action mismatch",
    )

    previous = action.get("previous_snapshot")
    current = action.get("current_snapshot")

    require(
        isinstance(previous, dict)
        and isinstance(current, dict),
        "Interview transition snapshots unavailable",
    )

    revision = event["interview_revision"]

    require(
        type(revision) is int and revision >= 2,
        "Invalid interview transition revision",
    )

    for snapshot in (previous, current):

        require(
            snapshot.get("_id")
            == event["interview_id"],
            "Snapshot interview identity mismatch",
        )

        for field in (
            "org_id",
            "application_id",
            "candidate_id",
            "job_id",
        ):

            require(
                snapshot.get(field) == event[field],
                f"Snapshot identity mismatch: {field}",
            )

    require(
        previous.get("revision") == revision - 1
        and current.get("revision") == revision,
        "Snapshot revision mismatch",
    )

    interview = db.interviews.find_one({
        "_id": event["interview_id"],
        "org_id": event["org_id"],
        "application_id": event["application_id"],
        "candidate_id": event["candidate_id"],
        "job_id": event["job_id"],
        "revision": revision,
    })

    require(
        interview is not None,
        "Current interview unavailable",
    )

    expected_status = (
        "scheduled"
        if expected_action == "reschedule"
        else "cancelled"
    )

    require(
        current.get("status")
        == interview.get("status")
        == expected_status,
        "Current interview status mismatch",
    )

    for field in SCHEDULE_FIELDS:

        require(
            current.get(field) == interview.get(field),
            f"Current schedule mismatch: {field}",
        )

    for field in (
        "round_number",
        "round_name",
        "round_type",
        "shortlisting_decision_id",
    ):

        require(
            previous.get(field)
            == current.get(field)
            == interview.get(field),
            f"Interview round identity changed: {field}",
        )

    require(
        isinstance(
            interview.get("shortlisting_decision_id"),
            ObjectId,
        ),
        "Original shortlist approval unavailable",
    )

    if expected_action == "cancel":

        require(
            previous.get("status") == "scheduled",
            "Invalid cancellation transition",
        )

        for field in SCHEDULE_FIELDS:

            require(
                previous.get(field) == current.get(field),
                f"Cancellation modified schedule: {field}",
            )

    else:

        require(
            previous.get("status") == "scheduled",
            "Rescheduling requires an active invitation",
        )

    history = validate_interview_delivery_history(
        db,
        event,
    )

    require(
        history["validated"] is True,
        "Previous invitation validation failed",
    )

    require(
        history["previous_revision"] == revision - 1,
        "Immediately preceding invitation not delivered",
    )

    return {
        "validated": True,
        "event_type": event_type,
        "interview_revision": revision,
        "previous_notification_id": (
            history["previous_notification_id"]
        ),
        "delivery_mode": "mock_only",
    }
