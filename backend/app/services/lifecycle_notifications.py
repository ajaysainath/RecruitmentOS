
from datetime import datetime, timezone

from fastapi import HTTPException

from app.services.email_templates import render_template

from app.services.lifecycle_template_safety import (
    validate_lifecycle_template_safety,
)


from app.services.lifecycle_events import (
    build_event,
    classify_event,
    SOURCE_COLLECTIONS,
)


EVENT_TEMPLATE_MAP = {
    "interview.scheduled": "interview_scheduled",
    "interview.rescheduled": "interview_rescheduled",
    "interview.cancelled": "interview_cancelled",
    "hiring.selected": "hiring_selected",
    "hiring.rejected": "hiring_rejected",
}


def require(condition, message):

    if not condition:
        raise HTTPException(
            status_code=409,
            detail=(
                "Lifecycle notification requires review: "
                + message
            ),
        )


def build_interview_values(interview):

    scheduled_at = interview["scheduled_at"]

    require(
        isinstance(scheduled_at, datetime)
        and scheduled_at.tzinfo is not None,
        "Interview timezone unavailable",
    )

    scheduled_at = scheduled_at.astimezone(
        timezone.utc
    )

    mode = interview["mode"]

    require(
        mode in {"online", "offline", "telephone"},
        "Invalid interview mode",
    )

    values = {
        "interview_date": scheduled_at.strftime(
            "%d %B %Y"
        ),
        "interview_time": scheduled_at.strftime(
            "%I:%M %p UTC"
        ),
        "interview_duration": (
            f"{interview['duration_minutes']} minutes"
        ),
        "interview_round": interview["round_name"],
        "interview_mode": mode.capitalize(),
        "interviewer_name": interview["interviewer_name"],
        "interview_instructions": (
            interview.get("instructions") or ""
        ),
    }

    if mode == "online":

        require(
            bool(interview.get("meeting_link")),
            "Online meeting link unavailable",
        )

        values["meeting_link"] = interview[
            "meeting_link"
        ]

    elif mode == "offline":

        require(
            bool(interview.get("location")),
            "Interview location unavailable",
        )

        values["interview_location"] = interview[
            "location"
        ]

    return values


def validate_lifecycle_source(db, event):

    collection = event.get("source_collection")

    require(
        collection in SOURCE_COLLECTIONS,
        "Unsupported source collection",
    )

    source = db[collection].find_one({
        "_id": event["source_id"],
        "org_id": event["org_id"],
    })

    require(
        source is not None,
        "Original source unavailable",
    )

    require(
        source.get("notification_status")
        == "event_recorded",
        "Source has not acknowledged event",
    )

    require(
        source.get("event_id") == event["_id"],
        "Source event reference mismatch",
    )

    expected = build_event(collection, source)

    require(
        all(
            event.get(key) == value
            for key, value in expected.items()
        ),
        "Lifecycle event identity mismatch",
    )

    status, reason = classify_event(db, event)

    require(
        status == "pending",
        reason or "Lifecycle event is no longer valid",
    )

    return source


def render_lifecycle_message(
    event_type,
    template,
    candidate,
    job,
    organization,
    interview=None,
):

    require(
        event_type in EVENT_TEMPLATE_MAP,
        "Unsupported lifecycle event",
    )

    template_type = EVENT_TEMPLATE_MAP[event_type]

    require(
        template.get("template_type") == template_type,
        "Template type mismatch",
    )

    require(
        template.get("is_active") is True,
        "Email template is inactive",
    )

    recipient = candidate.get("email")

    require(
        isinstance(recipient, str)
        and bool(recipient.strip())
        and "@" in recipient
        and "\r" not in recipient
        and "\n" not in recipient,
        "Candidate email unavailable",
    )

    values = {
        "candidate_name": candidate.get("name"),
        "job_title": job.get("title"),
        "company_name": organization.get("name"),
    }

    for key, value in values.items():

        require(
            isinstance(value, str)
            and bool(value.strip()),
            f"Missing required value: {key}",
        )

    if event_type.startswith("interview."):

        require(
            interview is not None,
            "Interview details unavailable",
        )

        values.update(
            build_interview_values(interview)
        )

    subject = render_template(
        template["subject"],
        values,
        template_type,
    )

    body = render_template(
        template["body"],
        values,
        template_type,
    )

    require(
        "\r" not in subject
        and "\n" not in subject,
        "Invalid email subject",
    )

    require(
        bool(subject.strip())
        and bool(body.strip()),
        "Rendered email cannot be empty",
    )

    require(
        len(subject) <= 200,
        "Rendered subject exceeds maximum length",
    )

    require(
        len(body) <= 20000,
        "Rendered body exceeds maximum length",
    )


    validate_lifecycle_template_safety(
        event_type,
        template["subject"],
        template["body"],
    )


    validate_lifecycle_template_safety(
        event_type,
        subject,
        body,
    )

    return {
        "event_type": template_type,
        "recipient_email": recipient,
        "subject": subject,
        "body": body,
    }
