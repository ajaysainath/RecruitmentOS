
from datetime import datetime, timezone
from typing import Literal
from uuid import UUID
from urllib.parse import urlsplit

from pydantic import (
    BaseModel,
    Field,
    field_validator,
    model_validator,
)


InterviewMode = Literal[
    "online",
    "offline",
    "telephone",
]

InterviewStatus = Literal[
    "scheduled",
    "completed",
    "cancelled",
    "no_show",
]

InterviewRoundType = Literal[
    "technical",
    "hr",
    "managerial",
    "assessment",
    "custom",
]


class InterviewSchedule(BaseModel):

    request_id: UUID

    round_number: int = Field(
        ge=1,
        le=20,
    )

    round_name: str = Field(
        min_length=2,
        max_length=100,
    )

    round_type: InterviewRoundType

    mode: InterviewMode

    scheduled_at: datetime

    duration_minutes: int = Field(
        ge=15,
        le=480,
    )

    interviewer_name: str = Field(
        min_length=2,
        max_length=150,
    )

    meeting_link: str | None = Field(
        default=None,
        max_length=2000,
    )

    location: str | None = Field(
        default=None,
        max_length=500,
    )

    instructions: str = Field(
        default="",
        max_length=3000,
    )

    @field_validator(
        "round_name",
        "interviewer_name",
    )
    @classmethod
    def validate_required_text(cls, value):

        value = value.strip()

        if len(value) < 2:
            raise ValueError(
                "Provide a meaningful value"
            )

        return value

    @field_validator("scheduled_at")
    @classmethod
    def validate_schedule(cls, value):

        if (
            value.tzinfo is None
            or value.utcoffset() is None
        ):
            raise ValueError(
                "Interview time must include a timezone"
            )

        return value.astimezone(timezone.utc)

    @model_validator(mode="after")
    def validate_interview_mode(self):

        if self.mode == "online":

            if not self.meeting_link:
                raise ValueError(
                    "Online interviews require a meeting link"
                )

            parsed = urlsplit(self.meeting_link)

            if (
                parsed.scheme != "https"
                or not parsed.hostname
                or parsed.username
                or parsed.password
            ):
                raise ValueError(
                    "Provide a valid HTTPS meeting link"
                )

        elif self.meeting_link:
            raise ValueError(
                "Meeting links are only for online interviews"
            )

        if self.mode == "offline":

            if not self.location or not self.location.strip():
                raise ValueError(
                    "Offline interviews require a location"
                )

        return self


class InterviewOut(BaseModel):

    id: str

    application_id: str

    job_id: str

    candidate_id: str

    round_number: int

    round_name: str

    round_type: InterviewRoundType

    mode: InterviewMode

    scheduled_at: datetime

    duration_minutes: int

    interviewer_name: str

    meeting_link: str | None = None

    location: str | None = None

    instructions: str

    status: InterviewStatus

    revision: int

    scheduled_by: str

    created_at: datetime

    updated_at: datetime

    notification_status: str


class InterviewList(BaseModel):

    items: list[InterviewOut]

    total: int


class InterviewReschedule(InterviewSchedule):

    expected_revision: int = Field(ge=1)

    reason: str = Field(
        min_length=10,
        max_length=1000,
    )

    @field_validator("reason")
    @classmethod
    def validate_reason(cls, value):

        value = value.strip()

        if len(value) < 10:
            raise ValueError(
                "Provide a meaningful reason"
            )

        return value


class InterviewCancellation(BaseModel):

    request_id: UUID

    expected_revision: int = Field(ge=1)

    reason: str = Field(
        min_length=10,
        max_length=1000,
    )

    @field_validator("reason")
    @classmethod
    def validate_reason(cls, value):

        value = value.strip()

        if len(value) < 10:
            raise ValueError(
                "Provide a meaningful cancellation reason"
            )

        return value


InterviewOutcome = Literal[
    "passed",
    "failed",
    "needs_review",
    "no_show",
]


class InterviewEvaluation(BaseModel):

    request_id: UUID

    expected_revision: int = Field(ge=1)

    outcome: InterviewOutcome

    score: float | None = Field(
        default=None,
        ge=0,
        le=100,
    )

    feedback: str = Field(
        min_length=10,
        max_length=5000,
    )

    @field_validator("feedback")
    @classmethod
    def validate_feedback(cls, value):

        value = value.strip()

        if len(value) < 10:
            raise ValueError(
                "Provide meaningful interview feedback"
            )

        return value

    @model_validator(mode="after")
    def validate_outcome(self):

        if (
            self.outcome == "no_show"
            and self.score is not None
        ):
            raise ValueError(
                "No-show candidates cannot receive a score"
            )

        return self
