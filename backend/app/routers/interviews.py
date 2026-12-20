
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

from app.schemas.interview import (
    InterviewSchedule,
    InterviewOut,
    InterviewList,
)

from app.services.interviews import (
    schedule_interview,
    get_interview,
    list_application_interviews,
)


router = APIRouter(
    prefix="/api",
    tags=["interviews"],
)


@router.post(
    "/applications/{application_id}/interviews",
    response_model=InterviewOut,
    status_code=201,
)
def create_interview(
    application_id: str,
    body: InterviewSchedule,
    ctx: OrgContext = Depends(
        require_role("recruiter")
    ),
    db: Database = Depends(get_db),
):

    return schedule_interview(
        db=db,
        org_id=ctx.org_id,
        user_id=ctx.user_id,
        application_id=application_id,
        body=body,
    )


@router.get(
    "/applications/{application_id}/interviews",
    response_model=InterviewList,
)
def read_application_interviews(
    application_id: str,
    ctx: OrgContext = Depends(
        require_role("viewer")
    ),
    db: Database = Depends(get_db),
):

    return list_application_interviews(
        db=db,
        org_id=ctx.org_id,
        application_id=application_id,
    )


@router.get(
    "/interviews/{interview_id}",
    response_model=InterviewOut,
)
def read_interview(
    interview_id: str,
    ctx: OrgContext = Depends(
        require_role("viewer")
    ),
    db: Database = Depends(get_db),
):

    return get_interview(
        db=db,
        org_id=ctx.org_id,
        interview_id=interview_id,
    )


from app.schemas.interview import (
    InterviewReschedule,
    InterviewCancellation,
    InterviewEvaluation,
)

from app.services.interview_management import (
    reschedule_interview,
    cancel_interview,
    evaluate_interview,
    get_interview_evaluation,
)


@router.post(
    "/interviews/{interview_id}/reschedule"
)
def reschedule(
    interview_id: str,
    body: InterviewReschedule,
    ctx: OrgContext = Depends(
        require_role("recruiter")
    ),
    db: Database = Depends(get_db),
):

    return reschedule_interview(
        db=db,
        org_id=ctx.org_id,
        user_id=ctx.user_id,
        interview_id=interview_id,
        body=body,
    )


@router.post(
    "/interviews/{interview_id}/cancel"
)
def cancel(
    interview_id: str,
    body: InterviewCancellation,
    ctx: OrgContext = Depends(
        require_role("recruiter")
    ),
    db: Database = Depends(get_db),
):

    return cancel_interview(
        db=db,
        org_id=ctx.org_id,
        user_id=ctx.user_id,
        interview_id=interview_id,
        body=body,
    )


@router.post(
    "/interviews/{interview_id}/evaluate"
)
def evaluate(
    interview_id: str,
    body: InterviewEvaluation,
    ctx: OrgContext = Depends(
        require_role("recruiter")
    ),
    db: Database = Depends(get_db),
):

    return evaluate_interview(
        db=db,
        org_id=ctx.org_id,
        user_id=ctx.user_id,
        interview_id=interview_id,
        body=body,
    )


@router.get(
    "/interviews/{interview_id}/evaluation"
)
def read_evaluation(
    interview_id: str,
    ctx: OrgContext = Depends(
        require_role("recruiter")
    ),
    db: Database = Depends(get_db),
):

    return get_interview_evaluation(
        db=db,
        org_id=ctx.org_id,
        interview_id=interview_id,
    )
