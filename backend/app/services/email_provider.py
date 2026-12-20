
import re

from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
from typing import Protocol, Literal
from email_validator import validate_email, EmailNotValidError


class EmailProviderError(Exception):
    pass


class InvalidEmailMessage(EmailProviderError):
    pass


class EmailDeliveryDisabled(EmailProviderError):
    pass


def normalize_address(value: str) -> str:

    if not isinstance(value, str):
        raise InvalidEmailMessage("Invalid email address")

    if any(char in value for char in "\r\n\x00"):
        raise InvalidEmailMessage("Unsafe email address")

    try:

        result = validate_email(
            value,
            check_deliverability=False,
            allow_smtputf8=False,
            test_environment=True,
        )

        return result.normalized

    except EmailNotValidError:

        raise InvalidEmailMessage(
            "Invalid email address"
        ) from None


@dataclass(frozen=True, slots=True)
class EmailMessage:

    notification_id: str
    org_id: str
    recipient_email: str
    subject: str
    body: str

    def __post_init__(self):

        for value in (
            self.notification_id,
            self.org_id,
        ):

            if (
                not isinstance(value, str)
                or not re.fullmatch(
                    r"[a-f0-9]{24}",
                    value,
                )
            ):

                raise InvalidEmailMessage(
                    "Invalid message identity"
                )

        object.__setattr__(
            self,
            "recipient_email",
            normalize_address(self.recipient_email),
        )

        if (
            not isinstance(self.subject, str)
            or not self.subject.strip()
            or len(self.subject) > 200
            or any(
                ord(char) < 32 or ord(char) == 127
                for char in self.subject
            )
        ):

            raise InvalidEmailMessage(
                "Invalid email subject"
            )

        if (
            not isinstance(self.body, str)
            or not self.body.strip()
            or len(self.body) > 20000
            or "\x00" in self.body
        ):

            raise InvalidEmailMessage(
                "Invalid email body"
            )

    @property
    def idempotency_key(self) -> str:

        identity = (
            f"recruitmentos:v1:"
            f"{self.org_id}:"
            f"{self.notification_id}"
        )

        return sha256(
            identity.encode("utf-8")
        ).hexdigest()


@dataclass(frozen=True, slots=True)
class EmailDeliveryReceipt:

    notification_id: str
    org_id: str
    provider: str
    provider_message_id: str
    idempotency_key: str

    status: Literal[
        "simulated",
        "accepted",
    ]

    recorded_at: datetime

    simulated: bool


class EmailProvider(Protocol):

    def send(
        self,
        message: EmailMessage,
    ) -> EmailDeliveryReceipt:

        ...


class MockEmailProvider:

    def send(
        self,
        message: EmailMessage,
    ) -> EmailDeliveryReceipt:

        if not isinstance(message, EmailMessage):

            raise InvalidEmailMessage(
                "Validated email message required"
            )

        return EmailDeliveryReceipt(
            notification_id=message.notification_id,
            org_id=message.org_id,
            provider="mock",
            provider_message_id=(
                f"mock_{message.idempotency_key}"
            ),
            idempotency_key=message.idempotency_key,
            status="simulated",
            recorded_at=datetime.now(timezone.utc),
            simulated=True,
        )


class DisabledEmailProvider:

    def send(
        self,
        message: EmailMessage,
    ) -> EmailDeliveryReceipt:

        raise EmailDeliveryDisabled(
            "Real email delivery is disabled"
        )


def get_email_provider(
    provider_name: str = "sandbox",
) -> EmailProvider:

    if provider_name in (
        "sandbox",
        "mock",
    ):

        return MockEmailProvider()

    if provider_name in (
        "resend",
        "ses",
        "sendgrid",
    ):

        return DisabledEmailProvider()

    raise EmailDeliveryDisabled(
        "Unsupported email provider"
    )
