
import logging
from datetime import datetime, timezone

from fastapi import HTTPException

from app.services.mock_email_sender import (
    process_mock_notification,
)


logger = logging.getLogger(__name__)


def now():
    return datetime.now(timezone.utc)


def process_notification_batch(
    db,
    org_id,
    workflow_id,
    batch_size=10,
):
    if not 1 <= batch_size <= 50:
        raise HTTPException(
            422,
            "Batch size must be between 1 and 50",
        )

    workflow = db.workflows.find_one({
        "_id": workflow_id,
        "org_id": org_id,
    })

    if workflow is None:
        raise HTTPException(404, "Workflow not found")

    if workflow["status"] != "active":
        raise HTTPException(
            409,
            "Workflow must be active",
        )

    notifications = list(
        db.notification_queue.find({
            "org_id": org_id,
            "workflow_id": workflow_id,
            "status": "prepared",
        })
        .sort("created_at", 1)
        .limit(batch_size)
    )

    summary = {
        "workflow_id": str(workflow_id),
        "batch_size": batch_size,
        "found": len(notifications),
        "processed": 0,
        "skipped": 0,
        "failed": 0,
        "needs_review": 0,
        "results": [],
    }

    for notification in notifications:
        notification_id = str(notification["_id"])

        identity = {
            "_id": notification["_id"],
            "org_id": org_id,
            "workflow_id": workflow_id,
        }

        try:
            result = process_mock_notification(
                db=db,
                org_id=org_id,
                workflow_id=workflow_id,
                notification_id=notification_id,
            )

            if result["processed"]:
                summary["processed"] += 1
            else:
                summary["skipped"] += 1

            summary["results"].append({
                "notification_id": notification_id,
                "status": result["status"],
                "processed": result["processed"],
            })

        except HTTPException as exc:
            reason = str(exc.detail)

            current_workflow = db.workflows.find_one({
                "_id": workflow_id,
                "org_id": org_id,
            })

            # Stop the batch if the workflow is paused
            # or its activation period has changed.
            if (
                current_workflow is None
                or current_workflow["status"] != "active"
                or current_workflow.get("activated_at")
                != workflow.get("activated_at")
            ):
                summary["skipped"] += 1

                summary["results"].append({
                    "notification_id": notification_id,
                    "status": "blocked",
                    "reason": "Workflow state changed",
                })

                break

            current_notification = (
                db.notification_queue.find_one(identity)
            )

            if current_notification is None:
                summary["failed"] += 1

                summary["results"].append({
                    "notification_id": notification_id,
                    "status": "error",
                    "reason": "Notification unavailable",
                })

                continue

            current_status = current_notification["status"]

            # Another worker may already own or have
            # completed this notification.
            if current_status in (
                "processing_mock",
                "sent_mock",
            ):
                summary["skipped"] += 1

                summary["results"].append({
                    "notification_id": notification_id,
                    "status": current_status,
                    "processed": False,
                })

                continue

            # Only known authorization failures should
            # move prepared notifications to review.
            review_reasons = {
                "Notification activation period requires review",
                "Notification job does not match workflow",
                "Conflicting active workflows",
                "Notification no longer matches workflow",
                "Configured template is unavailable",
                "Original application is unavailable",
                "Application predates workflow activation",
                "Recipient requires verification",
            }

            if (
                current_status == "prepared"
                and (
                    reason in review_reasons
                    or reason.startswith(
                        "Decision delivery requires review:"
                    )
                    or reason == (
                        "Unsupported notification event type"
                    )
                )
            ):
                updated = db.notification_queue.update_one(
                    {
                        **identity,
                        "status": "prepared",
                    },
                    {
                        "$set": {
                            "status": "needs_review",
                            "review_reason": reason,
                            "updated_at": now(),
                        }
                    },
                )

                if updated.modified_count == 1:
                    current_status = "needs_review"
                else:
                    summary["skipped"] += 1
                    continue

            if current_status == "needs_review":
                summary["needs_review"] += 1

                summary["results"].append({
                    "notification_id": notification_id,
                    "status": "needs_review",
                    "reason": reason,
                })

                continue

            summary["failed"] += 1

            summary["results"].append({
                "notification_id": notification_id,
                "status": "blocked",
                "reason": reason,
            })

            # Unknown failures require investigation.
            break

        except Exception:
            logger.exception(
                "Notification processing failed: %s",
                notification_id,
            )

            summary["failed"] += 1

            summary["results"].append({
                "notification_id": notification_id,
                "status": "error",
                "reason": "Internal processing error",
            })

            break

    summary["completed_at"] = now()

    return summary
