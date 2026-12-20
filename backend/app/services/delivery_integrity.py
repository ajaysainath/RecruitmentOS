
from hashlib import sha256
from hmac import compare_digest

from bson import BSON

from app.services.lifecycle_notifications import require


INTEGRITY_VERSION = 1

PROTECTED_FIELDS = (
    "_id",
    "org_id",
    "workflow_id",
    "application_id",
    "candidate_id",
    "job_id",
    "template_id",
    "lifecycle_event_id",
    "source_collection",
    "source_id",
    "interview_id",
    "interview_revision",
    "event_type",
    "recipient_email",
    "subject",
    "body",
    "authorization_mode",
    "authorization_version",
    "authorized_at",
    "mock_sent_at",
    "delivery_provider",
    "status",
    "sent_at",
)


def build_delivery_fingerprint(notification):

    payload = {
        "integrity_version": INTEGRITY_VERSION,
    }

    for field in PROTECTED_FIELDS:

        require(
            field in notification,
            f"Delivery integrity field unavailable: {field}",
        )

        payload[field] = notification[field]

    return sha256(
        BSON.encode(payload)
    ).hexdigest()


def verify_delivery_fingerprint(notification):

    require(
        notification.get("integrity_version")
        == INTEGRITY_VERSION,
        "Unsupported delivery integrity version",
    )

    fingerprint = notification.get(
        "delivery_fingerprint"
    )

    require(
        isinstance(fingerprint, str)
        and len(fingerprint) == 64,
        "Delivery fingerprint unavailable",
    )

    expected = build_delivery_fingerprint(
        notification
    )

    require(
        compare_digest(fingerprint, expected),
        "Historical delivery fingerprint mismatch",
    )

    return True
