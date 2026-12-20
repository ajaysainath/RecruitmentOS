from datetime import datetime, timezone

from app.core.security import create_access_token

BASE = "/api/candidates"


def register_org(client, email: str, org: str = "Acme") -> dict:
    """Create a new organization with an owner; return that owner's auth header."""
    r = client.post(
        "/api/auth/register",
        json={
            "name": "Owner",
            "email": email,
            "password": "correct-horse-battery",
            "organization_name": org,
            "organization_type": "company",
        },
    )
    assert r.status_code == 201
    client.cookies.clear()
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def add_member(client, owner_headers: dict, role: str) -> dict:
    """Add a user with the given role to the owner's organization."""
    me = client.get("/api/auth/me", headers=owner_headers).json()
    org_id = me["memberships"][0]["org_id"]
    user_id = client.db.users.insert_one(
        {
            "name": role,
            "email": f"{role}@{org_id}.test",
            "password_hash": "unused",
            "memberships": [{"org_id": org_id, "role": role}],
            "created_at": datetime.now(timezone.utc),
        }
    ).inserted_id
    return {"Authorization": f"Bearer {create_access_token(str(user_id))}"}


def payload(**overrides) -> dict:
    return {"name": "Ravi Kumar", "email": "Ravi@Example.com", **overrides}


def create(client, headers, **overrides):
    return client.post(BASE, json=payload(**overrides), headers=headers)


def test_create_and_get(client):
    h = register_org(client, "owner@a.com")
    r = create(client, h, phone="+91 98765 43210", source="LinkedIn")
    assert r.status_code == 201
    body = r.json()
    assert body["email"] == "ravi@example.com"
    assert body["status"] == "applied"
    assert body["status_history"][0]["status"] == "applied"
    assert body["created_at"].endswith(("Z", "+00:00"))

    got = client.get(f"{BASE}/{body['id']}", headers=h)
    assert got.status_code == 200
    assert got.json()["name"] == "Ravi Kumar"


def test_requires_authentication(client):
    assert client.get(BASE).status_code == 401
    assert client.post(BASE, json=payload()).status_code == 401


def test_validation(client):
    h = register_org(client, "owner@a.com")
    assert create(client, h, name="   ").status_code == 422
    assert create(client, h, email="not-an-email").status_code == 422
    assert create(client, h, status="hired").status_code == 422


def test_duplicate_email_per_organization(client):
    a = register_org(client, "owner@a.com", "Org A")
    b = register_org(client, "owner@b.com", "Org B")
    assert create(client, a).status_code == 201
    assert create(client, a, email="RAVI@example.com").status_code == 409
    # The same email is fine in a different organization.
    assert create(client, b).status_code == 201


def test_organization_isolation(client):
    a = register_org(client, "owner@a.com", "Org A")
    b = register_org(client, "owner@b.com", "Org B")
    cid = create(client, a).json()["id"]

    assert client.get(BASE, headers=b).json()["total"] == 0
    assert client.get(f"{BASE}/{cid}", headers=b).status_code == 404
    assert client.patch(f"{BASE}/{cid}", json={"name": "Hacked"}, headers=b).status_code == 404
    assert client.delete(f"{BASE}/{cid}", headers=b).status_code == 404
    assert client.get(f"{BASE}/stats", headers=b).json()["total"] == 0

    still = client.get(f"{BASE}/{cid}", headers=a).json()
    assert still["name"] == "Ravi Kumar"


def test_role_permissions(client):
    owner = register_org(client, "owner@a.com")
    viewer = add_member(client, owner, "viewer")
    recruiter = add_member(client, owner, "recruiter")
    admin = add_member(client, owner, "admin")

    assert create(client, viewer).status_code == 403
    cid = create(client, recruiter).json()["id"]
    assert client.get(BASE, headers=viewer).status_code == 200
    assert client.patch(f"{BASE}/{cid}", json={"notes": "x"}, headers=viewer).status_code == 403
    assert client.patch(f"{BASE}/{cid}", json={"notes": "x"}, headers=recruiter).status_code == 200
    assert client.delete(f"{BASE}/{cid}", headers=viewer).status_code == 403
    assert client.delete(f"{BASE}/{cid}", headers=recruiter).status_code == 403
    assert client.delete(f"{BASE}/{cid}", headers=admin).status_code == 204
    assert client.get(f"{BASE}/{cid}", headers=owner).status_code == 404


