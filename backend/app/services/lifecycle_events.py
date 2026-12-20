
from datetime import datetime, timezone

from bson import ObjectId
from pymongo.errors import DuplicateKeyError

from app.services.application_events import (
    ensure_application_event_indexes,
)


SOURCE_COLLECTIONS = (
    "interviews",
    "interview_actions",
    "hiring_decisions",
)

LIFECYCLE_EVENTS = {
    "interview.scheduled",
    "interview.rescheduled",
    "interview.cancelled",
    "hiring.selected",
    "hiring.rejected",
}


class EventIntegrityError(ValueError):
    pass


def utc_now():
    return datetime.now(timezone.utc)


def require(condition, message):
    if not condition:
        raise EventIntegrityError(message)


def build_event(collection, document):

    require(
        collection in SOURCE_COLLECTIONS,
        "Unsupported event source",
    )

    org_id = document["org_id"]

    require(
        isinstance(org_id, str) and bool(org_id),
        "Invalid organization identity",
    )

    for field in (
        "_id",
        "application_id",
        "job_id",
        "candidate_id",
    ):
        require(
            isinstance(document.get(field), ObjectId),
            f"Invalid source identity: {field}",
        )

    source_id = document["_id"]

    event = {
        "org_id": org_id,
        "application_id": document["application_id"],
        "job_id": document["job_id"],
        "candidate_id": document["candidate_id"],
        "source_collection": collection,
        "source_id": source_id,
        "source": "recruiter_approved_lifecycle_action",
    }

    if collection == "interviews":

        event_type = "interview.scheduled"

        event.update({
            "interview_id": source_id,
            "interview_revision": 1,
            "created_at": document["created_at"],
            "performed_by": document["scheduled_by"],
        })

    elif collection == "interview_actions":

        action = document["action"]

        require(
            action in {"reschedule", "cancel"},
            "Action does not authorize communication",
        )

        event_type = {
            "reschedule": "interview.rescheduled",
            "cancel": "interview.cancelled",
        }[action]

        revision = document["revision"]

        require(
            isinstance(revision, int)
            and revision >= 2
            and document["previous_revision"]
            == revision - 1,
            "Invalid action revision",
        )

        snapshot = document["current_snapshot"]

        require(
            snapshot["_id"] == document["interview_id"]
            and snapshot["revision"] == revision
            and snapshot["org_id"] == org_id,
            "Action snapshot identity mismatch",
        )

        expected_status = (
            "scheduled"
            if action == "reschedule"
            else "cancelled"
        )

        require(
            snapshot["status"] == expected_status,
            "Action snapshot status mismatch",
        )

        event.update({
            "interview_id": document["interview_id"],
            "interview_revision": revision,
            "action_id": source_id,
            "created_at": document["created_at"],
            "performed_by": document["performed_by"],
        })

    else:

        decision = document["decision"]

        require(
            decision in {"selected", "rejected"},
            "Unsupported hiring decision",
        )

        require(
            document.get("source")
            == "recruiter_approved_hiring_decision",
            "Hiring decision lacks recruiter approval",
        )

        event_type = f"hiring.{decision}"

        event.update({
            "hiring_decision_id": source_id,
            "decision": decision,
            "interview_id": document[
                "current_interview_id"
            ],
            "interview_revision": document[
                "current_interview_revision"
            ],
            "created_at": document["decided_at"],
            "performed_by": document["decided_by"],
        })

    require(
        isinstance(event["created_at"], datetime),
        "Invalid event timestamp",
    )

    require(
        isinstance(event["interview_id"], ObjectId),
        "Invalid interview identity",
    )

    require(
        isinstance(event["performed_by"], str)
        and bool(event["performed_by"]),
        "Missing recruiter identity",
    )

    event["event_type"] = event_type

    event["event_key"] = (
        f"{event_type}:{org_id}:{source_id}"
    )

    return event


def classify_event(db, event, session=None):

    identity = {
        "org_id": event["org_id"],
        "job_id": event["job_id"],
        "candidate_id": event["candidate_id"],
    }

    application = db.applications.find_one(
        {
            **identity,
            "_id": event["application_id"],
        },
        session=session,
    )

    if application is None:
        return "needs_review", "Application unavailable"

    interview = db.interviews.find_one(
        {
            **identity,
            "_id": event["interview_id"],
            "application_id": event["application_id"],
        },
        session=session,
    )

    if interview is None:
        return "needs_review", "Interview unavailable"

    original_decision = application.get(
        "recruitment_decision", {}
    )

    if (
        original_decision.get("decision")
        != "shortlisted"
        or not isinstance(
            original_decision.get("_id"),
            ObjectId,
        )
        or original_decision.get("_id")
        != interview.get("shortlisting_decision_id")
    ):
        return (
            "needs_review",
            "Original shortlist approval unavailable",
        )

    event_type = event["event_type"]

    if event_type.startswith("hiring."):

        decision = db.hiring_decisions.find_one(
            {
                **identity,
                "_id": event["hiring_decision_id"],
                "application_id": event["application_id"],
            },
            session=session,
        )

        if (
            decision is None
            or application.get("hiring_decision_id")
            != event["hiring_decision_id"]
            or application["status"] != event["decision"]
            or decision["decision"] != event["decision"]
            or decision.get("shortlisting_decision_id")
            != original_decision["_id"]
            or application.get("current_interview_id")
            != interview["_id"]
            or interview["revision"]
            != event["interview_revision"]
            or interview["status"] != "completed"
        ):
            return (
                "needs_review",
                "Final hiring decision identity mismatch",
            )

        return "pending", None

    revision = interview["revision"]

    if revision > event["interview_revision"]:
        return "superseded", "Newer interview revision exists"

    if revision < event["interview_revision"]:
        return "needs_review", "Invalid interview revision"

    if application["status"] != "interview":
        return "superseded", "Application stage has changed"

    if (
        application.get("current_interview_id")
        != interview["_id"]
    ):
        return "superseded", "Interview is no longer current"

    expected_status = (
        "cancelled"
        if event_type == "interview.cancelled"
        else "scheduled"
    )

    if interview["status"] != expected_status:
        return "needs_review", "Interview status mismatch"

    if event_type != "interview.cancelled":

        if interview["scheduled_at"] <= utc_now():
            return "superseded", "Interview time has passed"

    return "pending", None


