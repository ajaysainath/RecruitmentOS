
from datetime import datetime, timezone

from bson import ObjectId
from pymongo.errors import DuplicateKeyError

from app.services.lifecycle_notifications import (
    EVENT_TEMPLATE_MAP,
    require,
    validate_lifecycle_source,
    render_lifecycle_message,
)

from app.services.notification_identity import (
    LEGACY_INDEX,
    LEGACY_PARTIAL_INDEX,
    LIFECYCLE_INDEX,
)


HELD_STATUS = "awaiting_lifecycle_delivery"


def prepare_lifecycle_notification(
    db,
    event_id,
    *,
    verify_only=False,
):

    # Production integration remains disabled.
    require(
        db.name.startswith("recruitmentos_test_"),
        "Lifecycle preparation restricted to test databases",
    )

    require(
        isinstance(event_id, ObjectId),
        "Invalid lifecycle event ID",
    )

    indexes = db.notification_queue.index_information()

    require(
        LEGACY_INDEX not in indexes,
        "Restrictive legacy index is still active",
    )

    require(
        indexes.get(
            LEGACY_PARTIAL_INDEX, {}
        ).get("unique") is True,
        "Legacy notification protection unavailable",
    )

    require(
        indexes.get(
            LIFECYCLE_INDEX, {}
        ).get("unique") is True,
        "Lifecycle notification protection unavailable",
    )

    event = db.automation_events.find_one({
        "_id": event_id,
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
        event.get("status") in {
            "pending",
            "processing",
            "processed",
        },
        "Lifecycle event is not eligible for preparation",
    )

    validate_lifecycle_source(db, event)

    org_id = event["org_id"]

    require(
        ObjectId.is_valid(org_id),
        "Invalid organization identity",
    )

    template_type = EVENT_TEMPLATE_MAP[
        event["event_type"]
    ]

    workflows = list(
        db.workflows.find({
            "org_id": org_id,
            "job_id": event["job_id"],
            "status": "active",
        }).limit(2)
    )

    require(
        len(workflows) == 1,
        "Exactly one active workflow is required",
    )

    workflow = workflows[0]

    activated_at = workflow.get("activated_at")

    require(
        isinstance(activated_at, datetime)
        and activated_at.tzinfo is not None,
        "Workflow activation timestamp unavailable",
    )

    require(
        event["created_at"] > activated_at,
        "Event predates workflow activation",
    )

    rules = [
        rule
        for rule in workflow.get("rules", [])
        if rule.get("event") == template_type
    ]

    require(
        len(rules) == 1,
        "Exactly one matching workflow rule is required",
    )

    template_id = rules[0].get("template_id")

    require(
        ObjectId.is_valid(template_id),
        "Invalid template identity",
    )

    template = db.email_templates.find_one({
        "_id": ObjectId(template_id),
        "org_id": org_id,
        "template_type": template_type,
        "is_active": True,
    })

    require(
        template is not None,
        "Active email template unavailable",
    )

    candidate = db.candidates.find_one({
        "_id": event["candidate_id"],
        "org_id": org_id,
    })

    require(
        candidate is not None,
        "Candidate unavailable",
    )

    job = db.jobs.find_one({
        "_id": event["job_id"],
        "org_id": org_id,
    })

    require(
        job is not None,
        "Job unavailable",
    )

    organization = db.organizations.find_one({
        "_id": ObjectId(org_id),
    })

    require(
        organization is not None,
        "Organization unavailable",
    )

    interview = None

    if event["event_type"].startswith("interview."):

        interview = db.interviews.find_one({
            "_id": event["interview_id"],
            "org_id": org_id,
            "application_id": event["application_id"],
            "candidate_id": event["candidate_id"],
            "job_id": event["job_id"],
            "revision": event["interview_revision"],
        })

        require(
            interview is not None,
            "Current interview revision unavailable",
        )

    message = render_lifecycle_message(
        event_type=event["event_type"],
        template=template,
        candidate=candidate,
        job=job,
        organization=organization,
        interview=interview,
    )

    identity = {
        "org_id": org_id,
        "lifecycle_event_id": event_id,
    }

    immutable_fields = {
        **identity,
        "workflow_id": workflow["_id"],
        "application_id": event["application_id"],
        "candidate_id": event["candidate_id"],
        "job_id": event["job_id"],
        "template_id": template["_id"],
        "source_collection": event["source_collection"],
        "source_id": event["source_id"],
        "interview_id": event["interview_id"],
        "interview_revision": event["interview_revision"],
        "workflow_activated_at": activated_at,
        **message,
    }

    timestamp = datetime.now(timezone.utc)

    document = {
        **immutable_fields,
        "status": HELD_STATUS,
        "created_at": timestamp,
        "updated_at": timestamp,
        "sent_at": None,
    }

    # Revalidate immediately before queue insertion.
    latest = db.automation_events.find_one({
        "_id": event_id,
        "org_id": org_id,
    })

    require(
        latest == event,
        "Lifecycle event changed during preparation",
    )

    validate_lifecycle_source(db, latest)

    if verify_only:

        created = False

    else:

        try:

            result = db.notification_queue.update_one(
                identity,
                {"$setOnInsert": document},
                upsert=True,
            )

            created = result.upserted_id is not None

        except DuplicateKeyError:

            created = False

    stored = db.notification_queue.find_one(identity)

    require(
        stored is not None,
        "Notification record unavailable",
    )

    require(
        all(
            stored.get(key) == value
            for key, value in immutable_fields.items()
        ),
        "Existing notification identity or content mismatch",
    )

    require(
        (stored.get("status") == HELD_STATUS or (verify_only and stored.get("status") == "authorized_mock")),
        "Existing notification is not in the expected held state",
    )

    return {
        "notification_id": str(stored["_id"]),
        "lifecycle_event_id": str(event_id),
        "event_type": stored["event_type"],
        "status": stored["status"],
        "created": created,
    }
