
from datetime import datetime, timezone

from fastapi import HTTPException
from pymongo.errors import DuplicateKeyError

from app.services.email_templates import render_template


def utc_now():
    return datetime.now(timezone.utc)


def ensure_notification_indexes(db):

    from app.services.notification_identity import (
        LEGACY_INDEX,
        LEGACY_PARTIAL_INDEX,
        LIFECYCLE_INDEX,
        LEGACY_KEYS,
        LEGACY_EVENT_TYPES,
    )

    indexes = db.notification_queue.index_information()

    # Preserve existing behavior until an explicit
    # lifecycle index migration has been performed.

    if (
        LEGACY_PARTIAL_INDEX not in indexes
        and LIFECYCLE_INDEX not in indexes
    ):

        db.notification_queue.create_index(
            LEGACY_KEYS,
            unique=True,
            name=LEGACY_INDEX,
        )

        return

    # Never recreate the restrictive legacy index
    # after lifecycle migration.

    if LEGACY_INDEX in indexes:

        raise RuntimeError(
            "Incomplete notification index migration"
        )

    legacy = indexes.get(LEGACY_PARTIAL_INDEX, {})
    lifecycle = indexes.get(LIFECYCLE_INDEX, {})

    expected_legacy_filter = {
        "event_type": {
            "$in": LEGACY_EVENT_TYPES,
        },
    }

    expected_lifecycle_filter = {
        "lifecycle_event_id": {
            "$type": "objectId",
        },
    }

    if (
        legacy.get("unique") is not True
        or legacy.get("key") != LEGACY_KEYS
        or legacy.get("partialFilterExpression")
        != expected_legacy_filter
    ):

        raise RuntimeError(
            "Legacy notification index requires review"
        )

    if (
        lifecycle.get("unique") is not True
        or lifecycle.get("key") != [
            ("org_id", 1),
            ("lifecycle_event_id", 1),
        ]
        or lifecycle.get("partialFilterExpression")
        != expected_lifecycle_filter
    ):

        raise RuntimeError(
            "Lifecycle notification index requires review"
        )


def prepare_application_notifications(db, org_id, workflow):
    if workflow["status"] != "active":
        raise HTTPException(
            status_code=409,
            detail="Workflow must be active",
        )

    activated_at = workflow.get("activated_at")

    if activated_at is None:
        raise HTTPException(
            409,
            "Workflow activation timestamp is missing",
        )

    workflow = db.workflows.find_one({
        "_id": workflow["_id"],
        "org_id": org_id,
        "status": "active",
        "activated_at": activated_at,
    })

    if workflow is None:
        raise HTTPException(
            409,
            "Workflow activation has changed",
        )

    rule = next(
        (
            rule
            for rule in workflow["rules"]
            if rule["event"] == "application_received"
        ),
        None,
    )

    if rule is None:
        raise HTTPException(
            status_code=409,
            detail="Application received rule is not configured",
        )

    active_count = db.workflows.count_documents({
        "org_id": org_id,
        "job_id": workflow["job_id"],
        "status": "active",
    })

    if active_count != 1:
        raise HTTPException(
            status_code=409,
            detail="Expected exactly one active workflow for this job",
        )

    job = db.jobs.find_one({
        "_id": workflow["job_id"],
        "org_id": org_id,
    })

    if job is None:
        raise HTTPException(404, "Job not found")

    template = db.email_templates.find_one({
        "_id": rule["template_id"],
        "org_id": org_id,
        "template_type": "application_received",
    })

    if template is None:
        raise HTTPException(
            409,
            "Configured email template is unavailable",
        )

    query = {
        "org_id": org_id,
        "job_id": workflow["job_id"],
        "created_at": {
            "$gt": activated_at,
        },
    }

    total = db.applications.count_documents(query)

    if total > 1000:
        raise HTTPException(
            409,
            "Maximum 1000 applications supported per run",
        )

    applications = list(db.applications.find(query))

    candidate_ids = [
        application["candidate_id"]
        for application in applications
    ]

    candidates = {
        candidate["_id"]: candidate
        for candidate in db.candidates.find({
            "_id": {"$in": candidate_ids},
            "org_id": org_id,
        })
    }

    # Prevalidate candidates before writing queue records.
    for application in applications:
        candidate = candidates.get(
            application["candidate_id"]
        )

        if candidate is None:
            raise HTTPException(
                409,
                "One or more candidate profiles are missing",
            )

        if not candidate.get("name") or not candidate.get("email"):
            raise HTTPException(
                409,
                "One or more candidates lack name or email",
            )

    ensure_notification_indexes(db)

    created = 0
    duplicates = 0
    notification_ids = []

    for application in applications:
        candidate = candidates[application["candidate_id"]]

        values = {
            "candidate_name": candidate["name"],
            "job_title": job["title"],
            "company_name": "RecruitmentOS Demo",
        }

        subject = render_template(
            template["subject"],
            values,
        )

        body = render_template(
            template["body"],
            values,
        )

        identity = {
            "org_id": org_id,
            "workflow_id": workflow["_id"],
            "application_id": application["_id"],
            "event_type": "application_received",
        }

        document = {
            **identity,
            "job_id": job["_id"],
            "candidate_id": candidate["_id"],
            "template_id": template["_id"],
            "recipient_email": candidate["email"],
            "subject": subject,
            "body": body,
            "status": "prepared",
            "workflow_activated_at": activated_at,
            "created_at": utc_now(),
            "sent_at": None,
        }

        try:
            result = db.notification_queue.update_one(
                identity,
                {"$setOnInsert": document},
                upsert=True,
            )

            if result.upserted_id is not None:
                created += 1
            else:
                duplicates += 1

        except DuplicateKeyError:
            duplicates += 1

        stored = db.notification_queue.find_one(
            identity,
            {"_id": 1},
        )

        if stored is not None:
            notification_ids.append(str(stored["_id"]))

    return {
        "workflow_id": str(workflow["_id"]),
        "total_applications": len(applications),
        "new_notifications": created,
        "duplicates_skipped": duplicates,
        "notification_ids": notification_ids,
    }


