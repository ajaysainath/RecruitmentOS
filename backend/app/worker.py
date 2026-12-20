
import logging
import os
import signal
import time
from datetime import datetime, timezone

from app.db import get_client, get_db

from app.services.notification_worker import (
    process_notification_batch,
)

from app.services.event_processor import (
    process_pending_application_events,
)

from app.services.application_events import (
    recover_missing_application_events,
)

from app.services.mock_email_sender import (
    recover_interrupted_notifications,
)


from app.services.recruitment_decision_events import (
    recover_pending_decision_events,
)

from app.services.decision_event_processor import (
    process_pending_decision_events,
)


POLL_INTERVAL_SECONDS = 10
BATCH_SIZE = 10

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
)

logger = logging.getLogger("recruitmentos.worker")

running = True


def utc_now():
    return datetime.now(timezone.utc)


def stop_worker(signum, frame):
    global running

    running = False

    logger.info(
        "Shutdown requested. Finishing current work."
    )


def run_cycle(db):

    lifecycle_enabled = (
        os.getenv(
            "RECRUITMENTOS_LIFECYCLE_ENABLED"
        ) == "1"
    )

    if lifecycle_enabled:

        if not db.name.startswith(
            "recruitmentos_test_"
        ):

            raise RuntimeError(
                "Lifecycle integration restricted "
                "to isolated test databases"
            )

        if os.getenv(
            "RECRUITMENTOS_DELIVERY_MODE"
        ) != "mock":

            raise RuntimeError(
                "Lifecycle integration requires mock mode"
            )

        from app.services.lifecycle_worker_cycle import (
            run_lifecycle_cycle,
        )

        lifecycle_summary = run_lifecycle_cycle(
            db,
            batch_size=BATCH_SIZE,
        )

        logger.info(
            "Lifecycle automation | %s",
            lifecycle_summary,
        )

        return lifecycle_summary["processed"]



    # Step 1: Recover interrupted notifications.
    recovered_notifications = (
        recover_interrupted_notifications(db)
    )

    if recovered_notifications > 0:
        logger.warning(
            "Interrupted notifications held for review: %s",
            recovered_notifications,
        )

    # Step 2: Recover missing application events.
    recovery_summary = recover_missing_application_events(
        db=db,
        batch_size=100,
    )

    if recovery_summary["found"] > 0:
        logger.info(
            "Event recovery | Found: %s | "
            "Recovered: %s | Duplicates skipped: %s",
            recovery_summary["found"],
            recovery_summary["recovered"],
            recovery_summary["duplicates_skipped"],
        )

    # Step 3: Process pending application events.
    event_summary = process_pending_application_events(
        db=db,
        batch_size=20,
    )

    if event_summary.get("recovered", 0) > 0:
        logger.warning(
            "Expired event claims recovered: %s",
            event_summary["recovered"],
        )

    if event_summary["found"] > 0:
        logger.info(
            "Application events | Found: %s | "
            "Processed: %s | Skipped: %s | "
            "Needs review: %s | Deferred: %s | "
            "Failed: %s",
            event_summary["found"],
            event_summary["processed"],
            event_summary["skipped"],
            event_summary["needs_review"],
            event_summary["deferred"],
            event_summary["failed"],
        )

    decision_recovery = recover_pending_decision_events(
        db,
        batch_size=100,
    )

    if decision_recovery["found"]:
        logger.info(
            "Decision recovery | %s",
            decision_recovery,
        )

    decision_summary = process_pending_decision_events(
        db,
        batch_size=20,
    )

    if (
        decision_summary["found"]
        or decision_summary["notifications"]["found"]
    ):
        logger.info(
            "Decision automation | %s",
            decision_summary,
        )

    # Step 4: Discover active workflows.
    workflows = list(
        db.workflows.find({
            "status": "active",
        })
    )

    total_processed = 0

    # Step 5: Process prepared notifications.
    for workflow in workflows:

        if not running:
            break

        workflow_id = workflow["_id"]
        org_id = workflow["org_id"]

        try:
            result = process_notification_batch(
                db=db,
                org_id=org_id,
                workflow_id=workflow_id,
                batch_size=BATCH_SIZE,
            )

            total_processed += result["processed"]

            if result["found"] > 0:
                logger.info(
                    "Workflow %s | Found: %s | "
                    "Processed: %s | Skipped: %s | "
                    "Needs review: %s | Failed: %s",
                    workflow_id,
                    result["found"],
                    result["processed"],
                    result["skipped"],
                    result.get("needs_review", 0),
                    result["failed"],
                )

                for item in result["results"]:
                    if item["status"] in (
                        "blocked",
                        "error",
                        "needs_review",
                    ):
                        logger.warning(
                            "Notification %s | %s | %s",
                            item["notification_id"],
                            item["status"],
                            item.get(
                                "reason",
                                "Unknown reason",
                            ),
                        )

        except Exception:
            logger.exception(
                "Unable to process workflow %s",
                workflow_id,
            )

    return total_processed


def main():
    global running

    # Development-only mock delivery restriction.
    if os.getenv("RECRUITMENTOS_DELIVERY_MODE") != "mock":
        raise RuntimeError(
            "Set RECRUITMENTOS_DELIVERY_MODE=mock "
            "to enable this development-only worker."
        )

    signal.signal(signal.SIGINT, stop_worker)
    signal.signal(signal.SIGTERM, stop_worker)

    logger.info("RecruitmentOS Mock Worker starting")
    logger.info(
        "Poll interval: %s seconds",
        POLL_INTERVAL_SECONDS,
    )
    logger.info("Batch size: %s", BATCH_SIZE)
    logger.info("Delivery mode: MOCK ONLY")

    try:
        db = get_db()

        db.client.admin.command("ping")

        logger.info(
            "MongoDB connected successfully"
        )

        while running:

            try:
                processed = run_cycle(db)

                if processed:
                    logger.info(
                        "Cycle completed | Processed: %s",
                        processed,
                    )

            except Exception:
                logger.exception(
                    "Worker cycle failed. "
                    "Will retry next cycle."
                )

            for _ in range(POLL_INTERVAL_SECONDS):

                if not running:
                    break

                time.sleep(1)

    finally:
        get_client().close()

        logger.info(
            "RecruitmentOS Mock Worker stopped"
        )


if __name__ == "__main__":
    main()
