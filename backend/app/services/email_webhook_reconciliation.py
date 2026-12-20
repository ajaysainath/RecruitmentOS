
import re

from datetime import datetime, timezone
from dataclasses import asdict
from hashlib import sha256

from pymongo import ASCENDING
from pymongo.read_concern import ReadConcern
from pymongo.write_concern import WriteConcern
from pymongo.read_preferences import ReadPreference

from app.services.email_delivery_ledger import (
    COLLECTION_NAME as DELIVERY_COLLECTION,
    DeliveryLedgerError,
    ensure_test_database,
    verify_delivery_ledger_index,
)

from app.services.email_webhook_ledger import (
    COLLECTION_NAME as WEBHOOK_COLLECTION,
    verify_webhook_ledger_index,
    build_event_document,
    build_event_fingerprint,
    normalize_timestamp,
)

from app.services.email_webhook_security import (
    VerifiedEmailEvent,
)

from app.services.email_delivery_tracking import (
    reconcile_delivery_status,
    validate_provider_id,
    validate_timestamp,
)


PROVIDER_INDEX = "unique_resend_message_identity"

PROVIDER_KEYS = [
    ("receipt.provider_message_id", ASCENDING),
]

PROVIDER_FILTER = {
    "receipt.provider": "resend",
}

MAX_TRACKING_EVENTS = 1000


class ReconciliationError(DeliveryLedgerError):
    pass


def require(condition, message):
    if not condition:
        raise ReconciliationError(message)


def verify_provider_index(db):

    ensure_test_database(db)

    index = db[DELIVERY_COLLECTION].index_information().get(
        PROVIDER_INDEX
    )

    require(
        index is not None
        and index.get("key") == PROVIDER_KEYS
        and index.get("unique") is True
        and not index.get("sparse")
        and index.get("partialFilterExpression")
        == PROVIDER_FILTER,
        "Required provider identity index unavailable",
    )

    return True


def ensure_provider_index(db):

    ensure_test_database(db)

    verify_delivery_ledger_index(db)

    collection = db[DELIVERY_COLLECTION]

    if PROVIDER_INDEX not in collection.index_information():

        collection.create_index(
            PROVIDER_KEYS,
            name=PROVIDER_INDEX,
            unique=True,
            partialFilterExpression=PROVIDER_FILTER,
        )

    verify_provider_index(db)

    return PROVIDER_INDEX


def validate_delivery(record, provider_message_id):

    require(
        record.get("status") == "completed_simulated"
        and record.get("delivery_mode") == "simulation_only"
        and record.get("claim_token") is None,
        "Delivery is not eligible for reconciliation",
    )

    for field in ("org_id", "notification_id"):

        value = record.get(field)

        require(
            isinstance(value, str)
            and re.fullmatch(r"[a-f0-9]{24}", value),
            "Invalid delivery identity",
        )

    expected_key = sha256(
        (
            f"recruitmentos:v1:"
            f"{record['org_id']}:"
            f"{record['notification_id']}"
        ).encode("utf-8")
    ).hexdigest()

    require(
        record.get("idempotency_key") == expected_key,
        "Delivery identity integrity mismatch",
    )

    require(
        type(record.get("fingerprint_version")) is int
        and record["fingerprint_version"] == 1
        and isinstance(record.get("payload_fingerprint"), str)
        and re.fullmatch(
            r"[a-f0-9]{64}",
            record["payload_fingerprint"],
        ),
        "Invalid delivery fingerprint",
    )

    receipt = record.get("receipt")

    require(
        isinstance(receipt, dict)
        and receipt.get("provider") == "resend"
        and receipt.get("provider_message_id")
        == provider_message_id
        and receipt.get("simulated") is True
        and receipt.get("status") == "simulated"
        and receipt.get("idempotency_key") == expected_key,
        "Invalid provider receipt",
    )

    accepted_at = validate_timestamp(
        receipt.get("recorded_at")
    )

    claimed_at = validate_timestamp(
        record.get("claimed_at")
    )

    completed_at = validate_timestamp(
        record.get("completed_at")
    )

    require(
        claimed_at <= accepted_at <= completed_at
        <= datetime.now(timezone.utc),
        "Invalid delivery chronology",
    )

    return accepted_at


