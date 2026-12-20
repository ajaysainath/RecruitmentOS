
from datetime import datetime
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    Field,
    StringConstraints,
    model_validator,
)

JobStatus = Literal["draft", "active", "paused", "closed"]

RequiredText = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=150),
]


class ScreeningRules(BaseModel):
    required_skills: list[RequiredText] = Field(
        default_factory=list,
        max_length=30,
    )
    minimum_experience: float = Field(default=0, ge=0, le=60)
    maximum_experience: float | None = Field(default=None, ge=0, le=60)
    accepted_qualifications: list[RequiredText] = Field(
        default_factory=list,
        max_length=30,
    )
    eligible_locations: list[RequiredText] = Field(
        default_factory=list,
        max_length=30,
    )

    @model_validator(mode="after")
    def validate_experience(self):
        if (
            self.maximum_experience is not None
            and self.maximum_experience < self.minimum_experience
        ):
            raise ValueError(
                "Maximum experience cannot be below minimum experience"
            )
        return self


class JobCreate(BaseModel):
    title: RequiredText
    department: str | None = Field(default=None, max_length=150)
    location: str | None = Field(default=None, max_length=150)
    description: str | None = Field(default=None, max_length=10000)
    screening_rules: ScreeningRules = Field(
        default_factory=ScreeningRules
    )


class JobUpdate(BaseModel):
    title: RequiredText | None = None
    department: str | None = Field(default=None, max_length=150)
    location: str | None = Field(default=None, max_length=150)
    description: str | None = Field(default=None, max_length=10000)
    screening_rules: ScreeningRules | None = None
    status: JobStatus | None = None

    @model_validator(mode="after")
    def validate_required_fields(self):
        for field in ("title", "screening_rules", "status"):
            if (
                field in self.model_fields_set
                and getattr(self, field) is None
            ):
                raise ValueError(f"{field} cannot be null")
        return self


class JobOut(JobCreate):
    id: str
    status: JobStatus
    created_at: datetime
    updated_at: datetime


class JobList(BaseModel):
    items: list[JobOut]
    total: int
    page: int
    page_size: int
