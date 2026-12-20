
from typing import Literal

from pydantic import (
    SecretStr,
    ValidationError,
    Field,
    model_validator,
)

from pydantic_settings import (
    BaseSettings,
    SettingsConfigDict,
)

from app.services.email_provider import (
    normalize_address,
    InvalidEmailMessage,
)


class EmailSettings(BaseSettings):

    model_config = SettingsConfigDict(
        env_prefix="RECRUITMENTOS_EMAIL_",
        extra="ignore",
        case_sensitive=False,
        frozen=True,
        hide_input_in_errors=True,
    )

    provider: Literal[
        "sandbox",
        "mock",
        "resend",
    ] = "sandbox"

    mode: Literal[
        "mock",
        "controlled_test",
    ] = "mock"

    real_delivery_enabled: bool = False

    api_key: SecretStr | None = Field(
        default=None,
        repr=False,
    )

    sender_email: str = ""

    sender_name: str = "RecruitmentOS"

    allowed_recipients: str = ""

    timeout_seconds: int = Field(
        default=15,
        ge=1,
        le=30,
    )

    max_batch_size: int = Field(
        default=1,
        ge=1,
        le=10,
    )

    @property
    def recipient_allowlist(self) -> frozenset[str]:

        addresses = [
            item.strip()
            for item in self.allowed_recipients.split(",")
            if item.strip()
        ]

        return frozenset(
            normalize_address(address)
            for address in addresses
        )

    @model_validator(mode="after")
    def validate_delivery_configuration(self):

        if (
            not self.sender_name.strip()
            or len(self.sender_name) > 100
            or any(
                char in self.sender_name
                for char in '<>"\\,;'
            )
            or any(
                ord(char) < 32 or ord(char) == 127
                for char in self.sender_name
            )
        ):

            raise ValueError("Invalid sender name")

        try:

            if self.sender_email:

                normalize_address(self.sender_email)

            self.recipient_allowlist

        except InvalidEmailMessage:

            raise ValueError(
                "Invalid configured email address"
            ) from None

        if self.mode == "mock":

            if self.real_delivery_enabled:

                raise ValueError(
                    "Real delivery cannot be enabled in mock mode"
                )

            if self.provider not in {
                "sandbox",
                "mock",
            }:

                raise ValueError(
                    "Mock mode requires a simulated provider"
                )

            return self

        if self.provider != "resend":

            raise ValueError(
                "Controlled testing requires Resend"
            )

        if not self.real_delivery_enabled:

            raise ValueError(
                "Explicit real delivery permission required"
            )

        if self.api_key is None:

            raise ValueError(
                "Provider credentials required"
            )

        key = self.api_key.get_secret_value()

        if (
            not key.startswith("re_")
            or len(key) < 10
            or any(char.isspace() for char in key)
        ):

            raise ValueError(
                "Invalid provider credential format"
            )

        if not self.sender_email:

            raise ValueError(
                "Sender email required"
            )

        if not self.recipient_allowlist:

            raise ValueError(
                "Recipient allowlist required"
            )

        if len(self.recipient_allowlist) > 5:

            raise ValueError(
                "Maximum five controlled test recipients"
            )

        if self.max_batch_size != 1:

            raise ValueError(
                "Controlled testing requires single-message batches"
            )

        return self

    def recipient_permitted(
        self,
        recipient_email: str,
    ) -> bool:

        if (
            self.mode != "controlled_test"
            or not self.real_delivery_enabled
        ):

            return False

        try:

            recipient = normalize_address(
                recipient_email
            )

        except InvalidEmailMessage:

            return False

        return recipient in self.recipient_allowlist

    def safe_summary(self) -> dict:

        return {
            "provider": self.provider,
            "mode": self.mode,
            "real_delivery_enabled": (
                self.real_delivery_enabled
            ),
            "credentials_configured": (
                self.api_key is not None
            ),
            "sender_configured": bool(
                self.sender_email
            ),
            "allowed_recipient_count": len(
                self.recipient_allowlist
            ),
            "timeout_seconds": self.timeout_seconds,
            "max_batch_size": self.max_batch_size,
        }


class EmailConfigurationError(RuntimeError):
    pass


def get_email_settings() -> EmailSettings:

    try:

        return EmailSettings()

    except ValidationError:

        pass

    raise EmailConfigurationError(
        "Invalid email configuration. "
        "Review provider settings securely."
    )
