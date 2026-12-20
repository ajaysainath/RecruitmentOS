
from datetime import datetime, timezone, timedelta
from hmac import compare_digest

from pymongo.errors import DuplicateKeyError
from pymongo.write_concern import WriteConcern
from pymongo.read_concern import ReadConcern
from pymongo.read_preferences import ReadPreference

from app.services.live_email_dispatch import (
    TEST_DATABASE_NAME,
    COLLECTION_NAME as DISPATCH_COLLECTION,
    DISPATCH_ID,
    AUTHORIZED_DISPATCHES,
    build_message,
    fingerprint,
)

from app.services.email_webhook_ledger import (
    normalize_timestamp,
    build_event_fingerprint,
)

from app.services.email_delivery_ledger import (
    ensure_test_database,
    DeliveryLedgerError,
)

from app.services.live_email_webhook_security import (
    verify_live_webhook,
)


COLLECTION_NAME = "controlled_live_webhook_events"

MAX_CLOCK_SKEW_SECONDS = 300


class LiveWebhookLedgerError(DeliveryLedgerError):
    pass


class LiveWebhookEventConflict(LiveWebhookLedgerError):
    pass


def require(condition, message):

    if not condition:

        raise LiveWebhookLedgerError(message)


def validate_database(db):

    ensure_test_database(db)

    require(
        db.name == TEST_DATABASE_NAME,
        "Dedicated live test database required",
    )


def get_collection(db):

    validate_database(db)

    return db[COLLECTION_NAME].with_options(
        write_concern=WriteConcern(
            w="majority",
            j=True,
        ),
        read_concern=ReadConcern("majority"),
        read_preference=ReadPreference.PRIMARY,
    )


def validate_timestamp(value):

    require(
        isinstance(value, datetime)
        and value.tzinfo is not None
        and value.utcoffset() is not None,
        "Timezone-aware timestamp required",
    )

    return value.astimezone(timezone.utc)


def validate_dispatch(record, event):

    require(
        isinstance(record, dict),
        "Authorized dispatch record unavailable",
    )

    require(
        record.get("_id") in AUTHORIZED_DISPATCHES
        and record.get("status") == "accepted"
        and record.get("delivery_mode")
        == "controlled_live_test"
        and record.get("provider") == "resend"
        and record.get("claim_token") is None
        and type(record.get("attempt_count")) is int
        and record["attempt_count"] == 1,
        "Invalid live dispatch state",
    )

    require(
        record.get("provider_message_id")
        == event.provider_message_id,
        "Webhook does not belong to authorized dispatch",
    )

    require(
        record.get("sender")
        == "onboarding@resend.dev",
        "Invalid dispatch sender",
    )

    message = build_message(
        record.get("recipient"),
        record["_id"],
    )

    require(
        record.get("idempotency_key")
        == message.idempotency_key,
        "Dispatch identity mismatch",
    )

    require(
        record.get("payload_fingerprint")
        == fingerprint(
            message,
            record["sender"],
        ),
        "Dispatch payload integrity mismatch",
    )

    created_at = validate_timestamp(
        record.get("created_at")
    )

    accepted_at = validate_timestamp(
        record.get("accepted_at")
    )

    updated_at = validate_timestamp(
        record.get("updated_at")
    )

    current_time = datetime.now(timezone.utc)

    require(
        created_at <= accepted_at
        <= updated_at <= current_time,
        "Invalid dispatch chronology",
    )

    require(
        event.occurred_at >= (
            created_at - timedelta(
                seconds=MAX_CLOCK_SKEW_SECONDS
            )
        ),
        "Webhook predates authorized dispatch",
    )

    return True


def build_live_event_document(
    event,
    dispatch_id=DISPATCH_ID,
):

    require(
        dispatch_id in AUTHORIZED_DISPATCHES,
        "Unauthorized dispatch identity",
    )


    require(
        event.provider == "resend"
        and event.simulated is False,
        "Verified live Resend event required",
    )

    return {
        "provider": event.provider,
        "event_id": event.event_id,
        "event_type": event.event_type,
        "provider_message_id":
            event.provider_message_id,
        "occurred_at": normalize_timestamp(
            event.occurred_at
        ),
        "payload_fingerprint":
            event.payload_fingerprint,
        "simulated": False,
        "verification_version": 1,
        "delivery_mode": "controlled_live_test",
        "dispatch_id": dispatch_id,
    }


def verify_stored_event(record, expected):

    require(
        isinstance(record, dict),
        "Stored live webhook unavailable",
    )

    for field, value in expected.items():

        if (
            type(record.get(field)) is not type(value)
            or record.get(field) != value
        ):

            raise LiveWebhookEventConflict(
                "Stored webhook identity conflict"
            )

    stored_fingerprint = record.get(
        "event_fingerprint"
    )

    require(
        isinstance(stored_fingerprint, str)
        and stored_fingerprint.isascii()
        and len(stored_fingerprint) == 64,
        "Invalid stored event fingerprint",
    )

    if not compare_digest(
        stored_fingerprint,
        build_event_fingerprint(expected),
    ):

        raise LiveWebhookEventConflict(
            "Stored event integrity mismatch"
        )

    require(
        record.get("status")
        in {"pending", "processed"},
        "Invalid webhook processing state",
    )

    attempts = record.get(
        "processing_attempts"
    )

    require(
        type(attempts) is int
        and attempts == (
            0 if record["status"] == "pending"
            else 1
        ),
        "Invalid processing attempt count",
    )

    return True




def resolve_authorized_dispatch(
    collection,
    provider_message_id,
    session=None,
):

    matches = list(
        collection.find(
            {
                "provider_message_id": provider_message_id,
            },
            session=session,
        ).limit(2)
    )

    require(
        len(matches) == 1,
        "Unique authorized provider binding required",
    )

    record = matches[0]

    require(
        record.get("_id") in AUTHORIZED_DISPATCHES,
        "Unauthorized dispatch identity",
    )

    return record


def register_live_webhook(
    db,
    raw_body,
    headers,
):

    collection = get_collection(db)

    event = verify_live_webhook(
        raw_body,
        headers,
    )

    from app.services.live_email_provider_identity import (
        verify_provider_identity_index,
    )

    verify_provider_identity_index(db)

    dispatches = db[
        DISPATCH_COLLECTION
    ].with_options(
        read_concern=ReadConcern("majority"),
        read_preference=ReadPreference.PRIMARY,
    )

    dispatch = resolve_authorized_dispatch(
        dispatches,
        event.provider_message_id,
    )

    validate_dispatch(
        dispatch,
        event,
    )

    expected = build_live_event_document(
        event,
        dispatch["_id"],
    )

    identity = (
        f"resend:{event.event_id}"
    )

    timestamp = normalize_timestamp(
        datetime.now(timezone.utc)
    )

    document = {
        "_id": identity,
        **expected,
        "event_fingerprint":
            build_event_fingerprint(expected),
        "status": "pending",
        "processing_attempts": 0,
        "received_at": timestamp,
        "updated_at": timestamp,
    }

    created = False

    try:

        collection.insert_one(document)

        created = True

    except DuplicateKeyError:

        pass

    record = collection.find_one({
        "_id": identity,
    })

    verify_stored_event(
        record,
        expected,
    )

    return {
        "ledger_id": identity,
        "created": created,
        "event_id": event.event_id,
        "event_type": event.event_type,
        "status": record["status"],
        "simulated": False,
    }
