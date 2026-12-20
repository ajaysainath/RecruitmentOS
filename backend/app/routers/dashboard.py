from datetime import datetime, timezone

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException
from pymongo.database import Database

from app.db import get_db
from app.deps import OrgContext, require_role

router = APIRouter(prefix="/api", tags=["dashboard"])


def status_counts(collection, org_id):
    return {
        str(item["_id"]): item["count"]
        for item in collection.aggregate([
            {"$match": {"org_id": org_id}},
            {"$group": {"_id": "$status", "count": {"$sum": 1}}},
        ])
    }


@router.get("/dashboard/summary")
def summary(
    ctx: OrgContext = Depends(require_role("viewer")),
    db: Database = Depends(get_db),
):
    scope = {"org_id": ctx.org_id}

    applications = status_counts(db.applications, ctx.org_id)
    notifications = status_counts(db.notification_queue, ctx.org_id)
    total = sum(applications.values())
    selected = applications.get("selected", 0)

    activity = [
        {
            "id": str(item["_id"]),
            "action": item.get("action", "unknown"),
            "created_at": item.get("created_at"),
        }
        for item in db.audit_logs.find(
            scope,
            {"action": 1, "created_at": 1},
        ).sort([("created_at", -1), ("_id", -1)]).limit(10)
    ]

    return {
        "generated_at": datetime.now(timezone.utc),
        "candidates": db.candidates.count_documents(scope),
        "jobs": db.jobs.count_documents(scope),
        "active_jobs": db.jobs.count_documents({
            **scope, "status": "active"
        }),
        "applications": total,
        "interviews": db.interviews.count_documents(scope),
        "selected": selected,
        "rejected": applications.get("rejected", 0),
        "active_workflows": db.workflows.count_documents({
            **scope, "status": "active"
        }),
        "campaign_drafts": db.campaign_drafts.count_documents(scope),
        "application_statuses": applications,
        "notification_statuses": notifications,
        "notifications_total": sum(notifications.values()),
        "real_sent": notifications.get("sent", 0),
        "mock_sent": notifications.get("sent_mock", 0),
        "selection_rate": round(selected / total * 100, 2) if total else None,
        "recent_activity": activity,
    }


@router.get("/settings")
def account_settings(
    ctx: OrgContext = Depends(require_role("viewer")),
    db: Database = Depends(get_db),
):
    if not ObjectId.is_valid(ctx.org_id):
        raise HTTPException(404, "Organization not found")

    organization = db.organizations.find_one({
        "_id": ObjectId(ctx.org_id)
    })

    user = db.users.find_one({
        "_id": ObjectId(ctx.user_id)
    })

    if not organization or not user:
        raise HTTPException(404, "Account information unavailable")

    return {
        "profile": {
            "name": user["name"],
            "email": user["email"],
            "role": ctx.role,
        },
        "organization": {
            "id": str(organization["_id"]),
            "name": organization["name"],
            "type": organization.get("type"),
            "email_quota_monthly": organization.get("email_quota_monthly"),
            "created_at": organization.get("created_at"),
        },
    }