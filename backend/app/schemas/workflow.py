
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, model_validator


WorkflowStatus = Literal["draft", "active", "paused"]

WorkflowEvent = Literal[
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


class WorkflowRule(BaseModel):
    event: WorkflowEvent
    template_id: str = Field(min_length=24, max_length=24)


class WorkflowCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    job_id: str = Field(min_length=24, max_length=24)
    rules: list[WorkflowRule] = Field(
        default_factory=list,
        max_length=10,
    )

    @model_validator(mode="after")
    def validate_rules(self):
        events = [rule.event for rule in self.rules]

        if len(events) != len(set(events)):
            raise ValueError(
                "Each recruitment event can have only one template"
            )

        return self


class WorkflowOut(WorkflowCreate):
    id: str
    status: WorkflowStatus
    created_at: datetime
    updated_at: datetime


class WorkflowList(BaseModel):
    items: list[WorkflowOut]
    total: int
