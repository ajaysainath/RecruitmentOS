
from bson import ObjectId
from fastapi import HTTPException

from app.services.decision_notifications import (
    validate_decision_event,
)

from app.services.email_templates import (
    render_template,
)


DECISION_TYPES = {
    "shortlisted",
    "rejected",
}


def ensure_decision_delivery_indexes(db):

    db.notification_queue.create_index(
        [
            ("org_id", 1),
            ("decision_id", 1),
        ],
        unique=True,
        partialFilterExpression={
            "decision_id": {
                "$type": "objectId"
            }
        },
        name="unique_recruitment_decision_notification",
    )


def validate_decision_delivery(
    db,
    org_id,
    workflow_id,
    notification,
):

    def block(reason):
        raise HTTPException(
            409,
            "Decision delivery requires review: " + reason,
        )

    event_type = notification.get("event_type")

    if event_type not in DECISION_TYPES:
        block("Unsupported notification type")

    if notification.get("org_id") != org_id:
        block("Organization mismatch")

    if notification.get("workflow_id") != workflow_id:
        block("Workflow mismatch")

    decision_id = notification.get("decision_id")

    if not isinstance(decision_id, ObjectId):
        block("Missing decision identity")

    event = db.automation_events.find_one({
        "_id": notification.get("decision_event_id"),
        "org_id": org_id,
        "event_type": f"application.{event_type}",
        "decision_id": decision_id,
        "application_id": notification["application_id"],
        "job_id": notification["job_id"],
        "candidate_id": notification["candidate_id"],
        "status": "processed",
        "workflow_id": workflow_id,
        "notification_id": str(notification["_id"]),
    })

    if event is None:
        block("Processed decision event unavailable")

    try:

        application, candidate, job, decision = (
            validate_decision_event(db, event)
        )

    except HTTPException as exc:
        block(str(exc.detail))

    if (
        notification.get("screening_result_id")
        != decision["screening_result_id"]
        or notification.get("decision_at")
        != decision["decided_at"]
    ):
        block("Decision metadata mismatch")

    workflow = db.workflows.find_one({
        "_id": workflow_id,
        "org_id": org_id,
        "job_id": job["_id"],
        "status": "active",
    })

    if workflow is None:
        block("Active workflow unavailable")

    activated_at = workflow.get("activated_at")

    if (
        activated_at is None
        or notification.get("workflow_activated_at")
        != activated_at
        or decision["decided_at"] <= activated_at
    ):
        block("Invalid workflow activation period")

    active_count = db.workflows.count_documents({
        "org_id": org_id,
        "job_id": job["_id"],
        "status": "active",
    })

    if active_count != 1:
        block("Conflicting active workflows")

    rules = [
        rule
        for rule in workflow["rules"]
        if rule["event"] == event_type
    ]

    if (
        len(rules) != 1
        or rules[0]["template_id"]
        != notification["template_id"]
    ):
        block("Workflow rule has changed")

    template = db.email_templates.find_one({
        "_id": notification["template_id"],
        "org_id": org_id,
        "template_type": event_type,
        "is_active": True,
    })

    if template is None:
        block("Active template unavailable")

    if (
        not candidate.get("email")
        or candidate["email"]
        != notification["recipient_email"]
    ):
        block("Recipient has changed")

    if not ObjectId.is_valid(org_id):
        block("Invalid organization identity")

    organization = db.organizations.find_one({
        "_id": ObjectId(org_id),
    })

    if (
        organization is None
        or not organization.get("name")
    ):
        block("Organization unavailable")

    values = {
        "candidate_name": candidate["name"],
        "job_title": job["title"],
        "company_name": organization["name"],
    }

    expected_subject = render_template(
        template["subject"],
        values,
    )

    expected_body = render_template(
        template["body"],
        values,
    )

    if (
        notification["subject"] != expected_subject
        or notification["body"] != expected_body
    ):
        block("Notification content has changed")

    return workflow
