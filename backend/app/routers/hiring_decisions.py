
from fastapi import (
    APIRouter,
    Depends,
)

from pymongo.database import Database

from app.db import get_db

from app.deps import (
    OrgContext,
    require_role,
)

from app.schemas.hiring_decision import (
    HiringDecisionCreate,
    HiringDecisionOut,
)

from app.services.hiring_decisions import (
    record_hiring_decision,
    get_hiring_decision,
)


router = APIRouter(
    prefix="/api/applications",
    tags=["hiring-decisions"],
)


@router.post(
    "/{application_id}/hiring-decision",
    response_model=HiringDecisionOut,
    status_code=201,
)
def create_hiring_decision(
    application_id: str,
    body: HiringDecisionCreate,
    ctx: OrgContext = Depends(
        require_role("recruiter")
    ),
    db: Database = Depends(get_db),
):

    return record_hiring_decision(
        db=db,
        org_id=ctx.org_id,
        user_id=ctx.user_id,
        application_id=application_id,
        body=body,
    )


@router.get(
    "/{application_id}/hiring-decision",
    response_model=HiringDecisionOut,
)
def read_hiring_decision(
    application_id: str,
    ctx: OrgContext = Depends(
        require_role("recruiter")
    ),
    db: Database = Depends(get_db),
):

    return get_hiring_decision(
        db=db,
        org_id=ctx.org_id,
        application_id=application_id,
    )
