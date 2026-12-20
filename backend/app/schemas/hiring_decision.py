
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    Field,
    field_validator,
)


HiringDecisionType = Literal[
    "selected",
    "rejected",
]


class HiringDecisionCreate(BaseModel):

    request_id: UUID

    decision: HiringDecisionType

    expected_interview_id: str = Field(
        min_length=24,
        max_length=24,
    )

    expected_interview_revision: int = Field(
        ge=1,
    )

    reason: str = Field(
        min_length=10,
        max_length=3000,
    )

    @field_validator("reason")
    @classmethod
    def validate_reason(cls, value):

        value = value.strip()

        if len(value) < 10:
            raise ValueError(
                "Provide a meaningful hiring decision reason"
            )

        return value


class HiringDecisionOut(BaseModel):

    id: str

    application_id: str

    candidate_id: str

    job_id: str

    decision: HiringDecisionType

    previous_status: str

    final_status: HiringDecisionType

    interview_ids: list[str]

    evaluation_ids: list[str]

    total_rounds: int

    reason: str

    decided_by: str

    decided_at: datetime

    notification_status: str
