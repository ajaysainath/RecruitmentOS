
from dataclasses import asdict, replace
from datetime import datetime, timezone

from pymongo.read_concern import ReadConcern
from pymongo.write_concern import WriteConcern
from pymongo.read_preferences import ReadPreference

from app.services.live_email_dispatch import (
    COLLECTION_NAME as DISPATCH_COLLECTION,
    DISPATCH_ID,
)

from app.services.live_email_webhook_ledger import (
    COLLECTION_NAME as WEBHOOK_COLLECTION,
    LiveWebhookLedgerError,
    validate_database,
    validate_dispatch,
    resolve_authorized_dispatch,
    build_live_event_document,
    verify_stored_event,
    validate_timestamp,
)

from app.services.email_webhook_security import (
    VerifiedEmailEvent,
)

from app.services.email_webhook_ledger import (
    normalize_timestamp,
)

from app.services.email_delivery_tracking import (
    reconcile_delivery_status,
    validate_provider_id,
)


MAX_EVENTS = 1000


class LiveReconciliationError(LiveWebhookLedgerError):
    pass


def require(condition, message):

    if not condition:

        raise LiveReconciliationError(message)


def exact_guard(record):

    return {
        "_id": record["_id"],
        "$expr": {
            "$eq": [
                "$$ROOT",
                {"$literal": record},
            ],
        },
    }


def restore_event(
    record,
    provider_message_id,
    dispatch_id=DISPATCH_ID,
):

    require(
        record.get("provider_message_id")
        == provider_message_id,
        "Provider message binding mismatch",
    )

    require(
        record.get("simulated") is False
        and record.get("delivery_mode")
        == "controlled_live_test"
        and record.get("dispatch_id") == dispatch_id,
        "Invalid live event metadata",
    )

    event = VerifiedEmailEvent(
        event_id=record.get("event_id"),
        event_type=record.get("event_type"),
        provider=record.get("provider"),
        provider_message_id=provider_message_id,
        occurred_at=validate_timestamp(
            record.get("occurred_at")
        ),
        payload_fingerprint=record.get(
            "payload_fingerprint"
        ),
        simulated=False,
    )

    require(
        record["_id"] == f"resend:{event.event_id}",
        "Stored event identity mismatch",
    )

    expected = build_live_event_document(
        event,
        dispatch_id,
    )

    verify_stored_event(
        record,
        expected,
    )

    require(
        event.occurred_at
        <= datetime.now(timezone.utc),
        "Future event cannot be reconciled yet",
    )

    if record["status"] == "processed":

        validate_timestamp(
            record.get("processed_at")
        )

    else:

        require(
            "processed_at" not in record,
            "Pending event contains processing metadata",
        )

    return event


def calculate_tracking(
    provider_message_id,
    created_at,
    events,
):

    # Reuse the existing pure status policy.
    # These temporary objects are never persisted.

    policy_events = [
        replace(event, simulated=True)
        for event in events
    ]

    from datetime import timedelta

    decision = reconcile_delivery_status(
        provider_message_id,
        created_at - timedelta(seconds=300),
        policy_events,
    )

    tracking = asdict(decision)

    tracking["observed_statuses"] = list(
        tracking["observed_statuses"]
    )

    tracking["simulated"] = False

    return tracking


def reconcile_live_delivery(
    db,
    provider_message_id,
):

    validate_database(db)

    from app.services.live_email_provider_identity import (
        verify_provider_identity_index,
    )

    verify_provider_identity_index(db)

    validate_provider_id(
        provider_message_id
    )

    dispatches = db[DISPATCH_COLLECTION]

    webhooks = db[WEBHOOK_COLLECTION]

    def transaction(session):

        try:

            dispatch = resolve_authorized_dispatch(
                dispatches,
                provider_message_id,
                session=session,
            )

        except LiveWebhookLedgerError:

            raise LiveReconciliationError(
                "Unique authorized dispatch unavailable"
            ) from None

        dispatch_id = dispatch["_id"]

        require(
            dispatch is not None,
            "Authorized dispatch unavailable",
        )

        require(
            dispatch.get("provider_message_id")
            == provider_message_id,
            "Unknown provider message identity",
        )

        records = list(
            webhooks.find(
                {"dispatch_id": dispatch_id},
                session=session,
            ).sort("_id", 1).limit(MAX_EVENTS + 1)
        )

        require(
            len(records) <= MAX_EVENTS,
            "Webhook reconciliation limit exceeded",
        )

        created_at = validate_timestamp(
            dispatch.get("created_at")
        )

        events = []

        pending = []

        processed = []

        for record in records:

            event = restore_event(
                record,
                provider_message_id,
                dispatch_id,
            )

            validate_dispatch(
                dispatch,
                event,
            )

            events.append(event)

            if record["status"] == "processed":

                processed.append(event)

            else:

                pending.append(record)

        if not events:

            return {
                "reconciled": False,
                "reason": "no_webhook_events",
                "processed_events": 0,
                "simulated": False,
            }

        previous_tracking = calculate_tracking(
            provider_message_id,
            created_at,
            processed,
        )

        if "tracking" in dispatch:

            require(
                dispatch["tracking"]
                == previous_tracking,
                "Stored tracking history mismatch",
            )

        else:

            require(
                not processed,
                "Previous tracking history unavailable",
            )

        tracking = calculate_tracking(
            provider_message_id,
            created_at,
            events,
        )

        if not pending:

            return {
                "reconciled": True,
                "status": tracking["status"],
                "processed_events": 0,
                "event_count": tracking["event_count"],
                "requires_review":
                    tracking["requires_review"],
                "simulated": False,
            }

        timestamp = normalize_timestamp(
            datetime.now(timezone.utc)
        )

        result = dispatches.update_one(
            exact_guard(dispatch),
            {
                "$set": {
                    "tracking": tracking,
                    "tracking_updated_at": timestamp,
                },
            },
            session=session,
        )

        require(
            result.modified_count == 1,
            "Concurrent dispatch update conflict",
        )

        for record in pending:

            result = webhooks.update_one(
                exact_guard(record),
                {
                    "$set": {
                        "status": "processed",
                        "processed_at": timestamp,
                        "updated_at": timestamp,
                    },
                    "$inc": {
                        "processing_attempts": 1,
                    },
                },
                session=session,
            )

            require(
                result.modified_count == 1,
                "Concurrent webhook update conflict",
            )

        return {
            "reconciled": True,
            "status": tracking["status"],
            "processed_events": len(pending),
            "event_count": tracking["event_count"],
            "requires_review":
                tracking["requires_review"],
            "simulated": False,
        }

    with db.client.start_session() as session:

        return session.with_transaction(
            transaction,
            read_concern=ReadConcern("snapshot"),
            write_concern=WriteConcern("majority"),
            read_preference=ReadPreference.PRIMARY,
        )
