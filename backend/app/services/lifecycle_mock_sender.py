
from datetime import datetime, timezone

from bson import ObjectId

from app.services.delivery_integrity import (
    INTEGRITY_VERSION,
    build_delivery_fingerprint,
    verify_delivery_fingerprint,
)


from app.services.lifecycle_notifications import require

from app.services.lifecycle_delivery import (
    validate_lifecycle_delivery,
)

from app.services.lifecycle_release import (
    RELEASED_STATUS,
)


def now():

    return datetime.now(timezone.utc)



from uuid import uuid4
from pymongo.read_concern import ReadConcern
from pymongo.write_concern import WriteConcern




def capture_historical_dependencies(db, notification):

    identity = {
        field: notification[field]
        for field in (
            "org_id",
            "application_id",
            "candidate_id",
            "job_id",
        )
    }

    event_type = notification["event_type"]

    dependencies = []

    def add_document(collection_name, document):

        require(
            document is not None,
            f"Historical dependency unavailable: {collection_name}",
        )

        dependencies.append((
            collection_name,
            {
                "_id": document["_id"],
                "org_id": identity["org_id"],
            },
            document,
        ))

    if event_type in {
        "interview_rescheduled",
        "interview_cancelled",
    }:

        invitations = list(
            db.notification_queue.find({
                **identity,
                "interview_id": notification["interview_id"],
                "interview_revision": {
                    "$lt": notification["interview_revision"],
                },
                "event_type": {
                    "$in": [
                        "interview_scheduled",
                        "interview_rescheduled",
                    ],
                },
                "status": "sent_mock",
            }).sort("interview_revision", -1).limit(2)
        )

        require(
            bool(invitations),
            "Historical invitation unavailable",
        )

        for invitation in invitations:

            add_document(
                "notification_queue",
                invitation,
            )

            event = db.automation_events.find_one({
                **identity,
                "_id": invitation.get("lifecycle_event_id"),
            })

            add_document(
                "automation_events",
                event,
            )

            collection = event.get("source_collection")

            require(
                collection in {
                    "interviews",
                    "interview_actions",
                },
                "Invalid historical source collection",
            )

            historical_source = db[collection].find_one({
                "_id": event.get("source_id"),
                "org_id": identity["org_id"],
            })

            add_document(
                collection,
                historical_source,
            )

    elif event_type in {
        "hiring_selected",
        "hiring_rejected",
    }:

        interviews = list(
            db.interviews.find(identity).limit(21)
        )

        evaluations = list(
            db.interview_evaluations.find(identity).limit(21)
        )

        require(
            1 <= len(interviews) <= 20,
            "Invalid historical interview count",
        )

        require(
            len(evaluations) == len(interviews),
            "Invalid historical evaluation count",
        )

        for interview in interviews:

            add_document(
                "interviews",
                interview,
            )

        for evaluation in evaluations:

            add_document(
                "interview_evaluations",
                evaluation,
            )

    return dependencies


def capture_delivery_dependencies(db, notification):

    org_id = notification["org_id"]

    dependencies = [
        (
            "candidates",
            {
                "_id": notification["candidate_id"],
                "org_id": org_id,
            },
        ),
        (
            "applications",
            {
                "_id": notification["application_id"],
                "org_id": org_id,
            },
        ),
        (
            "interviews",
            {
                "_id": notification["interview_id"],
                "org_id": org_id,
            },
        ),
        (
            "jobs",
            {
                "_id": notification["job_id"],
                "org_id": org_id,
            },
        ),
        (
            "organizations",
            {
                "_id": ObjectId(org_id),
            },
        ),
        (
            "workflows",
            {
                "_id": notification["workflow_id"],
                "org_id": org_id,
            },
        ),
        (
            "email_templates",
            {
                "_id": notification["template_id"],
                "org_id": org_id,
            },
        ),
        (
            "automation_events",
            {
                "_id": notification["lifecycle_event_id"],
                "org_id": org_id,
            },
        ),
    ]

    source_collection = notification["source_collection"]

    require(
        source_collection in {
            "interviews",
            "interview_actions",
            "hiring_decisions",
        },
        "Unsupported delivery dependency",
    )

    dependencies.append((
        source_collection,
        {
            "_id": notification["source_id"],
            "org_id": org_id,
        },
    ))

    snapshots = {}

    for collection_name, identity in dependencies:

        key = (collection_name, identity["_id"])

        if key in snapshots:
            continue

        document = db[collection_name].find_one(identity)

        require(
            document is not None,
            f"Delivery dependency unavailable: {collection_name}",
        )

        snapshots[key] = (
            collection_name,
            identity,
            document,
        )

    for collection_name, identity, document in (
        capture_historical_dependencies(db, notification)
    ):

        key = (collection_name, identity["_id"])

        if key in snapshots:

            require(
                snapshots[key][2] == document,
                "Historical dependency changed during capture",
            )

        else:

            snapshots[key] = (
                collection_name,
                identity,
                document,
            )

    return sorted(
        snapshots.values(),
        key=lambda item: (
            item[0],
            str(item[1]["_id"]),
        ),
    )


