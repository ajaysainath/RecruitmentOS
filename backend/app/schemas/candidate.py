
from datetime import datetime
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    EmailStr,
    Field,
    StringConstraints,
    model_validator,
)

CandidateStatus = Literal[
    "applied",
    "shortlisted",
    "interview",
    "selected",
    "on_hold",
    "rejected",
]

STATUSES: tuple[str, ...] = (
    "applied",
    "shortlisted",
    "interview",
    "selected",
    "on_hold",
    "rejected",
)

Name = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=1,
        max_length=150,
    ),
]

Skill = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=1,
        max_length=100,
    ),
]


class CandidateCreate(BaseModel):
    name: Name
    email: EmailStr
    phone: str | None = Field(default=None, max_length=30)
    status: CandidateStatus = "applied"
    source: str | None = Field(default=None, max_length=100)
    notes: str | None = Field(default=None, max_length=2000)

    # Screening information
    skills: list[Skill] = Field(default_factory=list, max_length=50)
    experience_years: float | None = Field(default=None, ge=0, le=60)
    qualification: str | None = Field(default=None, max_length=150)
    location: str | None = Field(default=None, max_length=150)


class CandidateUpdate(BaseModel):
    name: Name | None = None
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=30)
    status: CandidateStatus | None = None
    source: str | None = Field(default=None, max_length=100)
    notes: str | None = Field(default=None, max_length=2000)

    # Screening information
    skills: list[Skill] | None = Field(default=None, max_length=50)
    experience_years: float | None = Field(default=None, ge=0, le=60)
    qualification: str | None = Field(default=None, max_length=150)
    location: str | None = Field(default=None, max_length=150)

    @model_validator(mode="after")
    def required_fields_cannot_be_null(self) -> "CandidateUpdate":
        for field in ("name", "email", "status", "skills"):
            if (
                field in self.model_fields_set
                and getattr(self, field) is None
            ):
                raise ValueError(f"{field} cannot be null")
        return self


class StatusChange(BaseModel):
    status: str
    at: datetime
    by: str


class CandidateOut(BaseModel):
    id: str
    name: str
    email: EmailStr
    phone: str | None
    status: str
    source: str | None
    notes: str | None

    skills: list[str] = Field(default_factory=list)
    experience_years: float | None = None
    qualification: str | None = None
    location: str | None = None

    status_history: list[StatusChange]
    created_at: datetime
    updated_at: datetime


class CandidateList(BaseModel):
    items: list[CandidateOut]
    total: int
    page: int
    page_size: int


class CandidateStats(BaseModel):
    total: int
    by_status: dict[str, int]
