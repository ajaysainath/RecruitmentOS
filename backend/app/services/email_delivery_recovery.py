
import re

from datetime import datetime, timezone, timedelta

from app.services.email_delivery_ledger import (
    COLLECTION_NAME,
    DeliveryLedgerError,
    ensure_test_database,
    verify_delivery_ledger_index,
)


from app.services.email_retry_policy import (
    MAX_DELIVERY_ATTEMPTS,
)


CLAIM_TIMEOUT_SECONDS = 300


def recover_interrupted_deliveries(
    db,
    batch_size=50,
):

    ensure_test_database(db)

    verify_delivery_ledger_index(db)

    if (
        type(batch_size) is not int
        or not 1 <= batch_size <= 100
    ):

        raise DeliveryLedgerError(
            "Invalid recovery batch size"
        )

    timestamp = datetime.now(timezone.utc)

    cutoff = timestamp - timedelta(
        seconds=CLAIM_TIMEOUT_SECONDS
    )

    collection = db[COLLECTION_NAME]

    records = list(
        collection.find({
            "status": "claimed",
            "delivery_mode": "simulation_only",
            "claimed_at": {
                "$lte": cutoff,
            },
        })
        .sort([
            ("claimed_at", 1),
            ("_id", 1),
        ])
        .limit(batch_size)
    )

    recovered = 0
    conflicts = 0
    invalid = 0

    for record in records:

        token = record.get("claim_token")

        if (
            not isinstance(token, str)
            or re.fullmatch(
                r"[a-f0-9]{32}",
                token,
            ) is None
            or type(record.get("attempt_count")) is not int
            or not 1 <= record["attempt_count"] <= MAX_DELIVERY_ATTEMPTS
            or "receipt" in record
            or "completed_at" in record
        ):

            invalid += 1

            continue

        result = collection.update_one(
            {
                "_id": record["_id"],
                "status": "claimed",
                "claim_token": token,
                "$expr": {
                    "$eq": [
                        "$$ROOT",
                        {"$literal": record},
                    ],
                },
            },
            {
                "$set": {
                    "status": "needs_review",
                    "review_reason": (
                        "interrupted_delivery_outcome_unknown"
                    ),
                    "review_required_at": timestamp,
                    "updated_at": timestamp,
                    "claim_token": None,
                },
            },
        )

        if result.modified_count == 1:

            recovered += 1

        else:

            conflicts += 1

    return {
        "examined": len(records),
        "recovered": recovered,
        "conflicts": conflicts,
        "invalid": invalid,
        "automatic_retries": 0,
    }