def record_lifecycle_event(db, collection, source_id):

    if collection not in SOURCE_COLLECTIONS:
        raise ValueError("Unsupported event source")

    if not isinstance(source_id, ObjectId):
        raise ValueError("Invalid source identity")

    ensure_application_event_indexes(db)

    def transaction(session):

        source_collection = db[collection]

        document = source_collection.find_one(
            {"_id": source_id},
            session=session,
        )

        if document is None:
            raise EventIntegrityError(
                "Event source unavailable"
            )

        event = build_event(collection, document)

        existing = db.automation_events.find_one(
            {"event_key": event["event_key"]},
            session=session,
        )

        if existing is not None:

            require(
                all(
                    existing.get(key) == value
                    for key, value in event.items()
                ),
                "Existing event identity mismatch",
            )

        source_status = document.get(
            "notification_status"
        )

        if source_status == "event_recorded":

            require(
                existing is not None
                and document.get("event_id")
                == existing["_id"],
                "Recorded event reference is invalid",
            )

            return {
                "created": False,
                "event_id": str(existing["_id"]),
                "event_type": existing["event_type"],
                "status": existing["status"],
            }

        require(
            source_status == "pending_event",
            "Source does not authorize event recording",
        )

        if existing is None:

            status, reason = classify_event(
                db,
                event,
                session=session,
            )

            event_document = {
                **event,
                "_id": ObjectId(),
                "status": status,
                "attempts": 0,
                "recorded_at": utc_now(),
            }

            if reason:
                event_document["reason"] = reason

            db.automation_events.insert_one(
                event_document,
                session=session,
            )

            existing = event_document
            created = True

        else:
            created = False

        result = source_collection.update_one(
            {
                "_id": source_id,
                "org_id": event["org_id"],
                "notification_status": "pending_event",
            },
            {
                "$set": {
                    "notification_status": "event_recorded",
                    "event_id": existing["_id"],
                    "event_recorded_at": utc_now(),
                }
            },
            session=session,
        )

        if result.matched_count != 1:
            raise RuntimeError(
                "Event source changed concurrently"
            )

        return {
            "created": created,
            "event_id": str(existing["_id"]),
            "event_type": existing["event_type"],
            "status": existing["status"],
        }

    for attempt in range(3):

        try:

            with db.client.start_session() as session:

                return session.with_transaction(
                    transaction
                )

        except DuplicateKeyError:

            if attempt == 2:
                raise


def recover_pending_lifecycle_events(
    db,
    batch_size=100,
):

    if not 1 <= batch_size <= 500:
        raise ValueError(
            "Batch size must be between 1 and 500"
        )

    summary = {
        "found": 0,
        "created": 0,
        "duplicates_skipped": 0,
        "superseded": 0,
        "needs_review": 0,
    }

    for collection in SOURCE_COLLECTIONS:

        timestamp_field = (
            "decided_at"
            if collection == "hiring_decisions"
            else "created_at"
        )

        documents = list(
            db[collection].find({
                "notification_status": "pending_event",
            })
            .sort(timestamp_field, 1)
            .limit(batch_size)
        )

        summary["found"] += len(documents)

        for document in documents:

            try:

                result = record_lifecycle_event(
                    db,
                    collection,
                    document["_id"],
                )

            except (
                EventIntegrityError,
                KeyError,
                TypeError,
            ) as exc:

                updated = db[collection].update_one(
                    {
                        "_id": document["_id"],
                        "notification_status": "pending_event",
                    },
                    {
                        "$set": {
                            "notification_status": "needs_review",
                            "notification_review_reason": str(exc),
                        }
                    },
                )

                summary["needs_review"] += (
                    updated.modified_count
                )

                continue

            if result["created"]:
                summary["created"] += 1

            else:
                summary["duplicates_skipped"] += 1

            if result["status"] in {
                "superseded",
                "needs_review",
            }:
                summary[result["status"]] += 1

    return summary
