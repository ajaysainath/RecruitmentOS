
from pymongo import ASCENDING
from pymongo.errors import DuplicateKeyError

from fastapi import HTTPException


ACTIVE_WORKFLOW_INDEX = "unique_active_workflow_per_job"

INDEX_KEYS = [
    ("org_id", ASCENDING),
    ("job_id", ASCENDING),
]

PARTIAL_FILTER = {
    "status": "active",
}


def ensure_active_workflow_index(db):

    if not db.name.startswith("recruitmentos_test_"):

        raise HTTPException(
            409,
            "Workflow index migration restricted to test databases",
        )

    indexes = db.workflows.index_information()

    if ACTIVE_WORKFLOW_INDEX not in indexes:

        try:

            db.workflows.create_index(
                INDEX_KEYS,
                name=ACTIVE_WORKFLOW_INDEX,
                unique=True,
                partialFilterExpression=PARTIAL_FILTER,
            )

        except DuplicateKeyError as exc:

            raise HTTPException(
                409,
                "Conflicting active workflows require manual review",
            ) from exc

    verify_active_workflow_index(db)

    return ACTIVE_WORKFLOW_INDEX


def verify_active_workflow_index(db):

    index = db.workflows.index_information().get(
        ACTIVE_WORKFLOW_INDEX
    )

    if (
        index is None
        or index.get("key") != INDEX_KEYS
        or index.get("unique") is not True
        or index.get("partialFilterExpression")
        != PARTIAL_FILTER
    ):

        raise HTTPException(
            409,
            "Required active workflow uniqueness index unavailable",
        )

    return True


def activate_workflow_safely(
    db,
    workflow,
    timestamp,
):

    verify_active_workflow_index(db)

    identity = {
        "_id": workflow["_id"],
        "org_id": workflow["org_id"],
        "job_id": workflow["job_id"],
    }

    try:

        result = db.workflows.update_one(
            {
                **identity,
                "status": {
                    "$in": ["draft", "paused"],
                },
                "$expr": {
                    "$eq": [
                        "$$ROOT",
                        {"$literal": workflow},
                    ],
                },
            },
            {
                "$set": {
                    "status": "active",
                    "activated_at": timestamp,
                    "updated_at": timestamp,
                },
            },
        )

    except DuplicateKeyError as exc:

        raise HTTPException(
            409,
            "Another workflow is already active for this job",
        ) from exc

    if result.modified_count == 1:

        return True

    latest = db.workflows.find_one(identity)

    if (
        latest is not None
        and latest.get("status") == "active"
    ):

        return False

    raise HTTPException(
        409,
        "Workflow changed concurrently",
    )
