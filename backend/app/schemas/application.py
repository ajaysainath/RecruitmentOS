
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

ApplicationStatus = Literal[
    "applied",
    "shortlisted",
    "interview",
    "selected",
    "on_hold",
    "rejected",
]


class ApplicationCreate(BaseModel):
    job_id: str = Field(min_length=24, max_length=24)
    candidate_id: str = Field(min_length=24, max_length=24)


class ApplicationOut(BaseModel):
    id: str
    job_id: str
    candidate_id: str
    status: ApplicationStatus
    created_at: datetime
    updated_at: datetime


class ApplicationList(BaseModel):
    items: list[ApplicationOut]
    total: int


class ScreeningPreviewItem(BaseModel):
    application_id: str
    candidate_id: str
    candidate_name: str
    outcome: Literal["eligible", "ineligible", "needs_review"]
    checks: list[dict]


class BatchScreeningPreview(BaseModel):
    job_id: str
    total: int
    eligible: int
    ineligible: int
    needs_review: int
    results: list[ScreeningPreviewItem]
