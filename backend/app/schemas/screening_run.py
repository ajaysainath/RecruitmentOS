
from typing import Literal

from pydantic import BaseModel


class StoredScreeningItem(BaseModel):
    application_id: str
    candidate_id: str
    outcome: Literal[
        "eligible",
        "ineligible",
        "needs_review",
    ]
    screening_result_id: str
    newly_created: bool


class StoredScreeningResponse(BaseModel):
    job_id: str
    total: int
    eligible: int
    ineligible: int
    needs_review: int
    newly_created: int
    reused: int
    results: list[StoredScreeningItem]
