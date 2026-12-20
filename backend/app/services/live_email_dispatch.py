
import os

from datetime import datetime, timezone
from hashlib import sha256
from uuid import uuid4

from pymongo.errors import DuplicateKeyError
from pymongo.write_concern import WriteConcern

from app.services.email_provider import (
    EmailMessage,
    EmailDeliveryDisabled,
)

from app.services.email_delivery_ledger import (
    ensure_test_database,
)

from app.services.resend_live_provider import (
    ControlledLiveResendProvider,
    load_live_configuration,
    TEST_SUBJECT,
    TEST_BODY,
)


COLLECTION_NAME = "controlled_live_email_dispatch"

DISPATCH_ID = "recruitmentos_first_live_email_v1"

TEST_DATABASE_NAME = (
    "recruitmentos_test_live_email"
)

ORG_ID = "a" * 24

NOTIFICATION_ID = "b" * 24

SECOND_DISPATCH_ID = "recruitmentos_second_live_email_v2"

AUTHORIZED_DISPATCHES = {
    DISPATCH_ID: NOTIFICATION_ID,
    SECOND_DISPATCH_ID: "c" * 24,
}

DISPATCH_CONFIRMATIONS = {
    DISPATCH_ID: "SEND_ONE_TEST_EMAIL",
    SECOND_DISPATCH_ID: "SEND_ONE_WEBHOOK_TEST_EMAIL",
}



class LiveDispatchError(Exception):
    pass


def require(condition, message):

    if not condition:

        raise LiveDispatchError(message)


def now():

    return datetime.now(timezone.utc)


def get_collection(db):

    ensure_test_database(db)

    require(
        db.name == TEST_DATABASE_NAME,
        "Dedicated live test database required",
    )

    return db[COLLECTION_NAME].with_options(
        write_concern=WriteConcern(
            w="majority",
            j=True,
        )
    )


def build_message(recipient, dispatch_id=DISPATCH_ID):

    require(
        dispatch_id in AUTHORIZED_DISPATCHES,
        "Unauthorized dispatch identity",
    )


    return EmailMessage(
        notification_id=AUTHORIZED_DISPATCHES[dispatch_id],
        org_id=ORG_ID,
        recipient_email=recipient,
        subject=TEST_SUBJECT,
        body=TEST_BODY,
    )


def fingerprint(message, sender):

    payload = "\x00".join((
        sender,
        message.recipient_email,
        message.subject,
        message.body,
        message.idempotency_key,
    ))

    return sha256(
        payload.encode("utf-8")
    ).hexdigest()


def dispatch_once(
    db,
    confirmation,
    dispatch_id=DISPATCH_ID,
):

    require(
        dispatch_id in AUTHORIZED_DISPATCHES,
        "Unauthorized dispatch identity",
    )


    collection = get_collection(db)

    from app.services.live_email_provider_identity import (
        verify_provider_identity_index,
    )

    verify_provider_identity_index(db)

    require(
        confirmation == DISPATCH_CONFIRMATIONS[dispatch_id],
        "Explicit dispatch confirmation required",
    )

    _, sender, recipient = (
        load_live_configuration()
    )

    if dispatch_id == SECOND_DISPATCH_ID:

        first = collection.find_one({
            "_id": DISPATCH_ID,
        })

        require(
            isinstance(first, dict)
            and first.get("status") == "accepted"
            and first.get("provider") == "resend"
            and first.get("delivery_mode") == "controlled_live_test"
            and type(first.get("attempt_count")) is int
            and first["attempt_count"] == 1
            and first.get("claim_token") is None
            and first.get("recipient") == recipient
            and first.get("sender") == sender,
            "Original authorized dispatch required",
        )

        original_message = build_message(recipient)

        require(
            first.get("idempotency_key")
            == original_message.idempotency_key
            and first.get("payload_fingerprint")
            == fingerprint(original_message, sender),
            "Original dispatch integrity mismatch",
        )

    message = build_message(recipient, dispatch_id)

    payload_fingerprint = fingerprint(
        message,
        sender,
    )

    token = uuid4().hex

    document = {
        "_id": dispatch_id,
        "status": "dispatching",
        "claim_token": token,
        "recipient": recipient,
        "sender": sender,
        "payload_fingerprint": payload_fingerprint,
        "idempotency_key": message.idempotency_key,
        "attempt_count": 1,
        "created_at": now(),
        "updated_at": now(),
        "delivery_mode": "controlled_live_test",
    }

    try:

        collection.insert_one(document)

    except DuplicateKeyError:

        existing = collection.find_one({
            "_id": dispatch_id,
        })

        require(
            existing is not None,
            "Existing dispatch record unavailable",
        )

        require(
            existing.get("payload_fingerprint")
            == payload_fingerprint
            and existing.get("idempotency_key")
            == message.idempotency_key
            and existing.get("delivery_mode")
            == "controlled_live_test",
            "Existing dispatch identity conflict",
        )

        return {
            "dispatched": False,
            "status": existing.get("status"),
            "reason": "dispatch_already_reserved",
        }

    guard = {
        "_id": dispatch_id,
        "status": "dispatching",
        "claim_token": token,
        "$expr": {
            "$eq": [
                "$$ROOT",
                {"$literal": document},
            ],
        },
    }

    try:

        receipt = ControlledLiveResendProvider().send(
            message
        )

        require(
            receipt.provider == "resend"
            and receipt.status == "accepted"
            and receipt.simulated is False
            and receipt.org_id == message.org_id
            and receipt.notification_id
            == message.notification_id
            and receipt.idempotency_key
            == message.idempotency_key,
            "Invalid live acceptance receipt",
        )

    except Exception:

        result = collection.update_one(
            guard,
            {
                "$set": {
                    "status": "needs_review",
                    "review_reason":
                        "dispatch_outcome_requires_review",
                    "claim_token": None,
                    "updated_at": now(),
                },
            },
        )

        require(
            result.modified_count == 1,
            "Dispatch failure persistence conflict",
        )

        return {
            "dispatched": False,
            "status": "needs_review",
            "reason": "manual_review_required",
        }

    result = collection.update_one(
        guard,
        {
            "$set": {
                "status": "accepted",
                "claim_token": None,
                "provider": receipt.provider,
                "provider_message_id":
                    receipt.provider_message_id,
                "accepted_at": receipt.recorded_at,
                "updated_at": now(),
            },
        },
    )

    require(
        result.modified_count == 1,
        "Acceptance persistence conflict. Do not retry.",
    )

    return {
        "dispatched": True,
        "status": "accepted",
        "provider_message_id":
            receipt.provider_message_id,
    }
