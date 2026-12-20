
from dataclasses import dataclass
from datetime import datetime, timezone
from uuid import UUID
import re

from app.services.email_webhook_security import (
    VerifiedEmailEvent,
    SUPPORTED_EVENTS,
)


class DeliveryTrackingError(Exception):
    pass


EVENT_STATUS = {
    "email.sent": "sent",
    "email.delivered": "delivered",
    "email.delivery_delayed": "delayed",
    "email.bounced": "bounced",
    "email.complained": "complained",
    "email.failed": "failed",
    "email.suppressed": "suppressed",
}


@dataclass(frozen=True, slots=True)
class TrackingDecision:

    status: str

    observed_statuses: tuple[str, ...]

    event_count: int

    latest_event_at: datetime | None

    requires_review: bool

    complaint_detected: bool

    simulated: bool = True


def require(condition, message):

    if not condition:

        raise DeliveryTrackingError(message)


def validate_provider_id(value):

    require(
        isinstance(value, str),
        "Invalid provider message identity",
    )

    try:

        parsed = UUID(value)

    except (ValueError, TypeError):

        raise DeliveryTrackingError(
            "Invalid provider message identity"
        ) from None

    require(
        str(parsed) == value
        and parsed.int != 0,
        "Noncanonical provider message identity",
    )


def validate_timestamp(value):

    require(
        isinstance(value, datetime)
        and value.tzinfo is not None
        and value.utcoffset() is not None,
        "Timezone-aware event timestamp required",
    )

    return value.astimezone(timezone.utc)


def validate_event(
    event,
    provider_message_id,
    accepted_at,
):

    require(
        type(event) is VerifiedEmailEvent,
        "Validated event object required",
    )

    require(
        event.provider == "resend"
        and event.simulated is True,
        "Only simulated Resend events permitted",
    )

    require(
        event.provider_message_id
        == provider_message_id,
        "Provider message identity mismatch",
    )

    require(
        isinstance(event.event_type, str)
        and event.event_type in SUPPORTED_EVENTS
        and event.event_type in EVENT_STATUS,
        "Unsupported tracking event",
    )

    require(
        isinstance(event.event_id, str)
        and re.fullmatch(
            r"msg_[A-Za-z0-9_-]{1,120}",
            event.event_id,
        ) is not None,
        "Invalid event identity",
    )

    require(
        isinstance(event.payload_fingerprint, str)
        and re.fullmatch(
            r"[a-f0-9]{64}",
            event.payload_fingerprint,
        ) is not None,
        "Invalid event fingerprint",
    )

    occurred_at = validate_timestamp(
        event.occurred_at
    )

    require(
        occurred_at >= accepted_at,
        "Event predates provider acceptance",
    )

    return occurred_at


def reconcile_delivery_status(
    provider_message_id,
    accepted_at,
    events,
):

    validate_provider_id(
        provider_message_id
    )

    accepted_at = validate_timestamp(
        accepted_at
    )

    require(
        isinstance(events, (list, tuple))
        and len(events) <= 1000,
        "Invalid tracking event collection",
    )

    unique_events = {}

    observed = set()

    latest_event_at = None

    for event in events:

        occurred_at = validate_event(
            event,
            provider_message_id,
            accepted_at,
        )

        previous = unique_events.get(
            event.event_id
        )

        if previous is not None:

            require(
                previous == event,
                "Conflicting webhook event identity",
            )

            continue

        unique_events[event.event_id] = event

        observed.add(
            EVENT_STATUS[event.event_type]
        )

        if (
            latest_event_at is None
            or occurred_at > latest_event_at
        ):

            latest_event_at = occurred_at

    failure_statuses = observed.intersection({
        "bounced",
        "failed",
        "suppressed",
    })

    complaint_detected = (
        "complained" in observed
    )

    conflicting = (
        len(failure_statuses) > 1
        or (
            "delivered" in observed
            and bool(failure_statuses)
        )
        or (
            complaint_detected
            and bool(failure_statuses)
        )
    )

    if conflicting:

        status = "needs_review"

    elif complaint_detected:

        status = "complained"

    elif "bounced" in observed:

        status = "bounced"

    elif "failed" in observed:

        status = "failed"

    elif "suppressed" in observed:

        status = "suppressed"

    elif "delivered" in observed:

        status = "delivered"

    elif "delayed" in observed:

        status = "delayed"

    elif "sent" in observed:

        status = "sent"

    else:

        status = "accepted"

    return TrackingDecision(
        status=status,
        observed_statuses=tuple(
            sorted(observed)
        ),
        event_count=len(unique_events),
        latest_event_at=latest_event_at,
        requires_review=(
            conflicting or complaint_detected
        ),
        complaint_detected=complaint_detected,
        simulated=True,
    )
