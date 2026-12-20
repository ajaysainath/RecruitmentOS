
from datetime import timedelta

from bson import ObjectId
from fastapi import HTTPException

from pymongo.errors import DuplicateKeyError

from app.services.interviews import (
    utc_now,
    parse_id,
    to_output,
    request_fingerprint,
)


def ensure_management_indexes(db):

    db.interview_actions.create_index(
        [
            ("org_id", 1),
            ("request_id", 1),
        ],
        unique=True,
        name="unique_interview_action_request",
    )

    db.interview_actions.create_index(
        [
            ("org_id", 1),
            ("interview_id", 1),
            ("revision", 1),
        ],
        unique=True,
        name="unique_interview_action_revision",
    )

    db.interview_actions.create_index(
        [
            ("notification_status", 1),
            ("created_at", 1),
        ],
        name="interview_action_event_recovery",
    )

    db.interview_evaluations.create_index(
        [
            ("org_id", 1),
            ("interview_id", 1),
        ],
        unique=True,
        name="unique_interview_evaluation",
    )

    db.interview_evaluations.create_index(
        [
            ("org_id", 1),
            ("application_id", 1),
        ],
        name="application_evaluation_lookup",
    )


def manage_interview(
    db,
    org_id,
    user_id,
    interview_id,
    action,
    body,
):

    if action not in {
        "reschedule",
        "cancel",
        "evaluate",
    }:
        raise ValueError(
            "Unsupported interview action"
        )

    interview_oid = parse_id(
        interview_id,
        "Interview",
    )

    request_id = str(body.request_id)

    digest = request_fingerprint(
        interview_oid,
        user_id,
        body,
    )

    ensure_management_indexes(db)

    action_id = ObjectId()
    evaluation_id = ObjectId()

    def replay(existing):

        if (
            existing["request_fingerprint"] != digest
            or existing["action"] != action
            or existing["interview_id"] != interview_oid
        ):
            raise HTTPException(
                409,
                "Action request identity already used",
            )

        return existing["response"]

    def transaction(session):

        existing = db.interview_actions.find_one(
            {
                "org_id": org_id,
                "request_id": request_id,
            },
            session=session,
        )

        if existing is not None:
            return replay(existing)

        interview = db.interviews.find_one(
            {
                "_id": interview_oid,
                "org_id": org_id,
            },
            session=session,
        )

        if interview is None:
            raise HTTPException(
                404,
                "Interview not found",
            )

        if (
            interview["revision"]
            != body.expected_revision
        ):
            raise HTTPException(
                409,
                "Interview revision has changed",
            )

        application = db.applications.find_one(
            {
                "_id": interview["application_id"],
                "org_id": org_id,
                "job_id": interview["job_id"],
                "candidate_id": interview["candidate_id"],
            },
            session=session,
        )

        if application is None:
            raise HTTPException(
                409,
                "Original application unavailable",
            )

        if application["status"] != "interview":
            raise HTTPException(
                409,
                "Application is not in interview stage",
            )

        if (
            application.get("current_interview_id")
            != interview_oid
        ):
            raise HTTPException(
                409,
                "Interview is no longer current",
            )

        decision = application.get(
            "recruitment_decision",
            {},
        )

        if (
            decision.get("decision") != "shortlisted"
            or decision.get("_id")
            != interview.get("shortlisting_decision_id")
        ):
            raise HTTPException(
                409,
                "Original shortlisting approval unavailable",
            )

        timestamp = utc_now()

        revision = interview["revision"] + 1

        changes = {
            "revision": revision,
            "updated_at": timestamp,
            "updated_by": user_id,
        }

        notification_status = "not_required"

        if action == "reschedule":

            if interview["status"] not in {
                "scheduled",
                "cancelled",
                "no_show",
            }:
                raise HTTPException(
                    409,
                    "Interview cannot be rescheduled",
                )

            if (
                body.round_number
                != interview["round_number"]
                or body.round_type
                != interview["round_type"]
                or body.round_name
                != interview["round_name"]
            ):
                raise HTTPException(
                    409,
                    "Rescheduling cannot change round identity",
                )

            if body.scheduled_at <= timestamp:
                raise HTTPException(
                    422,
                    "New interview time must be in the future",
                )

            # No-show retry requires evaluation-history
            # support in a later milestone.
            if interview["status"] == "no_show":
                raise HTTPException(
                    409,
                    "No-show interview requires manual review",
                )

            changes.update({
                "mode": body.mode,
                "scheduled_at": body.scheduled_at,
                "duration_minutes": body.duration_minutes,
                "interviewer_name": body.interviewer_name,
                "meeting_link": body.meeting_link,
                "location": body.location,
                "instructions": body.instructions,
                "status": "scheduled",
                "rescheduled_at": timestamp,
                "reschedule_reason": body.reason,
            })

            notification_status = "pending_event"

        elif action == "cancel":

            if interview["status"] != "scheduled":
                raise HTTPException(
                    409,
                    "Only scheduled interviews can be cancelled",
                )

            changes.update({
                "status": "cancelled",
                "cancelled_at": timestamp,
                "cancelled_by": user_id,
                "cancellation_reason": body.reason,
            })

            notification_status = "pending_event"

        elif action == "evaluate":

            if interview["status"] != "scheduled":
                raise HTTPException(
                    409,
                    "Interview is not available for evaluation",
                )

            scheduled_end = (
                interview["scheduled_at"]
                + timedelta(
                    minutes=interview["duration_minutes"]
                )
            )

            if timestamp < scheduled_end:
                raise HTTPException(
                    409,
                    "Interview must finish before evaluation",
                )

            if body.outcome == "needs_review":
                raise HTTPException(
                    409,
                    "Resolve pending feedback before finalizing",
                )

            evaluation = {
                "_id": evaluation_id,
                "org_id": org_id,
                "interview_id": interview_oid,
                "application_id": interview["application_id"],
                "job_id": interview["job_id"],
                "candidate_id": interview["candidate_id"],
                "interview_revision": interview["revision"],
                "round_number": interview["round_number"],
                "outcome": body.outcome,
                "score": body.score,
                "feedback": body.feedback,
                "evaluated_by": user_id,
                "created_at": timestamp,
            }

            db.interview_evaluations.insert_one(
                evaluation,
                session=session,
            )

            changes.update({
                "status": (
                    "no_show"
                    if body.outcome == "no_show"
                    else "completed"
                ),
                "outcome": body.outcome,
                "evaluation_id": evaluation_id,
                "evaluated_at": timestamp,
            })

        updated = db.interviews.update_one(
            {
                "_id": interview_oid,
                "org_id": org_id,
                "revision": body.expected_revision,
                "status": interview["status"],
            },
            {"$set": changes},
            session=session,
        )

        if updated.matched_count != 1:
            raise HTTPException(
                409,
                "Interview changed concurrently",
            )

        application_update = db.applications.update_one(
            {
                "_id": application["_id"],
                "org_id": org_id,
                "status": "interview",
                "current_interview_id": interview_oid,
                "updated_at": application["updated_at"],
            },
            {
                "$set": {
                    "updated_at": timestamp,
                    "last_interview_action_id": action_id,
                }
            },
            session=session,
        )

        if application_update.matched_count != 1:
            raise HTTPException(
                409,
                "Application changed concurrently",
            )

        updated_interview = {
            **interview,
            **changes,
        }

        response = {
            "action_id": str(action_id),
            "action": action,
            "interview": to_output(
                updated_interview
            ),
            "outcome": updated_interview.get(
                "outcome"
            ),
            "evaluation_id": (
                str(evaluation_id)
                if action == "evaluate"
                else None
            ),
            "action_notification_status": (
                notification_status
            ),
        }

        action_document = {
            "_id": action_id,
            "org_id": org_id,
            "request_id": request_id,
            "request_fingerprint": digest,
            "interview_id": interview_oid,
            "application_id": interview["application_id"],
            "job_id": interview["job_id"],
            "candidate_id": interview["candidate_id"],
            "action": action,
            "previous_revision": interview["revision"],
            "revision": revision,
            "performed_by": user_id,
            "previous_snapshot": interview,
            "current_snapshot": updated_interview,
            "reason": getattr(body, "reason", None),
            "notification_status": notification_status,
            "response": response,
            "created_at": timestamp,
        }

        db.interview_actions.insert_one(
            action_document,
            session=session,
        )

        return response

    try:

        with db.client.start_session() as session:

            return session.with_transaction(
                transaction
            )

    except DuplicateKeyError:

        existing = db.interview_actions.find_one({
            "org_id": org_id,
            "request_id": request_id,
        })

        if existing is not None:
            return replay(existing)

        raise HTTPException(
            409,
            "Conflicting interview management action",
        )


