
from bson import ObjectId
from fastapi import HTTPException
from pymongo.errors import DuplicateKeyError

from app.schemas.hiring_decision import (
    HiringDecisionCreate,
)

from app.services.interviews import (
    utc_now,
    parse_id,
    request_fingerprint,
)


def ensure_hiring_decision_indexes(db):

    db.hiring_decisions.create_index(
        [
            ("org_id", 1),
            ("application_id", 1),
        ],
        unique=True,
        name="unique_application_hiring_decision",
    )

    db.hiring_decisions.create_index(
        [
            ("org_id", 1),
            ("request_id", 1),
        ],
        unique=True,
        name="unique_hiring_decision_request",
    )

    db.hiring_decisions.create_index(
        [
            ("notification_status", 1),
            ("decided_at", 1),
        ],
        name="hiring_decision_event_recovery",
    )

    db.hiring_decisions.create_index(
        [
            ("org_id", 1),
            ("job_id", 1),
            ("decision", 1),
        ],
        name="job_hiring_decision_lookup",
    )


def to_output(document):

    return {
        "id": str(document["_id"]),
        "application_id": str(
            document["application_id"]
        ),
        "candidate_id": str(
            document["candidate_id"]
        ),
        "job_id": str(document["job_id"]),
        "decision": document["decision"],
        "previous_status": document["previous_status"],
        "final_status": document["decision"],
        "interview_ids": [
            str(value)
            for value in document["interview_ids"]
        ],
        "evaluation_ids": [
            str(value)
            for value in document["evaluation_ids"]
        ],
        "total_rounds": document["total_rounds"],
        "reason": document["reason"],
        "decided_by": document["decided_by"],
        "decided_at": document["decided_at"],
        "notification_status": document[
            "notification_status"
        ],
    }


