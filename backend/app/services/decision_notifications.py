
from datetime import datetime, timezone

from fastapi import HTTPException
from pymongo.errors import DuplicateKeyError

from app.services.email_templates import render_template

from app.services.notification_queue import (
    ensure_notification_indexes,
)

from app.services.screening_runs import fingerprint


DECISION_EVENTS = {
    "application.shortlisted": "shortlisted",
    "application.rejected": "rejected",
}


def utc_now():
    return datetime.now(timezone.utc)


def validate_decision_event(db, event):

    decision_type = DECISION_EVENTS.get(
        event.get("event_type")
    )

    if decision_type is None:
        raise HTTPException(
            409,
            "Unsupported decision event",
        )

    if (
        event.get("source")
        != "recruiter_approved_decision"
        or event.get("decision") != decision_type
    ):
        raise HTTPException(
            409,
            "Recruitment decision is not authorized",
        )

    org_id = event["org_id"]

    application = db.applications.find_one({
        "_id": event["application_id"],
        "org_id": org_id,
        "job_id": event["job_id"],
        "candidate_id": event["candidate_id"],
    })

    if application is None:
        raise HTTPException(
            409,
            "Original application is unavailable",
        )

    decision = application.get(
        "recruitment_decision"
    )

    if (
        not decision
        or decision["_id"] != event["decision_id"]
        or decision["decision"] != decision_type
        or application["status"] != decision_type
        or decision["screening_result_id"]
        != event["screening_result_id"]
        or decision["decided_by"]
        != event["decided_by"]
        or decision["decided_at"]
        != event["created_at"]
        or decision["screening_outcome"]
        != event["screening_outcome"]
        or decision.get("event_id") != event["_id"]
        or decision.get("notification_status")
        != "event_recorded"
    ):
        raise HTTPException(
            409,
            "Recruitment decision requires verification",
        )

    candidate = db.candidates.find_one({
        "_id": application["candidate_id"],
        "org_id": org_id,
    })

    if (
        candidate is None
        or not candidate.get("name")
        or not candidate.get("email")
    ):
        raise HTTPException(
            409,
            "Candidate profile requires verification",
        )

    job = db.jobs.find_one({
        "_id": application["job_id"],
        "org_id": org_id,
    })

    if job is None:
        raise HTTPException(
            409,
            "Original job is unavailable",
        )

    screening = db.screening_results.find_one({
        "_id": decision["screening_result_id"],
        "org_id": org_id,
        "application_id": application["_id"],
        "job_id": job["_id"],
        "candidate_id": candidate["_id"],
    })

    if screening is None:
        raise HTTPException(
            409,
            "Original screening result is unavailable",
        )

    current_fingerprint = fingerprint(
        candidate,
        job["screening_rules"],
    )

    if (
        screening["fingerprint"] != current_fingerprint
        or decision["screening_fingerprint"]
        != current_fingerprint
    ):
        raise HTTPException(
            409,
            "Recruitment decision screening is outdated",
        )

    if (
        screening["outcome"]
        != decision["screening_outcome"]
        or screening["outcome"]
        not in {"eligible", "ineligible"}
        or not screening.get("checks")
        or any(
            check.get("result") not in {"pass", "fail"}
            for check in screening["checks"]
        )
    ):
        raise HTTPException(
            409,
            "Screening information requires review",
        )

    if (
        decision_type == "shortlisted"
        and screening["outcome"] != "eligible"
    ):
        raise HTTPException(
            409,
            "Shortlisting eligibility requires review",
        )

    return application, candidate, job, decision


