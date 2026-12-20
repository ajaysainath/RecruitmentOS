
import os
import logging

from datetime import datetime, timezone
from uuid import UUID

import httpx

from app.services.email_provider import (
    EmailDeliveryReceipt,
    EmailDeliveryDisabled,
    normalize_address,
)

from app.services.resend_email_provider import (
    RESEND_ENDPOINT,
    ProviderRejectedRequest,
    ProviderRateLimited,
    ProviderDeliveryUncertain,
    ProviderIdempotencyConflict,
    validate_adapter_message,
)


logger = logging.getLogger(__name__)

ENV_PREFIX = "RECRUITMENTOS_LIVE_TEST_"

TEST_SUBJECT = "RecruitmentOS - Controlled Email Test"

TEST_BODY = (
    "Hello Ajay,\n\n"
    "This is a controlled email delivery test "
    "from RecruitmentOS.\n\n"
    "No recruitment decision or candidate data "
    "is associated with this message.\n\n"
    "Regards,\n"
    "RecruitmentOS"
)


def require(condition, message):

    if not condition:

        raise EmailDeliveryDisabled(message)


def load_live_configuration():

    require(
        os.getenv(ENV_PREFIX + "ENABLED") == "1",
        "Controlled live delivery is disabled",
    )

    key = os.getenv(
        ENV_PREFIX + "API_KEY",
        "",
    )

    require(
        key.startswith("re_")
        and not key.startswith("re_fake_")
        and 10 <= len(key) <= 512
        and key.isascii()
        and all(33 <= ord(c) <= 126 for c in key),
        "Invalid live provider credentials",
    )

    sender = normalize_address(
        os.getenv(ENV_PREFIX + "SENDER", "")
    )

    recipient = normalize_address(
        os.getenv(ENV_PREFIX + "RECIPIENT", "")
    )

    require(
        sender == "onboarding@resend.dev",
        "Only the controlled testing sender is permitted",
    )

    return key, sender, recipient


class ControlledLiveResendProvider:

    def send(self, message):

        message = validate_adapter_message(message)

        key, sender, recipient = (
            load_live_configuration()
        )

        require(
            message.recipient_email == recipient,
            "Recipient is not authorized",
        )

        require(
            message.subject == TEST_SUBJECT
            and message.body == TEST_BODY,
            "Only synthetic test content is permitted",
        )

        payload = {
            "from": f"RecruitmentOS <{sender}>",
            "to": [recipient],
            "subject": message.subject,
            "text": message.body,
        }

        headers = {
            "Authorization": "Bearer " + key,
            "Content-Type": "application/json",
            "Idempotency-Key": (
                message.idempotency_key
            ),
        }

        response = None

        try:

            with httpx.Client(
                transport=httpx.HTTPTransport(
                    retries=0,
                    verify=True,
                    trust_env=False,
                ),
                timeout=15.0,
                follow_redirects=False,
                trust_env=False,
            ) as client:

                response = client.post(
                    RESEND_ENDPOINT,
                    json=payload,
                    headers=headers,
                )

        except httpx.HTTPError:

            pass

        if response is None:

            raise ProviderDeliveryUncertain(
                "Live request outcome is unknown"
            )

        status = response.status_code

        if status == 429:

            raise ProviderRateLimited(
                "Provider rate limit reached"
            )

        if status == 409:

            raise ProviderIdempotencyConflict(
                "Provider conflict requires review"
            )

        if status in {
            400, 401, 403, 404,
            405, 413, 415, 422,
        }:

            raise ProviderRejectedRequest(
                f"Provider rejected request: HTTP {status}"
            )

        if status not in {200, 201}:

            raise ProviderDeliveryUncertain(
                f"Unexpected provider response: HTTP {status}"
            )

        provider_message_id = None

        try:

            data = response.json()

            if isinstance(data, dict):

                candidate = data.get("id")

                if isinstance(candidate, str):

                    parsed = UUID(candidate)

                    if (
                        str(parsed) == candidate
                        and parsed.int != 0
                    ):

                        provider_message_id = candidate

        except (ValueError, TypeError):

            pass

        if provider_message_id is None:

            raise ProviderDeliveryUncertain(
                "Valid acceptance receipt unavailable"
            )

        return EmailDeliveryReceipt(
            notification_id=message.notification_id,
            org_id=message.org_id,
            provider="resend",
            provider_message_id=provider_message_id,
            idempotency_key=message.idempotency_key,
            status="accepted",
            recorded_at=datetime.now(timezone.utc),
            simulated=False,
        )
