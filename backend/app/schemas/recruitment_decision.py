
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator


DecisionType = Literal["shortlisted", "rejected"]


class RecruitmentDecisionCreate(BaseModel):
    decision: DecisionType

    screening_result_id: str = Field(
        min_length=24,
        max_length=24,
    )

    reason: str = Field(
        min_length=10,
        max_length=2000,
    )

    @field_validator("reason")
    @classmethod
    def validate_reason(cls, value: str) -> str:
        value = value.strip()

        if len(value) < 10:
            raise ValueError(
                "Provide a meaningful recruitment decision reason"
            )

        return value


class RecruitmentDecisionOut(BaseModel):
    decision_id: str
    application_id: str
    screening_result_id: str
    previous_status: str
    status: DecisionType
    screening_outcome: str
    reason: str
    decided_by: str
    decided_at: datetime
    notification_status: str
