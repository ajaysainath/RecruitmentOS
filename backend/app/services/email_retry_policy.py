
from dataclasses import dataclass
from datetime import datetime, timezone, timedelta
from typing import Literal

from app.services.email_provider import (
    EmailDeliveryDisabled,
    InvalidEmailMessage,
)

from app.services.resend_email_provider import (
    ProviderRejectedRequest,
    ProviderRateLimited,
    ProviderDeliveryUncertain,
    ProviderIdempotencyConflict,
)


MAX_DELIVERY_ATTEMPTS = 5

BASE_RETRY_SECONDS = 60

MAX_RETRY_SECONDS = 900

MAX_RETRY_WINDOW_SECONDS = 3600


class RetryPolicyError(Exception):
    pass


@dataclass(frozen=True, slots=True)
class RetryDecision:

    status: Literal[
        "retry_scheduled",
        "failed_permanent",
        "needs_review",
    ]

    reason: str

    retry_allowed: bool

    next_retry_at: datetime | None

    attempt_count: int


def validate_timestamp(value):

    if (
        not isinstance(value, datetime)
        or value.tzinfo is None
        or value.utcoffset() is None
    ):

        raise RetryPolicyError(
            "Timezone-aware timestamp required"
        )

    return value.astimezone(timezone.utc)


def calculate_retry_delay(attempt_count):

    if (
        type(attempt_count) is not int
        or not 1 <= attempt_count <= MAX_DELIVERY_ATTEMPTS
    ):

        raise RetryPolicyError(
            "Invalid delivery attempt count"
        )

    return min(
        BASE_RETRY_SECONDS
        * (2 ** (attempt_count - 1)),
        MAX_RETRY_SECONDS,
    )


def classify_delivery_failure(
    error,
    attempt_count,
    first_attempt_at,
    *,
    current_time=None,
):

    calculate_retry_delay(attempt_count)

    if not isinstance(error, Exception):

        raise RetryPolicyError(
            "Valid delivery exception required"
        )

    first_attempt_at = validate_timestamp(
        first_attempt_at
    )

    timestamp = validate_timestamp(
        current_time
        if current_time is not None
        else datetime.now(timezone.utc)
    )

    if first_attempt_at > timestamp:

        raise RetryPolicyError(
            "Invalid delivery attempt chronology"
        )

    def decision(
        status,
        reason,
        retry_allowed=False,
        next_retry_at=None,
    ):

        return RetryDecision(
            status=status,
            reason=reason,
            retry_allowed=retry_allowed,
            next_retry_at=next_retry_at,
            attempt_count=attempt_count,
        )

    if isinstance(
        error,
        ProviderIdempotencyConflict,
    ):

        return decision(
            "needs_review",
            "provider_idempotency_conflict",
        )

    if isinstance(
        error,
        ProviderDeliveryUncertain,
    ):

        return decision(
            "needs_review",
            "provider_delivery_outcome_unknown",
        )

    if isinstance(
        error,
        EmailDeliveryDisabled,
    ):

        return decision(
            "needs_review",
            "delivery_configuration_blocked",
        )

    if isinstance(
        error,
        InvalidEmailMessage,
    ):

        return decision(
            "failed_permanent",
            "invalid_email_message",
        )

    if isinstance(
        error,
        ProviderRejectedRequest,
    ):

        return decision(
            "failed_permanent",
            "provider_request_rejected",
        )

    if isinstance(
        error,
        ProviderRateLimited,
    ):

        if attempt_count >= MAX_DELIVERY_ATTEMPTS:

            return decision(
                "needs_review",
                "retry_attempt_limit_reached",
            )

        delay = calculate_retry_delay(
            attempt_count
        )

        next_retry_at = timestamp + timedelta(
            seconds=delay
        )

        deadline = first_attempt_at + timedelta(
            seconds=MAX_RETRY_WINDOW_SECONDS
        )

        if next_retry_at >= deadline:

            return decision(
                "needs_review",
                "retry_window_exhausted",
            )

        return decision(
            "retry_scheduled",
            "provider_rate_limited",
            retry_allowed=True,
            next_retry_at=next_retry_at,
        )

    return decision(
        "needs_review",
        "unexpected_delivery_failure",
    )
