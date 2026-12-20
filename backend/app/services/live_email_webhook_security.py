
import os
import re
import json
import base64

from datetime import datetime, timezone
from hashlib import sha256
from uuid import UUID

from svix.webhooks import (
    Webhook,
    WebhookVerificationError,
)

from app.services.email_webhook_security import (
    MAX_WEBHOOK_BYTES,
    MAX_TIMESTAMP_SKEW_SECONDS,
    SUPPORTED_EVENTS,
    VerifiedEmailEvent,
    WebhookSecurityError,
    reject_duplicate_keys,
    reject_json_constant,
    require,
)


WEBHOOK_SECRET_ENV = (
    "RECRUITMENTOS_LIVE_WEBHOOK_SECRET"
)

WEBHOOK_ENABLED_ENV = (
    "RECRUITMENTOS_LIVE_WEBHOOK_ENABLED"
)


def load_live_webhook_secret():

    require(
        os.getenv(WEBHOOK_ENABLED_ENV) == "1",
        "Live webhook processing is disabled",
    )

    secret = os.getenv(
        WEBHOOK_SECRET_ENV,
        "",
    )

    require(
        isinstance(secret, str)
        and secret.startswith("whsec_")
        and len(secret) <= 256,
        "Invalid webhook signing configuration",
    )

    try:

        decoded = base64.b64decode(
            secret[6:],
            validate=True,
        )

    except (ValueError, TypeError):

        raise WebhookSecurityError(
            "Invalid webhook signing configuration"
        ) from None

    require(
        24 <= len(decoded) <= 64
        and not decoded.startswith(
            b"recruitmentos-test-"
        ),
        "Invalid live signing secret",
    )

    return secret


def verify_live_webhook(raw_body, headers):

    secret = load_live_webhook_secret()

    require(
        type(raw_body) is bytes
        and 0 < len(raw_body) <= MAX_WEBHOOK_BYTES,
        "Invalid webhook body",
    )

    require(
        isinstance(headers, dict)
        and len(headers) <= 50,
        "Invalid webhook headers",
    )

    normalized = {}

    for name, value in headers.items():

        require(
            isinstance(name, str)
            and isinstance(value, str),
            "Invalid webhook header",
        )

        key = name.lower()

        require(
            key not in normalized,
            "Duplicate webhook header",
        )

        normalized[key] = value

    event_id = normalized.get("svix-id")

    timestamp_header = normalized.get(
        "svix-timestamp"
    )

    signature = normalized.get(
        "svix-signature"
    )

    require(
        isinstance(event_id, str)
        and re.fullmatch(
            r"msg_[A-Za-z0-9_-]{1,120}",
            event_id,
        ) is not None,
        "Invalid webhook event identity",
    )

    require(
        isinstance(timestamp_header, str)
        and re.fullmatch(
            r"[0-9]{1,12}",
            timestamp_header,
        ) is not None,
        "Invalid webhook timestamp",
    )

    require(
        isinstance(signature, str)
        and signature.isascii()
        and 0 < len(signature) <= 4096
        and "\r" not in signature
        and "\n" not in signature,
        "Invalid webhook signature",
    )

    timestamp = int(timestamp_header)

    current_timestamp = int(
        datetime.now(timezone.utc).timestamp()
    )

    require(
        abs(current_timestamp - timestamp)
        <= MAX_TIMESTAMP_SKEW_SECONDS,
        "Webhook timestamp outside permitted window",
    )

    try:

        Webhook(secret).verify(
            raw_body,
            {
                "svix-id": event_id,
                "svix-timestamp": timestamp_header,
                "svix-signature": signature,
            },
        )

    except (
        WebhookVerificationError,
        ValueError,
        TypeError,
        UnicodeError,
        RecursionError,
        OverflowError,
    ):

        raise WebhookSecurityError(
            "Webhook verification failed"
        ) from None

    try:

        payload = json.loads(
            raw_body.decode("utf-8"),
            object_pairs_hook=reject_duplicate_keys,
            parse_constant=reject_json_constant,
        )

    except (
        ValueError,
        UnicodeError,
        RecursionError,
    ):

        raise WebhookSecurityError(
            "Invalid webhook JSON"
        ) from None

    require(
        isinstance(payload, dict),
        "Invalid webhook payload",
    )

    event_type = payload.get("type")

    require(
        isinstance(event_type, str)
        and event_type in SUPPORTED_EVENTS,
        "Unsupported webhook event",
    )

    data = payload.get("data")

    require(
        isinstance(data, dict),
        "Invalid webhook event data",
    )

    provider_message_id = data.get("email_id")

    require(
        isinstance(provider_message_id, str)
        and len(provider_message_id) == 36,
        "Invalid provider message identity",
    )

    try:

        parsed_id = UUID(provider_message_id)

    except (ValueError, TypeError):

        raise WebhookSecurityError(
            "Invalid provider message identity"
        ) from None

    require(
        str(parsed_id) == provider_message_id
        and parsed_id.int != 0,
        "Noncanonical provider message identity",
    )

    created_at = payload.get("created_at")

    require(
        isinstance(created_at, str)
        and 0 < len(created_at) <= 64,
        "Invalid event timestamp",
    )

    try:

        occurred_at = datetime.fromisoformat(
            created_at.replace("Z", "+00:00")
        )

        require(
            occurred_at.tzinfo is not None
            and occurred_at.utcoffset() is not None,
            "Timezone-aware event timestamp required",
        )

        occurred_at = occurred_at.astimezone(
            timezone.utc
        )

        event_timestamp = occurred_at.timestamp()

    except (
        ValueError,
        OverflowError,
        OSError,
    ):

        raise WebhookSecurityError(
            "Invalid event timestamp"
        ) from None

    require(
        event_timestamp
        <= timestamp + MAX_TIMESTAMP_SKEW_SECONDS
        and event_timestamp
        <= current_timestamp + MAX_TIMESTAMP_SKEW_SECONDS,
        "Event timestamp is in the future",
    )

    return VerifiedEmailEvent(
        event_id=event_id,
        event_type=event_type,
        provider="resend",
        provider_message_id=provider_message_id,
        occurred_at=occurred_at,
        payload_fingerprint=sha256(
            raw_body
        ).hexdigest(),
        simulated=False,
    )
