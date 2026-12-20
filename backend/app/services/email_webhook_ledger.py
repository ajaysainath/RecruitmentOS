
from datetime import datetime, timezone
from hashlib import sha256
from hmac import compare_digest
import json

from pymongo import ASCENDING
from pymongo.errors import DuplicateKeyError

from app.services.email_webhook_security import (
    verify_simulated_webhook,
)

from app.services.email_delivery_ledger import (
    ensure_test_database,
    DeliveryLedgerError,
)


COLLECTION_NAME = "email_webhook_events"

IDENTITY_INDEX = "unique_webhook_event_identity"

IDENTITY_KEYS = [
    ("provider", ASCENDING),
    ("event_id", ASCENDING),
]


class WebhookLedgerError(DeliveryLedgerError):
    pass


class WebhookEventConflict(WebhookLedgerError):
    pass


def require(condition, message):

    if not condition:

        raise WebhookLedgerError(message)


def verify_webhook_ledger_index(db):

    ensure_test_database(db)

    index = db[COLLECTION_NAME].index_information().get(
        IDENTITY_INDEX
    )

    require(
        index is not None
        and index.get("key") == IDENTITY_KEYS
        and index.get("unique") is True
        and not index.get("sparse")
        and "partialFilterExpression" not in index,
        "Required webhook identity index unavailable",
    )

    return True


def ensure_webhook_ledger_index(db):

    ensure_test_database(db)

    collection = db[COLLECTION_NAME]

    indexes = collection.index_information()

    if IDENTITY_INDEX not in indexes:

        collection.create_index(
            IDENTITY_KEYS,
            name=IDENTITY_INDEX,
            unique=True,
        )

    verify_webhook_ledger_index(db)

    return IDENTITY_INDEX


def normalize_timestamp(value):

    value = value.astimezone(timezone.utc)

    return value.replace(
        microsecond=(
            value.microsecond // 1000
        ) * 1000
    )


def build_event_document(event):

    return {
        "provider": event.provider,
        "event_id": event.event_id,
        "event_type": event.event_type,
        "provider_message_id": (
            event.provider_message_id
        ),
        "occurred_at": normalize_timestamp(
            event.occurred_at
        ),
        "payload_fingerprint": (
            event.payload_fingerprint
        ),
        "simulated": True,
        "verification_version": 1,
        "delivery_mode": "simulation_only",
    }


def build_event_fingerprint(document):

    payload = dict(document)

    payload["occurred_at"] = normalize_timestamp(
        payload["occurred_at"]
    ).isoformat()

    encoded = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
    ).encode("utf-8")

    return sha256(encoded).hexdigest()


def verify_stored_event(record, expected):

    require(
        record is not None,
        "Webhook event record unavailable",
    )

    for field, value in expected.items():

        if (
            type(record.get(field)) is not type(value)
            or record.get(field) != value
        ):

            raise WebhookEventConflict(
                "Webhook event identity or payload conflict"
            )

    fingerprint = record.get(
        "event_fingerprint"
    )

    require(
        isinstance(fingerprint, str)
        and len(fingerprint) == 64
        and fingerprint.isascii(),
        "Invalid webhook event fingerprint",
    )

    if not compare_digest(
        fingerprint,
        build_event_fingerprint(expected),
    ):

        raise WebhookEventConflict(
            "Stored webhook event integrity mismatch"
        )

    require(
        record.get("status") in {"pending", "processed"},
        "Unsupported webhook processing state",
    )

    return True


def register_verified_webhook(
    db,
    raw_body,
    headers,
    signing_secret,
):

    ensure_test_database(db)

    verify_webhook_ledger_index(db)

    # Verification is repeated at the persistence
    # boundary. Caller-created event objects are
    # not accepted as authentication evidence.

    event = verify_simulated_webhook(
        raw_body,
        headers,
        signing_secret,
    )

    expected = build_event_document(event)

    identity = {
        "provider": event.provider,
        "event_id": event.event_id,
    }

    timestamp = normalize_timestamp(
        datetime.now(timezone.utc)
    )

    document = {
        **expected,
        "event_fingerprint": (
            build_event_fingerprint(expected)
        ),
        "status": "pending",
        "processing_attempts": 0,
        "received_at": timestamp,
        "updated_at": timestamp,
    }

    collection = db[COLLECTION_NAME]

    created = False

    try:

        result = collection.update_one(
            identity,
            {
                "$setOnInsert": document,
            },
            upsert=True,
        )

        created = result.upserted_id is not None

    except DuplicateKeyError:

        pass

    record = collection.find_one(identity)

    verify_stored_event(
        record,
        expected,
    )

    return {
        "ledger_id": str(record["_id"]),
        "created": created,
        "event_id": record["event_id"],
        "event_type": record["event_type"],
        "status": record["status"],
        "simulated": True,
    }
