
from datetime import datetime, timezone, timedelta
from uuid import uuid4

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
    MAX_RETRY_WINDOW_SECONDS,
    calculate_retry_delay,
)


def require(condition, message):

    if not condition:

        raise DeliveryLedgerError(message)


def valid_timestamp(value):

    return (
        isinstance(value, datetime)
        and value.tzinfo is not None
        and value.utcoffset() is not None
    )


def claim_scheduled_retry(db, message):

    ensure_test_database(db)

    verify_delivery_ledger_index(db)

    message = validate_message(message)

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

    def blocked(status, reason):

        return {
            "claimed": False,
            "claim_token": None,
            "status": status,
            "reason": reason,
        }

    if record.get("status") != "retry_scheduled":

        return blocked(
            record.get("status"),
            "delivery_not_scheduled_for_retry",
        )

    require(
        record.get("retry_allowed") is True
        and record.get("claim_token") is None
        and record.get("failure_reason")
        == "provider_rate_limited",
        "Invalid retry authorization",
    )

    require(
        "receipt" not in record
        and "completed_at" not in record
        and "failed_at" not in record
        and "review_required_at" not in record,
        "Unexpected terminal delivery metadata",
    )

    attempt_count = record.get("attempt_count")

    require(
        type(attempt_count) is int
        and 1 <= attempt_count <= MAX_DELIVERY_ATTEMPTS,
        "Invalid retry attempt count",
    )

    first_attempt_at = record.get("first_attempt_at")

    last_failure_at = record.get("last_failure_at")

    next_retry_at = record.get("next_retry_at")

    claimed_at = record.get("claimed_at")

    require(
        all(
            valid_timestamp(value)
            for value in (
                first_attempt_at,
                last_failure_at,
                next_retry_at,
                claimed_at,
            )
        ),
        "Invalid retry timestamps",
    )

    timestamp = datetime.now(timezone.utc)

    require(
        first_attempt_at
        <= claimed_at
        <= last_failure_at
        <= timestamp,
        "Invalid retry chronology",
    )

    require(
        next_retry_at
        == last_failure_at + timedelta(
            seconds=calculate_retry_delay(attempt_count)
        ),
        "Retry schedule integrity mismatch",
    )

    deadline = first_attempt_at + timedelta(
        seconds=MAX_RETRY_WINDOW_SECONDS
    )

    guard = {
        **identity,
        "status": "retry_scheduled",
        "$expr": {
            "$eq": [
                "$$ROOT",
                {"$literal": record},
            ],
        },
    }

    reason = None

    if attempt_count >= MAX_DELIVERY_ATTEMPTS:

        reason = "retry_attempt_limit_reached"

    elif timestamp >= deadline or next_retry_at >= deadline:

        reason = "retry_window_exhausted"

    if reason is not None:

        result = collection.update_one(
            guard,
            {
                "$set": {
                    "status": "needs_review",
                    "review_reason": reason,
                    "review_required_at": timestamp,
                    "retry_allowed": False,
                    "next_retry_at": None,
                    "updated_at": timestamp,
                },
            },
        )

        if result.modified_count == 1:

            return blocked(
                "needs_review",
                reason,
            )

        return blocked(
            "conflict",
            "concurrent_retry_state_change",
        )

    if timestamp < next_retry_at:

        return blocked(
            "retry_scheduled",
            "retry_not_due",
        )

    token = uuid4().hex

    result = collection.update_one(
        guard,
        {
            "$set": {
                "status": "claimed",
                "claim_token": token,
                "claimed_at": timestamp,
                "updated_at": timestamp,
                "retry_allowed": False,
                "next_retry_at": None,
            },
            "$inc": {
                "attempt_count": 1,
            },
        },
    )

    if result.modified_count != 1:

        return blocked(
            "conflict",
            "concurrent_retry_state_change",
        )

    return {
        "claimed": True,
        "claim_token": token,
        "status": "claimed",
        "attempt_count": attempt_count + 1,
        "idempotency_key": message.idempotency_key,
    }
