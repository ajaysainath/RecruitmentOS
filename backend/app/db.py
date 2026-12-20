import logging
from functools import lru_cache

from pymongo import DESCENDING, MongoClient
from pymongo.database import Database

from app.core.config import settings

logger = logging.getLogger(__name__)


@lru_cache
def get_client() -> MongoClient:
    return MongoClient(settings.mongodb_uri, serverSelectionTimeoutMS=3000, tz_aware=True)


def get_db() -> Database:
    return get_client()[settings.mongodb_db]


def ensure_indexes(db: Database) -> None:
    db.users.create_index("email", unique=True)
    db.audit_logs.create_index([("org_id", 1), ("created_at", DESCENDING)])
    db.candidates.create_index([("org_id", 1), ("email", 1)], unique=True)
    db.candidates.create_index([("org_id", 1), ("status", 1)])
    db.candidates.create_index([("org_id", 1), ("created_at", DESCENDING)])


def ping(db: Database) -> bool:
    try:
        db.client.admin.command("ping")
        return True
    except Exception:
        logger.warning("MongoDB is not reachable")
        return False