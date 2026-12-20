
from fastapi import APIRouter, Depends
from pymongo.database import Database

from app.db import get_db
from app.deps import OrgContext, require_role

from app.schemas.recruitment_decision import (
    RecruitmentDecisionCreate,
    RecruitmentDecisionOut,
)

from app.services.recruitment_decisions import (
    record_recruitment_decision,
    get_recruitment_decision,
)


router = APIRouter(
    prefix="/api/applications",
    tags=["recruitment-decisions"],
)


@router.post(
    "/{application_id}/decision",
    response_model=RecruitmentDecisionOut,
)
def create_decision(
    application_id: str,
    body: RecruitmentDecisionCreate,
    ctx: OrgContext = Depends(require_role("recruiter")),
    db: Database = Depends(get_db),
):
    return record_recruitment_decision(
        db=db,
        org_id=ctx.org_id,
        user_id=ctx.user_id,
        application_id=application_id,
        screening_result_id=body.screening_result_id,
        decision=body.decision,
        reason=body.reason,
    )


@router.get(
    "/{application_id}/decision",
    response_model=RecruitmentDecisionOut,
)
def read_decision(
    application_id: str,
    ctx: OrgContext = Depends(require_role("viewer")),
    db: Database = Depends(get_db),
):
    return get_recruitment_decision(
        db=db,
        org_id=ctx.org_id,
        application_id=application_id,
    )
