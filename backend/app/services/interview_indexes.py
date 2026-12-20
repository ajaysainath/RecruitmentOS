
def ensure_interview_indexes(db):

    db.interviews.create_index(
        [
            ("org_id", 1),
            ("request_id", 1),
        ],
        unique=True,
        name="unique_interview_request",
    )

    db.interviews.create_index(
        [
            ("org_id", 1),
            ("application_id", 1),
            ("round_number", 1),
        ],
        unique=True,
        name="unique_application_interview_round",
    )

    db.interviews.create_index(
        [
            ("org_id", 1),
            ("application_id", 1),
        ],
        unique=True,
        partialFilterExpression={
            "status": "scheduled",
        },
        name="unique_active_application_interview",
    )

    db.interviews.create_index(
        [
            ("org_id", 1),
            ("status", 1),
            ("scheduled_at", 1),
        ],
        name="interview_schedule_lookup",
    )

    db.interviews.create_index(
        [
            ("notification_status", 1),
            ("created_at", 1),
        ],
        name="interview_notification_recovery",
    )
