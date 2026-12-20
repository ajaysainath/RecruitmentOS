
from datetime import datetime, timezone
from uuid import UUID

import httpx

from app.core.email_config import EmailSettings

from app.services.email_provider import (
    EmailMessage,
    EmailDeliveryReceipt,
    EmailProviderError,
    EmailDeliveryDisabled,
    InvalidEmailMessage,
    normalize_address,
)


RESEND_ENDPOINT = "https://api.resend.com/emails"


class ProviderRejectedRequest(EmailProviderError):
    pass


class ProviderRateLimited(EmailProviderError):
    pass


class ProviderDeliveryUncertain(EmailProviderError):
    pass


class ProviderIdempotencyConflict(EmailProviderError):
    pass


def validate_adapter_configuration(settings):

    from pydantic import ValidationError

    if not isinstance(settings, EmailSettings):

        raise EmailDeliveryDisabled(
            "Validated email configuration required"
        )

    validated = None

    try:

        validated = EmailSettings.model_validate(
            settings.model_dump()
        )

    except ValidationError:

        pass

    if validated is None:

        raise EmailDeliveryDisabled(
            "Provider configuration failed revalidation"
        )

    if (
        validated.provider != "resend"
        or validated.mode != "controlled_test"
        or validated.real_delivery_enabled is not True
    ):

        raise EmailDeliveryDisabled(
            "Provider configuration is not authorized"
        )

    if (
        validated.api_key is None
        or not validated.api_key.get_secret_value()
        .startswith("re_fake_")
    ):

        raise EmailDeliveryDisabled(
            "Simulation requires synthetic credentials"
        )

    return validated


def validate_adapter_message(message):

    if not isinstance(message, EmailMessage):

        raise InvalidEmailMessage(
            "Validated email message required"
        )

    return EmailMessage(
        notification_id=message.notification_id,
        org_id=message.org_id,
        recipient_email=message.recipient_email,
        subject=message.subject,
        body=message.body,
    )


class ResendEmailProvider:

    def __init__(
        self,
        settings: EmailSettings,
        *,
        transport: httpx.MockTransport,
    ):

        if type(transport) is not httpx.MockTransport:

            raise EmailDeliveryDisabled(
                "Live HTTP transport is not enabled"
            )

        self._settings = validate_adapter_configuration(
            settings
        )

        self._transport = transport

    def send(
        self,
        message: EmailMessage,
    ) -> EmailDeliveryReceipt:

        if not isinstance(message, EmailMessage):

            raise InvalidEmailMessage(
                "Validated email message required"
            )

        message = validate_adapter_message(message)

        settings = validate_adapter_configuration(
            self._settings
        )

        if type(self._transport) is not httpx.MockTransport:
            raise EmailDeliveryDisabled(
                "Live HTTP transport is not enabled"
            )

        if (
            settings.provider != "resend"
            or settings.mode != "controlled_test"
            or settings.real_delivery_enabled is not True
        ):

            raise EmailDeliveryDisabled(
                "Provider delivery is disabled"
            )

        if not settings.recipient_permitted(
            message.recipient_email
        ):

            raise EmailDeliveryDisabled(
                "Recipient is not authorized"
            )

        if settings.api_key is None:

            raise EmailDeliveryDisabled(
                "Provider credentials unavailable"
            )

        sender = normalize_address(
            settings.sender_email
        )

        payload = {
            "from": (
                f"{settings.sender_name} <{sender}>"
            ),
            "to": [
                message.recipient_email,
            ],
            "subject": message.subject,
            "text": message.body,
        }

        headers = {
            "Authorization": (
                "Bearer "
                + settings.api_key.get_secret_value()
            ),
            "Content-Type": "application/json",
            "Idempotency-Key": (
                message.idempotency_key
            ),
        }

        response = None

        try:

            with httpx.Client(
                transport=self._transport,
                timeout=settings.timeout_seconds,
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
                "Provider request outcome is unknown"
            )

        status = response.status_code

        if status == 429:

            raise ProviderRateLimited(
                "Provider rate limit reached"
            )

        if status == 409:

            raise ProviderIdempotencyConflict(
                "Provider idempotency conflict requires review"
            )

        if status in {
            400,
            401,
            403,
            404,
            405,
            413,
            415,
            422,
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

                candidate_id = data.get("id")

                if isinstance(candidate_id, str):

                    parsed_id = UUID(candidate_id)

                    if str(parsed_id) == candidate_id:

                        provider_message_id = candidate_id

        except (
            ValueError,
            TypeError,
            AttributeError,
        ):

            pass

        if provider_message_id is None:

            raise ProviderDeliveryUncertain(
                "Provider acceptance receipt unavailable"
            )

        return EmailDeliveryReceipt(
            notification_id=message.notification_id,
            org_id=message.org_id,
            provider="resend",
            provider_message_id=provider_message_id,
            idempotency_key=message.idempotency_key,
            status="simulated",
            recorded_at=datetime.now(timezone.utc),
            simulated=True,
        )
