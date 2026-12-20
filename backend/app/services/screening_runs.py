
import hashlib
import json
from datetime import datetime, timezone

from bson import ObjectId
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError

from app.services.screening import evaluate_candidate


def utc_now():
    return datetime.now(timezone.utc)


def fingerprint(candidate: dict, rules: dict) -> str:
    """Identify the exact candidate data and rules evaluated."""
    relevant = {
        "candidate_id": str(candidate["_id"]),
        "skills": candidate.get("skills"),
        "experience_years": candidate.get("experience_years"),
        "qualification": candidate.get("qualification"),
        "location": candidate.get("location"),
        "rules": rules,
    }

    encoded = json.dumps(
        relevant,
        sort_keys=True,
        default=str,
    ).encode("utf-8")

    return hashlib.sha256(encoded).hexdigest()


def ensure_screening_indexes(db: Database):
    db.screening_results.create_index(
        [
            ("org_id", 1),
            ("application_id", 1),
            ("fingerprint", 1),
        ],
        unique=True,
    )

    db.automation_events.create_index(
        [("event_key", 1)],
        unique=True,
    )


def screen_and_record(
    db: Database,
    org_id: str,
    job: dict,
    application: dict,
    candidate: dict,
) -> tuple[dict, bool]:
    rules = job["screening_rules"]
    evaluation = evaluate_candidate(candidate, rules)
    digest = fingerprint(candidate, rules)
    timestamp = utc_now()

    key = {
        "org_id": org_id,
        "application_id": application["_id"],
        "fingerprint": digest,
    }

    result_doc = {
        **key,
        "job_id": job["_id"],
        "candidate_id": candidate["_id"],
        "outcome": evaluation.outcome,
        "checks": [
            check.model_dump()
            for check in evaluation.checks
        ],
        "created_at": timestamp,
    }

    try:
        result = db.screening_results.update_one(
            key,
            {"$setOnInsert": result_doc},
            upsert=True,
        )
        created = result.upserted_id is not None
    except DuplicateKeyError:
        # Another request may have inserted the same
        # screening result concurrently.
        created = False

    stored = db.screening_results.find_one(key)

    if stored is None:
        raise RuntimeError("Screening result could not be retrieved")

    # An internal event records the screening outcome.
    # It is NOT permission to send an email.
    event_key = (
        f"screening.completed:"
        f"{org_id}:"
        f"{application['_id']}:"
        f"{digest}"
    )

    event_doc = {
        "event_key": event_key,
        "org_id": org_id,
        "job_id": job["_id"],
        "application_id": application["_id"],
        "candidate_id": candidate["_id"],
        "screening_result_id": stored["_id"],
        "event_type": "screening.completed",
        "outcome": stored["outcome"],
        "status": "pending",
        "created_at": timestamp,
    }

    try:
        db.automation_events.update_one(
            {"event_key": event_key},
            {"$setOnInsert": event_doc},
            upsert=True,
        )
    except DuplicateKeyError:
        pass

    return stored, created