def test_update_records_status_history_and_audit(client):
    h = register_org(client, "owner@a.com")
    cid = create(client, h).json()["id"]

    r = client.patch(f"{BASE}/{cid}", json={"status": "shortlisted"}, headers=h)
    assert r.status_code == 200
    history = [x["status"] for x in r.json()["status_history"]]
    assert history == ["applied", "shortlisted"]

    # Same status again adds no history entry.
    r = client.patch(f"{BASE}/{cid}", json={"status": "shortlisted", "notes": "Strong"}, headers=h)
    assert len(r.json()["status_history"]) == 2

    actions = [a["action"] for a in client.db.audit_logs.find({"target_id": cid})]
    assert "candidate.status_change" in actions
    assert "candidate.update" in actions


def test_update_rules(client):
    h = register_org(client, "owner@a.com")
    cid = create(client, h).json()["id"]
    other = create(client, h, name="Sita", email="sita@example.com").json()["id"]

    assert client.patch(f"{BASE}/{cid}", json={}, headers=h).status_code == 422
    assert client.patch(f"{BASE}/{cid}", json={"name": None}, headers=h).status_code == 422
    assert client.patch(f"{BASE}/{other}", json={"email": "ravi@example.com"}, headers=h).status_code == 409
    assert client.patch(f"{BASE}/{cid}", json={"phone": None}, headers=h).status_code == 200


def test_search_and_filter(client):
    h = register_org(client, "owner@a.com")
    create(client, h, name="Ravi Kumar", email="ravi@x.com", status="rejected")
    create(client, h, name="Sita Rao", email="sita@x.com", status="selected")
    create(client, h, name="Axb Person", email="axb@x.com")

    def names(**params):
        return sorted(c["name"] for c in client.get(BASE, params=params, headers=h).json()["items"])

    assert names(q="RAVI") == ["Ravi Kumar"]
    assert names(q="sita@x") == ["Sita Rao"]
    assert names(status="rejected") == ["Ravi Kumar"]
    assert names(q="rao", status="selected") == ["Sita Rao"]
    assert names(q="a.b") == []  # "." is literal, not a regex wildcard
    assert client.get(BASE, params={"status": "hired"}, headers=h).status_code == 422


def test_pagination(client):
    h = register_org(client, "owner@a.com")
    for i in range(25):
        create(client, h, name=f"Person {i}", email=f"p{i}@x.com")

    first = client.get(BASE, params={"page_size": 10}, headers=h).json()
    third = client.get(BASE, params={"page_size": 10, "page": 3}, headers=h).json()
    assert first["total"] == 25
    assert len(first["items"]) == 10
    assert len(third["items"]) == 5
    assert {c["id"] for c in first["items"]}.isdisjoint({c["id"] for c in third["items"]})
    assert client.get(BASE, params={"page_size": 500}, headers=h).status_code == 422


def test_stats(client):
    h = register_org(client, "owner@a.com")
    create(client, h, email="a@x.com", status="rejected")
    create(client, h, email="b@x.com", status="rejected")
    create(client, h, email="c@x.com", status="selected")
    create(client, h, email="d@x.com")

    stats = client.get(f"{BASE}/stats", headers=h).json()
    assert stats["total"] == 4
    assert stats["by_status"]["rejected"] == 2
    assert stats["by_status"]["selected"] == 1
    assert stats["by_status"]["applied"] == 1
    assert stats["by_status"]["on_hold"] == 0


def test_invalid_candidate_id_is_404(client):
    h = register_org(client, "owner@a.com")
    assert client.get(f"{BASE}/not-an-id", headers=h).status_code == 404