def commit_protected_mock_delivery(
    db,
    identity,
    notification,
    dependencies,
):

    require(
        db.name.startswith("recruitmentos_test_"),
        "Atomic mock delivery restricted to test databases",
    )

    fence_field = "_mock_delivery_transaction_fence"

    def transaction(session):

        current = db.notification_queue.find_one(
            identity,
            session=session,
        )

        if (
            current is not None
            and current.get("status") == "sent_mock"
            and current.get("delivery_provider") == "mock"
            and current.get("authorization_mode") == "mock_only"
        ):
            verify_delivery_fingerprint(current)

            return False

        require(
            current == notification,
            "Notification changed before atomic delivery",
        )

        fence_token = uuid4().hex

        for collection_name, source_identity, snapshot in dependencies:

            collection = db[collection_name]

            require(
                fence_field not in snapshot,
                "Unexpected delivery fence metadata",
            )

            result = collection.update_one(
                {
                    **source_identity,
                    "$expr": {
                        "$eq": [
                            "$$ROOT",
                            {"$literal": snapshot},
                        ],
                    },
                },
                {
                    "$set": {
                        fence_field: fence_token,
                    },
                },
                session=session,
            )

            require(
                result.modified_count == 1,
                f"Delivery dependency changed: {collection_name}",
            )

        timestamp = now()

        delivery_fields = {
            "status": "sent_mock",
            "mock_sent_at": timestamp,
            "delivery_provider": "mock",
            "updated_at": timestamp,
        }

        completed = {
            **notification,
            **delivery_fields,
        }

        delivery_fields["integrity_version"] = (
            INTEGRITY_VERSION
        )

        delivery_fields["delivery_fingerprint"] = (
            build_delivery_fingerprint(completed)
        )

        result = db.notification_queue.update_one(
            {
                **identity,
                "status": RELEASED_STATUS,
                "$expr": {
                    "$eq": [
                        "$$ROOT",
                        {"$literal": notification},
                    ],
                },
            },
            {
                "$set": delivery_fields,
            },
            session=session,
        )

        require(
            result.modified_count == 1,
            "Notification changed during atomic delivery",
        )

        for collection_name, source_identity, _ in dependencies:

            result = db[collection_name].update_one(
                {
                    **source_identity,
                    fence_field: fence_token,
                },
                {
                    "$unset": {
                        fence_field: "",
                    },
                },
                session=session,
            )

            require(
                result.modified_count == 1,
                "Delivery fence cleanup failed",
            )

        return True

    with db.client.start_session() as session:

        return session.with_transaction(
            transaction,
            read_concern=ReadConcern("snapshot"),
            write_concern=WriteConcern("majority"),
        )


def process_lifecycle_mock_notification(
    db,
    org_id,
    workflow_id,
    notification_id,
):

    require(
        db.name.startswith("recruitmentos_test_"),
        "Mock delivery restricted to test databases",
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

    identity = {
        "_id": notification_id,
        "org_id": org_id,
        "workflow_id": workflow_id,
    }

    notification = db.notification_queue.find_one(
        identity
    )

    require(
        notification is not None,
        "Notification unavailable",
    )

    if notification.get("status") == "sent_mock":

        verify_delivery_fingerprint(notification)


        require(
            notification.get("delivery_provider") == "mock"
            and notification.get("authorization_mode")
            == "mock_only"
            and isinstance(
                notification.get("mock_sent_at"),
                datetime,
            ),
            "Invalid previous mock delivery evidence",
        )

        return {
            "notification_id": str(notification_id),
            "status": "sent_mock",
            "processed": False,
            "email_sent": False,
        }

    require(
        notification.get("status") == RELEASED_STATUS,
        "Notification has not been authorized",
    )

    require(
        notification.get("authorization_mode")
        == "mock_only",
        "Invalid authorization mode",
    )

    require(
        notification.get("authorization_version") == 1,
        "Unsupported authorization version",
    )

    authorized_at = notification.get("authorized_at")

    require(
        isinstance(authorized_at, datetime)
        and authorized_at.tzinfo is not None
        and authorized_at <= now(),
        "Invalid authorization timestamp",
    )

    require(
        notification.get("sent_at") is None
        and notification.get("mock_sent_at") is None
        and notification.get("delivery_provider") is None,
        "Unexpected delivery metadata",
    )

    dependencies = capture_delivery_dependencies(
        db, notification
    )

    validation = validate_lifecycle_delivery(
        db,
        org_id,
        workflow_id,
        notification_id,
        allow_authorized=True,
    )

    require(
        validation.get("validation_passed") is True,
        "Fresh delivery validation failed",
    )

    require(
        validation.get("delivery_mode") == "mock_only",
        "Invalid delivery mode",
    )

    require(
        validation.get("notification_id")
        == str(notification_id),
        "Validated notification identity mismatch",
    )

    require(
        db.notification_queue.find_one(identity)
        == notification,
        "Notification changed during validation",
    )

    processed = commit_protected_mock_delivery(
        db,
        identity,
        notification,
        dependencies,
    )

    return {
        "notification_id": str(notification_id),
        "status": "sent_mock",
        "processed": processed,
        "delivery_provider": "mock",
        "email_sent": False,
    }
