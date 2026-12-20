
from datetime import datetime, timezone

from app.services.lifecycle_notifications import require

from app.services.lifecycle_events import (
    recover_pending_lifecycle_events,
)

from app.services.lifecycle_event_processor import (
    process_pending_lifecycle_events,
)

from app.services.lifecycle_notification_worker import (
    release_held_lifecycle_notifications,
    process_authorized_lifecycle_notifications,
)

from app.services.notification_queue import (
    ensure_notification_indexes,
)

from app.services.notification_identity import (
    LEGACY_INDEX,
    LEGACY_PARTIAL_INDEX,
    LIFECYCLE_INDEX,
)


def now():

    return datetime.now(timezone.utc)


def run_lifecycle_cycle(db, batch_size=20):

    require(
        db.name.startswith("recruitmentos_test_"),
        "Lifecycle worker restricted to test databases",
    )

    require(
        type(batch_size) is int
        and 1 <= batch_size <= 100,
        "Invalid lifecycle worker batch size",
    )

    indexes = db.notification_queue.index_information()

    require(
        LEGACY_INDEX not in indexes,
        "Restrictive legacy index remains active",
    )

    require(
        LEGACY_PARTIAL_INDEX in indexes
        and LIFECYCLE_INDEX in indexes,
        "Lifecycle index migration required",
    )

    ensure_notification_indexes(db)

    started_at = now()

    recovery = recover_pending_lifecycle_events(
        db,
        batch_size=batch_size,
    )

    events = process_pending_lifecycle_events(
        db,
        batch_size=batch_size,
    )

    authorization = release_held_lifecycle_notifications(
        db,
        batch_size=batch_size,
    )

    delivery = process_authorized_lifecycle_notifications(
        db,
        batch_size=batch_size,
    )

    completed_at = now()

    return {
        "database": db.name,
        "delivery_mode": "mock_only",
        "started_at": started_at,
        "completed_at": completed_at,
        "duration_seconds": (
            completed_at - started_at
        ).total_seconds(),
        "recovery": recovery,
        "events": events,
        "authorization": authorization,
        "delivery": delivery,
        "processed": delivery["processed"],
        "real_emails_sent": 0,
    }
