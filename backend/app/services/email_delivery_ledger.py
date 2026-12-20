
import json

from hashlib import sha256
from datetime import datetime, timezone
from uuid import uuid4

from pymongo import ASCENDING
from pymongo.errors import DuplicateKeyError

from app.services.email_provider import EmailMessage


COLLECTION_NAME = "email_delivery_ledger"

IDENTITY_INDEX = "unique_email_delivery_identity"

IDENTITY_KEYS = [
    ("org_id", ASCENDING),
    ("notification_id", ASCENDING),
]


class DeliveryLedgerError(Exception):
    pass


class DeliveryConflict(DeliveryLedgerError):
    pass


def now():

    return datetime.now(timezone.utc)


def require(condition, message):

    if not condition:

        raise DeliveryLedgerError(message)


def ensure_test_database(db):

    require(
        db.name.startswith("recruitmentos_test_"),
        "Delivery ledger restricted to test databases",
    )


def verify_delivery_ledger_index(db):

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
        "Required delivery ledger index unavailable",
    )

    return True


def ensure_delivery_ledger_index(db):

    ensure_test_database(db)

    collection = db[COLLECTION_NAME]

    indexes = collection.index_information()

    if IDENTITY_INDEX not in indexes:

        collection.create_index(
            IDENTITY_KEYS,
            name=IDENTITY_INDEX,
            unique=True,
        )

    verify_delivery_ledger_index(db)

    return IDENTITY_INDEX


def validate_message(message):

    require(
        isinstance(message, EmailMessage),
        "Validated email message required",
    )

    return EmailMessage(
        notification_id=message.notification_id,
        org_id=message.org_id,
        recipient_email=message.recipient_email,
        subject=message.subject,
        body=message.body,
    )


def build_payload_fingerprint(message):

    message = validate_message(message)

    payload = {
        "version": 1,
        "org_id": message.org_id,
        "notification_id": message.notification_id,
        "recipient_email": message.recipient_email,
        "subject": message.subject,
        "body": message.body,
    }

    encoded = json.dumps(
        payload,
        sort_keys=True,
        ensure_ascii=True,
        separators=(",", ":"),
    ).encode("utf-8")

    return sha256(encoded).hexdigest()


def message_identity(message):

    return {
        "org_id": message.org_id,
        "notification_id": message.notification_id,
    }


def verify_record(record, message):

    require(
        record is not None,
        "Delivery ledger record unavailable",
    )

    if (
        record.get("fingerprint_version") != 1
        or record.get("payload_fingerprint")
        != build_payload_fingerprint(message)
        or record.get("idempotency_key")
        != message.idempotency_key
        or record.get("delivery_mode") != "simulation_only"
    ):

        raise DeliveryConflict(
            "Delivery identity or payload conflict"
        )

    require(
        record.get("status") in {
            "registered",
            "claimed",
            "completed_simulated",
            "needs_review",
            "retry_scheduled",
            "failed_permanent",
        },
        "Unsupported delivery ledger state",
    )

    return True


def register_delivery(db, message):

    ensure_test_database(db)

    verify_delivery_ledger_index(db)

    message = validate_message(message)

    identity = message_identity(message)

    timestamp = now()

    document = {
        **identity,
        "idempotency_key": message.idempotency_key,
        "payload_fingerprint": (
            build_payload_fingerprint(message)
        ),
        "fingerprint_version": 1,
        "delivery_mode": "simulation_only",
        "status": "registered",
        "claim_token": None,
        "attempt_count": 0,
        "created_at": timestamp,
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

    verify_record(record, message)

    return {
        "ledger_id": str(record["_id"]),
        "created": created,
        "status": record["status"],
        "idempotency_key": record["idempotency_key"],
    }


def claim_delivery(db, message):

    ensure_test_database(db)

    verify_delivery_ledger_index(db)

    message = validate_message(message)

    identity = message_identity(message)

    collection = db[COLLECTION_NAME]

    record = collection.find_one(identity)

    verify_record(record, message)

    if record["status"] in {
        "retry_scheduled",
        "failed_permanent",
    }:

        return {
            "claimed": False,
            "claim_token": None,
            "status": record["status"],
        }

    if record["status"] == "needs_review":
        return {
            "claimed": False,
            "claim_token": None,
            "status": "needs_review",
        }

    if record["status"] == "completed_simulated":
        return {
            "claimed": False,
            "claim_token": None,
            "status": "completed_simulated",
        }

    if record["status"] == "claimed":

        return {
            "claimed": False,
            "claim_token": None,
            "status": "claimed",
        }

    require(
        record.get("attempt_count") == 0
        and record.get("claim_token") is None,
        "Unexpected previous claim metadata",
    )

    token = uuid4().hex

    timestamp = now()

    result = collection.update_one(
        {
            **identity,
            "status": "registered",
            "$expr": {
                "$eq": [
                    "$$ROOT",
                    {"$literal": record},
                ],
            },
        },
        {
            "$set": {
                "status": "claimed",
                "claim_token": token,
                "claimed_at": timestamp,
                "updated_at": timestamp,
            },
            "$inc": {
                "attempt_count": 1,
            },
        },
    )

    if result.modified_count == 1:

        return {
            "claimed": True,
            "claim_token": token,
            "status": "claimed",
        }

    latest = collection.find_one(identity)

    verify_record(latest, message)

    require(
        latest["status"] in {
            "claimed",
            "completed_simulated",
            "needs_review",
            "retry_scheduled",
            "failed_permanent",
        },
        "Delivery changed concurrently",
    )

    return {
        "claimed": False,
        "claim_token": None,
        "status": latest["status"],
    }
