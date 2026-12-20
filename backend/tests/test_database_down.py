from pymongo.errors import ServerSelectionTimeoutError

from app.db import get_db
from app.main import app


class _DownCollection:
    def find_one(self, *args, **kwargs):
        raise ServerSelectionTimeoutError("MongoDB is down")


class _DownDatabase:
    users = _DownCollection()


def test_database_outage_returns_503_not_500(client):
    app.dependency_overrides[get_db] = lambda: _DownDatabase()
    r = client.post(
        "/api/auth/register",
        json={
            "name": "Asha Rao",
            "email": "asha@example.com",
            "password": "correct-horse-battery",
            "organization_name": "Acme",
            "organization_type": "company",
        },
    )
    assert r.status_code == 503
    assert "database is unavailable" in r.json()["detail"]