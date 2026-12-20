
import logging

from datetime import datetime, timezone

from fastapi import HTTPException

from app.services.lifecycle_notifications import (
    require,
    EVENT_TEMPLATE_MAP,
)

from app.services.lifecycle_notification_queue import (
    HELD_STATUS,
)

from app.services.lifecycle_release import (
    RELEASED_STATUS,
    release_lifecycle_notification,
)

from app.services.lifecycle_mock_sender import (
    process_lifecycle_mock_notification,
)


logger = logging.getLogger(__name__)

EVENT_TYPES = list(EVENT_TEMPLATE_MAP.values())


def now():
    return datetime.now(timezone.utc)


def ensure_test_database(db):

    require(
        db.name.startswith("recruitmentos_test_"),
        "Lifecycle worker restricted to test databases",
    )


def validate_batch_size(batch_size):

    require(
        type(batch_size) is int
        and 1 <= batch_size <= 100,
        "Invalid lifecycle notification batch size",
    )


def mark_for_review(db, notification, reason):

    ensure_test_database(db)

    result = db.notification_queue.update_one(
        {
            "_id": notification["_id"],
            "org_id": notification["org_id"],
            "status": notification["status"],
            "$expr": {
                "$eq": [
                    "$$ROOT",
                    {"$literal": notification},
                ],
            },
        },
        {
            "$set": {
                "status": "needs_review",
                "review_reason": reason,
                "updated_at": now(),
            },
        },
    )

    return result.modified_count


def release_held_lifecycle_notifications(
    db,
    batch_size=20,
):

    ensure_test_database(db)
    validate_batch_size(batch_size)

    notifications = list(
        db.notification_queue.find({
            "status": HELD_STATUS,
            "event_type": {"$in": EVENT_TYPES},
        })
        .sort([
            ("created_at", 1),
            ("_id", 1),
        ])
        .limit(batch_size)
    )

    summary = {
        "found": len(notifications),
        "released": 0,
        "waiting": 0,
        "needs_review": 0,
        "skipped": 0,
        "failed": 0,
    }

    for notification in notifications:

        try:

            event = db.automation_events.find_one({
                "_id": notification.get(
                    "lifecycle_event_id"
                ),
                "org_id": notification["org_id"],
            })

            if event and event.get("status") in {
                "pending",
                "processing",
            }:

                summary["waiting"] += 1
                continue

            result = release_lifecycle_notification(
                db,
                notification["org_id"],
                notification["workflow_id"],
                notification["_id"],
            )

            if result["released"]:

                summary["released"] += 1

        except HTTPException as exc:

            changed = mark_for_review(
                db,
                notification,
                str(exc.detail),
            )

            if changed:

                summary["needs_review"] += 1

            else:

                summary["skipped"] += 1

        except Exception:

            logger.exception(
                "Lifecycle authorization failed: %s",
                notification["_id"],
            )

            summary["failed"] += 1

    return summary


def process_authorized_lifecycle_notifications(
    db,
    batch_size=20,
):

    ensure_test_database(db)
    validate_batch_size(batch_size)

    notifications = list(
        db.notification_queue.find({
            "status": RELEASED_STATUS,
            "event_type": {"$in": EVENT_TYPES},
        })
        .sort([
            ("authorized_at", 1),
            ("_id", 1),
        ])
        .limit(batch_size)
    )

    summary = {
        "found": len(notifications),
        "processed": 0,
        "skipped": 0,
        "needs_review": 0,
        "failed": 0,
    }

    for notification in notifications:

        try:

            result = (
                process_lifecycle_mock_notification(
                    db,
                    notification["org_id"],
                    notification["workflow_id"],
                    notification["_id"],
                )
            )

            if result["processed"]:

                summary["processed"] += 1

            else:

                summary["skipped"] += 1

        except HTTPException as exc:

            changed = mark_for_review(
                db,
                notification,
                str(exc.detail),
            )

            if changed:

                summary["needs_review"] += 1

            else:

                summary["skipped"] += 1

        except Exception:

            logger.exception(
                "Lifecycle mock delivery failed: %s",
                notification["_id"],
            )

            summary["failed"] += 1

    return summary
