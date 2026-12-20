import mongomock
import pytest
from fastapi.testclient import TestClient

import app.main as main_module
from app.db import ensure_indexes, get_db
from app.main import app
from app.routers.auth import limiter


@pytest.fixture
def client(monkeypatch):
    db = mongomock.MongoClient(tz_aware=True)["test"]
    ensure_indexes(db)
    app.dependency_overrides[get_db] = lambda: db
    monkeypatch.setattr(main_module, "get_db", lambda: db)  # used by startup (lifespan)
    monkeypatch.setattr(main_module, "ping", lambda _db: True)
    limiter.enabled = False
    with TestClient(app) as c:
        c.db = db
        yield c
    app.dependency_overrides.clear()