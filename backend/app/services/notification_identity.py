
LEGACY_INDEX = "unique_workflow_application_event"

LEGACY_PARTIAL_INDEX = (
    "unique_legacy_workflow_application_event"
)

LIFECYCLE_INDEX = "unique_lifecycle_notification"

LEGACY_KEYS = [
    ("org_id", 1),
    ("workflow_id", 1),
    ("application_id", 1),
    ("event_type", 1),
]

LEGACY_EVENT_TYPES = [
    "application_received",
    "shortlisted",
    "rejected",
    "interview",
    "selected",
]

LIFECYCLE_EVENT_TYPES = [
    "interview_scheduled",
    "interview_rescheduled",
    "interview_cancelled",
    "hiring_selected",
    "hiring_rejected",
]


def ensure_notification_identity_indexes(db):

    queue = db.notification_queue

    queue.create_index(
        LEGACY_KEYS,
        unique=True,
        name=LEGACY_PARTIAL_INDEX,
        partialFilterExpression={
            "event_type": {
                "$in": LEGACY_EVENT_TYPES,
            },
        },
    )

    queue.create_index(
        [
            ("org_id", 1),
            ("lifecycle_event_id", 1),
        ],
        unique=True,
        name=LIFECYCLE_INDEX,
        partialFilterExpression={
            "lifecycle_event_id": {
                "$type": "objectId",
            },
        },
    )


def migrate_test_notification_indexes(db):

    if not db.name.startswith(
        "recruitmentos_test_"
    ):
        raise RuntimeError(
            "Migration restricted to isolated test databases"
        )

    queue = db.notification_queue

    unsupported = queue.count_documents({
        "event_type": {
            "$nin": (
                LEGACY_EVENT_TYPES
                + LIFECYCLE_EVENT_TYPES
            ),
        },
    })

    if unsupported:
        raise RuntimeError(
            "Unsupported notification records require review"
        )

    invalid_lifecycle = queue.count_documents({
        "event_type": {
            "$in": LIFECYCLE_EVENT_TYPES,
        },
        "$nor": [
            {
                "lifecycle_event_id": {
                    "$type": "objectId",
                },
            },
        ],
    })

    if invalid_lifecycle:
        raise RuntimeError(
            "Lifecycle notifications lack valid event identities"
        )

    ensure_notification_identity_indexes(db)

    indexes = queue.index_information()

    if LEGACY_INDEX in indexes:

        original = indexes[LEGACY_INDEX]

        if (
            original["key"] != LEGACY_KEYS
            or not original.get("unique")
        ):
            raise RuntimeError(
                "Unexpected legacy index configuration"
            )

        queue.drop_index(LEGACY_INDEX)

    indexes = queue.index_information()

    return {
        "legacy_index_removed": (
            LEGACY_INDEX not in indexes
        ),
        "legacy_protection_available": (
            LEGACY_PARTIAL_INDEX in indexes
        ),
        "lifecycle_protection_available": (
            LIFECYCLE_INDEX in indexes
        ),
    }
