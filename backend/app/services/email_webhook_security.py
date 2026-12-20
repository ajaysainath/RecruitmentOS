
import re
import json
import base64

from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
from uuid import UUID

from svix.webhooks import (
    Webhook,
    WebhookVerificationError,
)


MAX_WEBHOOK_BYTES = 262144

MAX_TIMESTAMP_SKEW_SECONDS = 300

SUPPORTED_EVENTS = frozenset({
    "email.sent",
    "email.delivered",
    "email.delivery_delayed",
    "email.bounced",
    "email.complained",
    "email.failed",
    "email.suppressed",
})


class WebhookSecurityError(Exception):
    pass


@dataclass(frozen=True, slots=True)
class VerifiedEmailEvent:

    event_id: str

    event_type: str

    provider: str

    provider_message_id: str

    occurred_at: datetime

    payload_fingerprint: str

    simulated: bool


def require(condition, message):

    if not condition:

        raise WebhookSecurityError(message)


def reject_duplicate_keys(pairs):

    result = {}

    for key, value in pairs:

        require(
            key not in result,
            "Duplicate webhook JSON key",
        )

        result[key] = value

    return result


def reject_json_constant(value):

    raise WebhookSecurityError(
        "Invalid webhook JSON constant"
    )


def verify_simulated_webhook(
    raw_body,
    headers,
    signing_secret,
):

    require(
        type(raw_body) is bytes
        and 0 < len(raw_body) <= MAX_WEBHOOK_BYTES,
        "Invalid webhook body",
    )

    require(
        isinstance(signing_secret, str)
        and signing_secret.startswith("whsec_")
        and len(signing_secret) <= 256,
        "Invalid webhook signing configuration",
    )

    try:

        decoded_secret = base64.b64decode(
            signing_secret[6:],
            validate=True,
        )

    except (ValueError, TypeError):

        raise WebhookSecurityError(
            "Invalid webhook signing configuration"
        ) from None

    require(
        len(decoded_secret) == 32
        and decoded_secret.startswith(
            b"recruitmentos-test-"
        ),
        "Only synthetic signing secrets permitted",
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

    verified = False

    try:

        Webhook(signing_secret).verify(
            raw_body,
            {
                "svix-id": event_id,
                "svix-timestamp": timestamp_header,
                "svix-signature": signature,
            },
        )

        verified = True

    except (
        WebhookVerificationError,
        ValueError,
        TypeError,
        UnicodeError,
    ):

        pass

    require(
        verified,
        "Webhook verification failed",
    )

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
        isinstance(provider_message_id, str),
        "Missing provider message identity",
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
        and len(created_at) <= 64,
        "Invalid event timestamp",
    )

    try:

        occurred_at = datetime.fromisoformat(
            created_at.replace("Z", "+00:00")
        )

    except ValueError:

        raise WebhookSecurityError(
            "Invalid event timestamp"
        ) from None

    require(
        occurred_at.tzinfo is not None
        and occurred_at.utcoffset() is not None,
        "Timezone-aware event timestamp required",
    )

    occurred_at = occurred_at.astimezone(
        timezone.utc
    )

    require(
        occurred_at.timestamp()
        <= timestamp + MAX_TIMESTAMP_SKEW_SECONDS,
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
        simulated=True,
    )
