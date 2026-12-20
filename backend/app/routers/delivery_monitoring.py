from fastapi import APIRouter, Depends, Query
from pymongo.database import Database
from app.db import get_db
from app.deps import OrgContext, require_role

router = APIRouter(prefix="/api/delivery", tags=["delivery"])

@router.get("")
def monitoring(page: int = Query(1, ge=1), status: str = Query("", max_length=80), ctx: OrgContext = Depends(require_role("viewer")), db: Database = Depends(get_db)):
    base = {"org_id": ctx.org_id}
    query = {**base, **({"status": status} if status else {})}
    counts = {str(d["_id"]): d["count"] for d in db.notification_queue.aggregate([{"$match": base}, {"$group": {"_id": "$status", "count": {"$sum": 1}}}])}
    items = []
    for doc in db.notification_queue.find(query).sort([("created_at", -1), ("_id", -1)]).skip((page-1)*50).limit(50):
        items.append({"id": str(doc["_id"]), "event_type": doc.get("event_type"), "status": doc.get("status"), "subject": doc.get("subject"), "created_at": doc.get("created_at"), "sent_at": doc.get("sent_at") or doc.get("mock_sent_at"), "delivery_provider": doc.get("delivery_provider"), "workflow_id": str(doc.get("workflow_id", ""))})
    return {"items": items, "counts": counts, "total": db.notification_queue.count_documents(query)}
