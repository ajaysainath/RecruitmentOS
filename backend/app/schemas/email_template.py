
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator


TemplateType = Literal[
    "application_received",
    "shortlisted",
    "interview",
    "selected",
    "rejected",
    "interview_scheduled",
    "interview_rescheduled",
    "interview_cancelled",
    "hiring_selected",
    "hiring_rejected",
]


class EmailTemplateCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    template_type: TemplateType
    subject: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=10000)

    @field_validator("name", "subject", "body")
    @classmethod
    def reject_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("This field cannot be blank")
        return value.strip()


class EmailTemplateUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=100)
    subject: str | None = Field(default=None, min_length=1, max_length=200)
    body: str | None = Field(default=None, min_length=1, max_length=10000)
    is_active: bool | None = None

    @field_validator("name", "subject", "body")
    @classmethod
    def reject_blank(cls, value: str | None) -> str | None:
        if value is not None:
            if not value.strip():
                raise ValueError("This field cannot be blank")
            return value.strip()
        return value


class EmailTemplateOut(EmailTemplateCreate):
    id: str
    is_active: bool
    created_at: datetime
    updated_at: datetime


class EmailTemplateList(BaseModel):
    items: list[EmailTemplateOut]
    total: int


class EmailTemplatePreviewRequest(BaseModel):
    candidate_name: str = "Test Candidate"
    job_title: str = "Python Developer"
    company_name: str = "Example Company"
    interview_date: str = "20 December 2026"
    interview_time: str = "10:00 AM UTC"
    interview_duration: str = "60 minutes"
    interview_round: str = "Technical Round 1"
    interview_mode: str = "Online"
    interviewer_name: str = "Example Interviewer"
    meeting_link: str = "https://example.invalid/meeting"
    interview_location: str = "Example Office"
    interview_instructions: str = "Please join on time."


class EmailTemplatePreviewResponse(BaseModel):
    subject: str
    body: str