def prepare_decision_notification(
    db,
    event,
    workflow,
):

    stored_event = db.automation_events.find_one({
        "_id": event["_id"],
        "org_id": event["org_id"],
        "event_type": event["event_type"],
    })

    if stored_event is None:
        raise HTTPException(
            409,
            "Decision event is unavailable",
        )

    event = stored_event

    if event["status"] not in {
        "pending",
        "processing",
        "processed",
    }:
        raise HTTPException(
            409,
            "Decision event is not available",
        )

    application, candidate, job, decision = (
        validate_decision_event(db, event)
    )

    org_id = event["org_id"]
    decision_type = decision["decision"]

    activated_at = workflow.get("activated_at")

    if activated_at is None:
        raise HTTPException(
            409,
            "Workflow activation timestamp is missing",
        )

    workflow = db.workflows.find_one({
        "_id": workflow["_id"],
        "org_id": org_id,
        "job_id": job["_id"],
        "status": "active",
        "activated_at": activated_at,
    })

    if workflow is None:
        raise HTTPException(
            409,
            "Workflow activation has changed",
        )

    active_count = db.workflows.count_documents({
        "org_id": org_id,
        "job_id": job["_id"],
        "status": "active",
    })

    if active_count != 1:
        raise HTTPException(
            409,
            "Conflicting active workflows",
        )

    if decision["decided_at"] <= activated_at:
        raise HTTPException(
            409,
            "Decision predates workflow activation",
        )

    rules = [
        rule
        for rule in workflow["rules"]
        if rule["event"] == decision_type
    ]

    if len(rules) != 1:
        raise HTTPException(
            409,
            "Decision notification rule requires review",
        )

    template = db.email_templates.find_one({
        "_id": rules[0]["template_id"],
        "org_id": org_id,
        "template_type": decision_type,
        "is_active": True,
    })

    if template is None:
        raise HTTPException(
            409,
            "Active decision template is unavailable",
        )

    organization = None

    from bson import ObjectId

    if ObjectId.is_valid(org_id):
        organization = db.organizations.find_one({
            "_id": ObjectId(org_id),
        })

    if (
        organization is None
        or not organization.get("name")
    ):
        raise HTTPException(
            409,
            "Organization name requires verification",
        )

    values = {
        "candidate_name": candidate["name"],
        "job_title": job["title"],
        "company_name": organization["name"],
    }

    identity = {
        "org_id": org_id,
        "workflow_id": workflow["_id"],
        "application_id": application["_id"],
        "event_type": decision_type,
    }

    document = {
        **identity,
        "job_id": job["_id"],
        "candidate_id": candidate["_id"],
        "template_id": template["_id"],
        "decision_id": decision["_id"],
        "decision_event_id": event["_id"],
        "screening_result_id": (
            decision["screening_result_id"]
        ),
        "decision_at": decision["decided_at"],
        "recipient_email": candidate["email"],
        "subject": render_template(
            template["subject"],
            values,
        ),
        "body": render_template(
            template["body"],
            values,
        ),
        "status": "awaiting_decision_delivery",
        "workflow_activated_at": activated_at,
        "created_at": utc_now(),
        "sent_at": None,
    }

    ensure_notification_indexes(db)

    db.notification_queue.create_index(
        [
            ("org_id", 1),
            ("decision_id", 1),
        ],
        unique=True,
        partialFilterExpression={
            "decision_id": {"$type": "objectId"}
        },
        name="unique_recruitment_decision_notification",
    )

    try:
        result = db.notification_queue.update_one(
            identity,
            {"$setOnInsert": document},
            upsert=True,
        )

        created = result.upserted_id is not None

    except DuplicateKeyError:
        created = False

    stored = db.notification_queue.find_one(
        identity
    )

    if stored is None:
        existing = db.notification_queue.find_one({
            "org_id": org_id,
            "decision_id": decision["_id"],
        })

        if existing is not None:
            raise HTTPException(
                409,
                "Decision notification already exists "
                "under another workflow",
            )

        raise RuntimeError(
            "Decision notification could not be retrieved"
        )

    if (
        stored.get("decision_id") != decision["_id"]
        or stored.get("decision_event_id") != event["_id"]
        or stored.get("workflow_activated_at")
        != activated_at
    ):
        raise HTTPException(
            409,
            "Existing notification requires review",
        )

    return {
        "notification_id": str(stored["_id"]),
        "application_id": str(application["_id"]),
        "event_type": decision_type,
        "created": created,
        "status": stored["status"],
    }