def prepare_single_application_notification(
    db,
    org_id,
    workflow,
    application_id,
):
    activated_at = workflow.get("activated_at")

    if activated_at is None:
        raise HTTPException(
            409,
            "Workflow activation timestamp is missing",
        )

    # Reload the workflow and verify its activation period.
    workflow = db.workflows.find_one({
        "_id": workflow["_id"],
        "org_id": org_id,
        "status": "active",
        "activated_at": activated_at,
    })

    if workflow is None:
        raise HTTPException(
            409,
            "Workflow is not active or activation has changed",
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

    rule = next(
        (
            rule
            for rule in workflow["rules"]
            if rule["event"] == "application_received"
        ),
        None,
    )

    if rule is None:
        raise HTTPException(
            409,
            "Application received rule is not configured",
        )

    application = db.applications.find_one({
        "_id": application_id,
        "org_id": org_id,
        "job_id": workflow["job_id"],
    })

    if application is None:
        raise HTTPException(
            404,
            "Application not found",
        )

    # Validate only after retrieving the application.
    if (
        application.get("created_at") is None
        or application["created_at"] <= activated_at
    ):
        raise HTTPException(
            409,
            "Application is outside the authorized activation period",
        )

    candidate = db.candidates.find_one({
        "_id": application["candidate_id"],
        "org_id": org_id,
    })

    if candidate is None:
        raise HTTPException(
            409,
            "Candidate profile is unavailable",
        )

    if not candidate.get("name") or not candidate.get("email"):
        raise HTTPException(
            409,
            "Candidate name or email is missing",
        )

    job = db.jobs.find_one({
        "_id": workflow["job_id"],
        "org_id": org_id,
    })

    if job is None:
        raise HTTPException(404, "Job not found")

    template = db.email_templates.find_one({
        "_id": rule["template_id"],
        "org_id": org_id,
        "template_type": "application_received",
    })

    if template is None:
        raise HTTPException(
            409,
            "Configured email template is unavailable",
        )

    values = {
        "candidate_name": candidate["name"],
        "job_title": job["title"],
        "company_name": "RecruitmentOS Demo",
    }

    identity = {
        "org_id": org_id,
        "workflow_id": workflow["_id"],
        "application_id": application["_id"],
        "event_type": "application_received",
    }

    document = {
        **identity,
        "job_id": job["_id"],
        "candidate_id": candidate["_id"],
        "template_id": template["_id"],
        "recipient_email": candidate["email"],
        "subject": render_template(
            template["subject"],
            values,
        ),
        "body": render_template(
            template["body"],
            values,
        ),
        "status": "prepared",
        "workflow_activated_at": activated_at,
        "created_at": utc_now(),
        "sent_at": None,
    }

    ensure_notification_indexes(db)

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

    if stored is None:
        raise RuntimeError(
            "Notification could not be retrieved"
        )

    return {
        "notification_id": str(stored["_id"]),
        "application_id": str(application["_id"]),
        "created": created,
        "status": stored["status"],
    }
