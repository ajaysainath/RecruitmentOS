
import re

from datetime import datetime, timezone
from hmac import compare_digest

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
    classify_delivery_failure,
    MAX_DELIVERY_ATTEMPTS,
)


def require(condition, message):

    if not condition:

        raise DeliveryLedgerError(message)


def persist_delivery_failure(
    db,
    message,
    claim_token,
    error,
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

    require(
        isinstance(error, Exception),
        "Valid delivery exception required",
    )

    collection = db[COLLECTION_NAME]

    identity = message_identity(message)

    record = collection.find_one(identity)

    require(
        record is not None,
        "Delivery record unavailable",
    )

    if (
        type(record.get("fingerprint_version")) is not int
        or record["fingerprint_version"] != 1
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

    require(
        record.get("status") == "claimed",
        "Delivery is not awaiting failure processing",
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
        "receipt" not in record
        and "completed_at" not in record,
        "Unexpected completion metadata",
    )

    attempt_count = record.get("attempt_count")

    require(
        type(attempt_count) is int
        and 1 <= attempt_count <= MAX_DELIVERY_ATTEMPTS,
        "Unexpected delivery attempt count",
    )

    claimed_at = record.get("claimed_at")

    timestamp = datetime.now(timezone.utc)

    require(
        isinstance(claimed_at, datetime)
        and claimed_at.tzinfo is not None
        and claimed_at.utcoffset() is not None
        and claimed_at <= timestamp,
        "Invalid claim chronology",
    )

    first_attempt_at = record.get(
        "first_attempt_at",
        claimed_at,
    )

    require(
        isinstance(first_attempt_at, datetime)
        and first_attempt_at.tzinfo is not None
        and first_attempt_at.utcoffset() is not None
        and first_attempt_at <= claimed_at,
        "Invalid first attempt chronology",
    )

    require(
        attempt_count == 1
        or "first_attempt_at" in record,
        "Missing original attempt timestamp",
    )

    decision = classify_delivery_failure(
        error,
        attempt_count,
        first_attempt_at,
        current_time=timestamp,
    )

    fields = {
        "status": decision.status,
        "failure_reason": decision.reason,
        "retry_allowed": decision.retry_allowed,
        "next_retry_at": decision.next_retry_at,
        "first_attempt_at": first_attempt_at,
        "last_failure_at": timestamp,
        "updated_at": timestamp,
        "claim_token": None,
    }

    if decision.status == "needs_review":

        fields["review_reason"] = decision.reason

        fields["review_required_at"] = timestamp

    if decision.status == "failed_permanent":

        fields["failed_at"] = timestamp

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
            "$set": fields,
        },
    )

    require(
        result.modified_count == 1,
        "Concurrent delivery failure conflict",
    )

    return {
        "ledger_id": str(record["_id"]),
        "status": decision.status,
        "reason": decision.reason,
        "retry_allowed": decision.retry_allowed,
        "next_retry_at": decision.next_retry_at,
        "attempt_count": attempt_count,
    }