def record_hiring_decision(
    db,
    org_id,
    user_id,
    application_id,
    body: HiringDecisionCreate,
):

    application_oid = parse_id(
        application_id,
        "Application",
    )

    expected_interview_oid = parse_id(
        body.expected_interview_id,
        "Interview",
    )

    request_id = str(body.request_id)

    digest = request_fingerprint(
        application_oid,
        user_id,
        body,
    )

    ensure_hiring_decision_indexes(db)

    decision_id = ObjectId()

    def replay(existing):

        if (
            existing["request_fingerprint"] != digest
            or existing["application_id"] != application_oid
        ):
            raise HTTPException(
                409,
                "Hiring decision request identity already used",
            )

        return to_output(existing)

    def transaction(session):

        existing = db.hiring_decisions.find_one(
            {
                "org_id": org_id,
                "request_id": request_id,
            },
            session=session,
        )

        if existing is not None:
            return replay(existing)

        application = db.applications.find_one(
            {
                "_id": application_oid,
                "org_id": org_id,
            },
            session=session,
        )

        if application is None:
            raise HTTPException(
                404,
                "Application not found",
            )

        existing_decision = db.hiring_decisions.find_one(
            {
                "org_id": org_id,
                "application_id": application_oid,
            },
            session=session,
        )

        if (
            existing_decision is not None
            or application.get("hiring_decision_id")
        ):
            raise HTTPException(
                409,
                "Final hiring decision already recorded",
            )

        if application["status"] != "interview":
            raise HTTPException(
                409,
                "Application must be in interview stage",
            )

        original_decision = application.get(
            "recruitment_decision",
            {},
        )

        if (
            original_decision.get("decision")
            != "shortlisted"
            or not isinstance(
                original_decision.get("_id"),
                ObjectId,
            )
        ):
            raise HTTPException(
                409,
                "Original shortlisting approval unavailable",
            )

        if (
            application.get("current_interview_id")
            != expected_interview_oid
        ):
            raise HTTPException(
                409,
                "Current interview has changed",
            )

        candidate = db.candidates.find_one(
            {
                "_id": application["candidate_id"],
                "org_id": org_id,
            },
            session=session,
        )

        if candidate is None:
            raise HTTPException(
                409,
                "Candidate profile unavailable",
            )

        job = db.jobs.find_one(
            {
                "_id": application["job_id"],
                "org_id": org_id,
            },
            session=session,
        )

        if job is None:
            raise HTTPException(
                409,
                "Original job unavailable",
            )

        interviews = list(
            db.interviews.find(
                {
                    "org_id": org_id,
                    "application_id": application_oid,
                },
                session=session,
            ).sort("round_number", 1)
        )

        if not interviews:
            raise HTTPException(
                409,
                "No interview history available",
            )

        current = interviews[-1]

        if (
            current["_id"] != expected_interview_oid
            or current["revision"]
            != body.expected_interview_revision
        ):
            raise HTTPException(
                409,
                "Interview revision has changed",
            )

        interview_ids = []
        evaluation_ids = []
        evaluation_snapshots = []
        outcomes = []

        for number, interview in enumerate(
            interviews,
            start=1,
        ):

            if interview["round_number"] != number:
                raise HTTPException(
                    409,
                    "Interview history is incomplete",
                )

            if (
                interview["job_id"]
                != application["job_id"]
                or interview["candidate_id"]
                != application["candidate_id"]
                or interview.get("shortlisting_decision_id")
                != original_decision["_id"]
            ):
                raise HTTPException(
                    409,
                    "Interview identity requires verification",
                )

            if interview["status"] != "completed":
                raise HTTPException(
                    409,
                    "Unresolved interview requires manual review",
                )

            evaluation = db.interview_evaluations.find_one(
                {
                    "_id": interview.get("evaluation_id"),
                    "org_id": org_id,
                    "interview_id": interview["_id"],
                    "application_id": application_oid,
                    "job_id": application["job_id"],
                    "candidate_id": application["candidate_id"],
                },
                session=session,
            )

            if evaluation is None:
                raise HTTPException(
                    409,
                    "Interview evaluation unavailable",
                )

            outcome = evaluation.get("outcome")

            if (
                outcome not in {"passed", "failed"}
                or outcome != interview.get("outcome")
                or evaluation.get("round_number") != number
                or evaluation.get("interview_revision")
                != interview["revision"] - 1
                or not evaluation.get("feedback")
                or not evaluation.get("evaluated_by")
            ):
                raise HTTPException(
                    409,
                    "Interview evaluation requires verification",
                )

            if (
                number < len(interviews)
                and outcome != "passed"
            ):
                raise HTTPException(
                    409,
                    "Previous round progression is invalid",
                )

            interview_ids.append(
                interview["_id"]
            )

            evaluation_ids.append(
                evaluation["_id"]
            )

            outcomes.append(outcome)

            evaluation_snapshots.append({
                "interview_id": interview["_id"],
                "evaluation_id": evaluation["_id"],
                "round_number": number,
                "interview_revision": evaluation["interview_revision"],
                "outcome": outcome,
                "score": evaluation.get("score"),
                "feedback": evaluation["feedback"],
                "evaluated_by": evaluation["evaluated_by"],
                "evaluated_at": evaluation["created_at"],
            })

        if body.decision == "selected":

            if any(
                outcome != "passed"
                for outcome in outcomes
            ):
                raise HTTPException(
                    409,
                    "Selection requires all interview rounds to pass",
                )

        elif body.decision == "rejected":

            if "failed" not in outcomes:
                raise HTTPException(
                    409,
                    "Rejection requires a verified failed evaluation",
                )

        timestamp = utc_now()

        document = {
            "_id": decision_id,
            "org_id": org_id,
            "application_id": application_oid,
            "job_id": application["job_id"],
            "candidate_id": application["candidate_id"],
            "request_id": request_id,
            "request_fingerprint": digest,
            "decision": body.decision,
            "previous_status": "interview",
            "shortlisting_decision_id": original_decision["_id"],
            "current_interview_id": expected_interview_oid,
            "current_interview_revision": current["revision"],
            "interview_ids": interview_ids,
            "evaluation_ids": evaluation_ids,
            "evaluation_snapshots": evaluation_snapshots,
            "total_rounds": len(interviews),
            "reason": body.reason,
            "decided_by": user_id,
            "decided_at": timestamp,
            "notification_status": "pending_event",
            "source": "recruiter_approved_hiring_decision",
        }

        updated = db.applications.update_one(
            {
                "_id": application_oid,
                "org_id": org_id,
                "status": "interview",
                "current_interview_id": expected_interview_oid,
                "updated_at": application["updated_at"],
                "recruitment_decision._id": original_decision["_id"],
                "hiring_decision_id": {
                    "$exists": False,
                },
            },
            {
                "$set": {
                    "status": body.decision,
                    "hiring_decision_id": decision_id,
                    "final_decided_at": timestamp,
                    "updated_at": timestamp,
                }
            },
            session=session,
        )

        if updated.matched_count != 1:
            raise HTTPException(
                409,
                "Application changed concurrently",
            )

        db.hiring_decisions.insert_one(
            document,
            session=session,
        )

        return to_output(document)

    try:

        with db.client.start_session() as session:

            return session.with_transaction(
                transaction
            )

    except DuplicateKeyError:

        existing = db.hiring_decisions.find_one({
            "org_id": org_id,
            "request_id": request_id,
        })

        if existing is not None:
            return replay(existing)

        raise HTTPException(
            409,
            "Conflicting final hiring decision",
        )


def get_hiring_decision(
    db,
    org_id,
    application_id,
):

    application_oid = parse_id(
        application_id,
        "Application",
    )

    application = db.applications.find_one({
        "_id": application_oid,
        "org_id": org_id,
    })

    if application is None:
        raise HTTPException(
            404,
            "Application not found",
        )

    document = db.hiring_decisions.find_one({
        "org_id": org_id,
        "application_id": application_oid,
    })

    if document is None:
        raise HTTPException(
            404,
            "Final hiring decision not found",
        )

    if (
        application.get("hiring_decision_id")
        != document["_id"]
        or application["status"]
        != document["decision"]
    ):
        raise HTTPException(
            409,
            "Hiring decision requires verification",
        )

    return to_output(document)
