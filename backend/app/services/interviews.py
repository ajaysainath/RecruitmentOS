
import hashlib
import json

from datetime import datetime, timezone

from bson import ObjectId
from fastapi import HTTPException

from pymongo.errors import DuplicateKeyError

from app.schemas.interview import (
    InterviewSchedule,
)

from app.services.interview_indexes import (
    ensure_interview_indexes,
)


def utc_now():

    return datetime.now(timezone.utc)


def parse_id(value, label):

    if not ObjectId.is_valid(value):
        raise HTTPException(
            404,
            f"{label} not found",
        )

    return ObjectId(value)


def to_output(document):

    return {
        "id": str(document["_id"]),
        "application_id": str(
            document["application_id"]
        ),
        "job_id": str(document["job_id"]),
        "candidate_id": str(
            document["candidate_id"]
        ),
        "round_number": document["round_number"],
        "round_name": document["round_name"],
        "round_type": document["round_type"],
        "mode": document["mode"],
        "scheduled_at": document["scheduled_at"],
        "duration_minutes": document["duration_minutes"],
        "interviewer_name": document["interviewer_name"],
        "meeting_link": document.get("meeting_link"),
        "location": document.get("location"),
        "instructions": document["instructions"],
        "status": document["status"],
        "revision": document["revision"],
        "scheduled_by": document["scheduled_by"],
        "created_at": document["created_at"],
        "updated_at": document["updated_at"],
        "notification_status": document[
            "notification_status"
        ],
    }


def request_fingerprint(
    application_id,
    user_id,
    body,
):

    payload = {
        "application_id": str(application_id),
        "user_id": user_id,
        "schedule": body.model_dump(mode="json"),
    }

    encoded = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")

    return hashlib.sha256(encoded).hexdigest()


def schedule_interview(
    db,
    org_id,
    user_id,
    application_id,
    body: InterviewSchedule,
):

    application_oid = parse_id(
        application_id,
        "Application",
    )

    request_id = str(body.request_id)

    digest = request_fingerprint(
        application_oid,
        user_id,
        body,
    )

    ensure_interview_indexes(db)

    interview_id = ObjectId()

    def transaction(session):

        existing = db.interviews.find_one(
            {
                "org_id": org_id,
                "request_id": request_id,
            },
            session=session,
        )

        if existing is not None:

            if existing["request_fingerprint"] != digest:
                raise HTTPException(
                    409,
                    "Scheduling request identity already used",
                )

            return to_output(existing)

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

        if application["status"] not in {
            "shortlisted",
            "interview",
        }:
            raise HTTPException(
                409,
                "Application is not eligible for scheduling",
            )

        decision = application.get(
            "recruitment_decision"
        )

        if (
            not decision
            or decision.get("decision") != "shortlisted"
        ):
            raise HTTPException(
                409,
                "Approved shortlisting decision required",
            )

        if body.scheduled_at <= utc_now():
            raise HTTPException(
                422,
                "Interview must be scheduled in the future",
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

        active_interview = db.interviews.find_one(
            {
                "org_id": org_id,
                "application_id": application_oid,
                "status": "scheduled",
            },
            session=session,
        )

        if active_interview is not None:
            raise HTTPException(
                409,
                "Application already has an active interview",
            )

        previous = db.interviews.find_one(
            {
                "org_id": org_id,
                "application_id": application_oid,
            },
            sort=[("round_number", -1)],
            session=session,
        )

        if previous is None:

            if body.round_number != 1:
                raise HTTPException(
                    409,
                    "First interview must be round one",
                )

        else:

            if previous["status"] != "completed":
                raise HTTPException(
                    409,
                    "Previous interview requires resolution",
                )

            if previous.get("outcome") != "passed":
                raise HTTPException(
                    409,
                    "Previous round must be approved as passed",
                )

            if (
                body.round_number
                != previous["round_number"] + 1
            ):
                raise HTTPException(
                    409,
                    "Interview rounds must be sequential",
                )

        timestamp = utc_now()

        document = {
            "_id": interview_id,
            "org_id": org_id,
            "application_id": application_oid,
            "job_id": application["job_id"],
            "candidate_id": application["candidate_id"],
            **body.model_dump(
                exclude={"request_id"},
            ),
            "request_id": request_id,
            "request_fingerprint": digest,
            "shortlisting_decision_id": decision["_id"],
            "status": "scheduled",
            "revision": 1,
            "scheduled_by": user_id,
            "created_at": timestamp,
            "updated_at": timestamp,
            "notification_status": "pending_event",
        }

        updated = db.applications.update_one(
            {
                "_id": application_oid,
                "org_id": org_id,
                "status": application["status"],
                "recruitment_decision._id": decision["_id"],
                "updated_at": application["updated_at"],
            },
            {
                "$set": {
                    "status": "interview",
                    "current_interview_id": interview_id,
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

        db.interviews.insert_one(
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

        existing = db.interviews.find_one({
            "org_id": org_id,
            "request_id": request_id,
        })

        if (
            existing is not None
            and existing["request_fingerprint"] == digest
        ):
            return to_output(existing)

        raise HTTPException(
            409,
            "Conflicting interview scheduling request",
        )


def get_interview(
    db,
    org_id,
    interview_id,
):

    document = db.interviews.find_one({
        "_id": parse_id(
            interview_id,
            "Interview",
        ),
        "org_id": org_id,
    })

    if document is None:
        raise HTTPException(
            404,
            "Interview not found",
        )

    return to_output(document)


def list_application_interviews(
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

    documents = list(
        db.interviews.find({
            "org_id": org_id,
            "application_id": application_oid,
        }).sort("round_number", 1)
    )

    return {
        "items": [
            to_output(document)
            for document in documents
        ],
        "total": len(documents),
    }