def reschedule_interview(
    db,
    org_id,
    user_id,
    interview_id,
    body,
):

    return manage_interview(
        db,
        org_id,
        user_id,
        interview_id,
        "reschedule",
        body,
    )


def cancel_interview(
    db,
    org_id,
    user_id,
    interview_id,
    body,
):

    return manage_interview(
        db,
        org_id,
        user_id,
        interview_id,
        "cancel",
        body,
    )


def evaluate_interview(
    db,
    org_id,
    user_id,
    interview_id,
    body,
):

    return manage_interview(
        db,
        org_id,
        user_id,
        interview_id,
        "evaluate",
        body,
    )


def get_interview_evaluation(
    db,
    org_id,
    interview_id,
):

    interview_oid = parse_id(
        interview_id,
        "Interview",
    )

    interview = db.interviews.find_one({
        "_id": interview_oid,
        "org_id": org_id,
    })

    if interview is None:
        raise HTTPException(
            404,
            "Interview not found",
        )

    evaluation = db.interview_evaluations.find_one({
        "org_id": org_id,
        "interview_id": interview_oid,
    })

    if evaluation is None:
        raise HTTPException(
            404,
            "Interview evaluation not found",
        )

    return {
        "id": str(evaluation["_id"]),
        "interview_id": str(
            evaluation["interview_id"]
        ),
        "application_id": str(
            evaluation["application_id"]
        ),
        "round_number": evaluation["round_number"],
        "outcome": evaluation["outcome"],
        "score": evaluation.get("score"),
        "feedback": evaluation["feedback"],
        "evaluated_by": evaluation["evaluated_by"],
        "created_at": evaluation["created_at"],
    }
