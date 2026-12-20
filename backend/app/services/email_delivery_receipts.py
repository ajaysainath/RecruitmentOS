
import re

from datetime import datetime, timezone
from hmac import compare_digest

from app.services.email_provider import (
    EmailDeliveryReceipt,
)

from app.services.email_delivery_ledger import (
    COLLECTION_NAME,
    DeliveryLedgerError,
    DeliveryConflict,
    ensure_test_database,
    verify_delivery_ledger_index,
    validate_message,
    build_payload_fingerprint,
    message_identity,
)


from app.services.email_retry_policy import (
    MAX_DELIVERY_ATTEMPTS,
)


def require(condition, message):

    if not condition:

        raise DeliveryLedgerError(message)


def validate_receipt(message, receipt):

    require(
        isinstance(receipt, EmailDeliveryReceipt),
        "Validated delivery receipt required",
    )

    require(
        receipt.simulated is True
        and receipt.status == "simulated",
        "Only simulated receipts are permitted",
    )

    require(
        receipt.provider in {"mock", "resend"},
        "Unsupported receipt provider",
    )

    require(
        receipt.org_id == message.org_id
        and receipt.notification_id
        == message.notification_id
        and receipt.idempotency_key
        == message.idempotency_key,
        "Receipt identity mismatch",
    )

    require(
        isinstance(receipt.provider_message_id, str)
        and re.fullmatch(
            r"[A-Za-z0-9_-]{1,128}",
            receipt.provider_message_id,
        ) is not None,
        "Invalid provider receipt identity",
    )

    require(
        isinstance(receipt.recorded_at, datetime)
        and receipt.recorded_at.tzinfo is not None
        and receipt.recorded_at.utcoffset() is not None,
        "Timezone-aware receipt required",
    )

    return {
        "provider": receipt.provider,
        "provider_message_id": (
            receipt.provider_message_id
        ),
        "idempotency_key": receipt.idempotency_key,
        "status": "simulated",
        "simulated": True,
        "recorded_at": receipt.recorded_at,
    }


def verify_identity(record, message):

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
        or record.get("delivery_mode")
        != "simulation_only"
    ):

        raise DeliveryConflict(
            "Delivery identity or payload conflict"
        )


def finalize_simulated_delivery(
    db,
    message,
    claim_token,
    receipt,
):

    ensure_test_database(db)

    verify_delivery_ledger_index(db)

    message = validate_message(message)

    require(
        isinstance(claim_token, str)
        and re.fullmatch(
            r"[a-f0-9]{32}",
            claim_token,
        ) is not None,
        "Invalid claim token",
    )

    receipt_document = validate_receipt(
        message,
        receipt,
    )

    collection = db[COLLECTION_NAME]

    identity = message_identity(message)

    record = collection.find_one(identity)

    verify_identity(record, message)

    require(
        record.get("status") == "claimed",
        "Delivery is not awaiting finalization",
    )

    stored_token = record.get("claim_token")

    require(
        isinstance(stored_token, str)
        and re.fullmatch(
            r"[a-f0-9]{32}",
            stored_token,
        ) is not None
        and compare_digest(
            stored_token,
            claim_token,
        ),
        "Delivery claim ownership mismatch",
    )

    require(
        type(record.get("attempt_count")) is int
        and 1 <= record["attempt_count"] <= MAX_DELIVERY_ATTEMPTS,
        "Unexpected delivery attempt count",
    )

    require(
        "receipt" not in record
        and "completed_at" not in record,
        "Unexpected previous completion metadata",
    )

    timestamp = datetime.now(timezone.utc)

    claimed_at = record.get("claimed_at")

    require(
        isinstance(claimed_at, datetime)
        and claimed_at.tzinfo is not None,
        "Valid claim timestamp required",
    )

    require(
        claimed_at
        <= receipt.recorded_at
        <= timestamp,
        "Receipt chronology mismatch",
    )

    result = collection.update_one(
        {
            **identity,
            "status": "claimed",
            "claim_token": claim_token,
            "$expr": {
                "$eq": [
                    "$$ROOT",
                    {"$literal": record},
                ],
            },
        },
        {
            "$set": {
                "status": "completed_simulated",
                "receipt": receipt_document,
                "completed_at": timestamp,
                "updated_at": timestamp,
                "claim_token": None,
            },
        },
    )

    require(
        result.modified_count == 1,
        "Delivery finalization conflict",
    )

    return {
        "completed": True,
        "ledger_id": str(record["_id"]),
        "status": "completed_simulated",
        "provider_message_id": (
            receipt.provider_message_id
        ),
        "simulated": True,
    }