def restore_event(record, provider_message_id):

    require(
        record.get("provider") == "resend"
        and record.get("provider_message_id")
        == provider_message_id
        and record.get("simulated") is True
        and record.get("delivery_mode") == "simulation_only"
        and type(record.get("verification_version")) is int
        and record["verification_version"] == 1,
        "Invalid stored webhook metadata",
    )

    require(
        record.get("status") in {"pending", "processed"},
        "Unsupported webhook processing state",
    )

    attempts = record.get("processing_attempts")

    require(
        type(attempts) is int
        and attempts == (
            0 if record["status"] == "pending" else 1
        ),
        "Invalid webhook processing count",
    )

    occurred_at = validate_timestamp(
        record.get("occurred_at")
    )

    require(
        occurred_at <= datetime.now(timezone.utc),
        "Future webhook event blocked",
    )

    event = VerifiedEmailEvent(
        event_id=record.get("event_id"),
        event_type=record.get("event_type"),
        provider=record["provider"],
        provider_message_id=provider_message_id,
        occurred_at=occurred_at,
        payload_fingerprint=record.get("payload_fingerprint"),
        simulated=True,
    )

    expected = build_event_document(event)

    require(
        record.get("event_fingerprint")
        == build_event_fingerprint(expected),
        "Stored webhook fingerprint mismatch",
    )

    return event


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


def tracking_document(decision):

    result = asdict(decision)

    result["observed_statuses"] = list(
        result["observed_statuses"]
    )

    return result


def reconcile_provider_delivery(
    db,
    provider_message_id,
):

    ensure_test_database(db)

    validate_provider_id(provider_message_id)

    verify_delivery_ledger_index(db)

    verify_webhook_ledger_index(db)

    verify_provider_index(db)

    deliveries = db[DELIVERY_COLLECTION]

    webhooks = db[WEBHOOK_COLLECTION]

    def transaction(session):

        matches = list(
            deliveries.find(
                {
                    "receipt.provider": "resend",
                    "receipt.provider_message_id":
                        provider_message_id,
                },
                session=session,
            ).limit(2)
        )

        if not matches:

            return {
                "reconciled": False,
                "reason": "unknown_provider_message",
                "processed_events": 0,
                "simulated": True,
            }

        require(
            len(matches) == 1,
            "Ambiguous provider message identity",
        )

        delivery = matches[0]

        accepted_at = validate_delivery(
            delivery,
            provider_message_id,
        )

        records = list(
            webhooks.find(
                {
                    "provider": "resend",
                    "provider_message_id":
                        provider_message_id,
                },
                session=session,
            )
            .sort("_id", 1)
            .limit(MAX_TRACKING_EVENTS + 1)
        )

        require(
            len(records) <= MAX_TRACKING_EVENTS,
            "Tracking event limit exceeded",
        )

        events = []

        pending = []

        processed = []

        for record in records:

            event = restore_event(
                record,
                provider_message_id,
            )

            events.append(event)

            if record["status"] == "processed":

                require(
                    record.get("delivery_ledger_id")
                    == delivery["_id"]
                    and record.get("org_id")
                    == delivery["org_id"]
                    and record.get("notification_id")
                    == delivery["notification_id"],
                    "Webhook delivery binding mismatch",
                )

                validate_timestamp(
                    record.get("processed_at")
                )

                processed.append(event)

            else:

                require(
                    not any(
                        field in record
                        for field in (
                            "delivery_ledger_id",
                            "org_id",
                            "notification_id",
                            "processed_at",
                        )
                    ),
                    "Unexpected webhook binding",
                )

                pending.append(record)

        previous = tracking_document(
            reconcile_delivery_status(
                provider_message_id,
                accepted_at,
                processed,
            )
        )

        if "tracking" in delivery:

            require(
                delivery["tracking"] == previous,
                "Stored tracking history mismatch",
            )

        else:

            require(
                not processed,
                "Missing previous tracking history",
            )

        decision = reconcile_delivery_status(
            provider_message_id,
            accepted_at,
            events,
        )

        tracking = tracking_document(decision)

        if not pending:

            return {
                "reconciled": True,
                "status": decision.status,
                "processed_events": 0,
                "event_count": decision.event_count,
                "simulated": True,
            }

        timestamp = normalize_timestamp(
            datetime.now(timezone.utc)
        )

        result = deliveries.update_one(
            exact_guard(delivery),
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
            "Concurrent delivery tracking conflict",
        )

        for record in pending:

            result = webhooks.update_one(
                exact_guard(record),
                {
                    "$set": {
                        "status": "processed",
                        "delivery_ledger_id": delivery["_id"],
                        "org_id": delivery["org_id"],
                        "notification_id":
                            delivery["notification_id"],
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
                "Concurrent webhook processing conflict",
            )

        return {
            "reconciled": True,
            "status": decision.status,
            "processed_events": len(pending),
            "event_count": decision.event_count,
            "requires_review": decision.requires_review,
            "simulated": True,
        }

    with db.client.start_session() as session:

        return session.with_transaction(
            transaction,
            read_concern=ReadConcern("snapshot"),
            write_concern=WriteConcern("majority"),
            read_preference=ReadPreference.PRIMARY,
        )
