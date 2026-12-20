REGISTER = {
    "name": "Asha Rao",
    "email": "Asha@Example.com",
    "password": "correct-horse-battery",
    "organization_name": "Acme Corp",
    "organization_type": "company",
}


def register(client, **overrides):
    return client.post("/api/auth/register", json={**REGISTER, **overrides})


def auth_header(token):
    return {"Authorization": f"Bearer {token}"}


def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_register_creates_owner_and_organization(client):
    r = register(client)
    assert r.status_code == 201
    me = client.get("/api/auth/me", headers=auth_header(r.json()["access_token"])).json()
    assert me["email"] == "asha@example.com"
    assert me["memberships"][0]["role"] == "owner"
    assert client.db.organizations.count_documents({}) == 1
    assert "password_hash" not in me


def test_password_is_hashed_not_stored_plain(client):
    register(client)
    stored = client.db.users.find_one({})
    assert stored["password_hash"] != REGISTER["password"]
    assert stored["password_hash"].startswith("$argon2")


def test_duplicate_email_rejected_case_insensitive(client):
    assert register(client).status_code == 201
    r = register(client, email="ASHA@example.com")
    assert r.status_code == 409
    assert client.db.organizations.count_documents({}) == 1


def test_weak_password_and_bad_input_rejected(client):
    assert register(client, password="short").status_code == 422
    assert register(client, email="not-an-email").status_code == 422
    assert register(client, organization_type="agency").status_code == 422


def test_login_success_and_failures(client):
    register(client)
    ok = client.post("/api/auth/login", json={"email": "asha@example.com", "password": REGISTER["password"]})
    assert ok.status_code == 200
    assert "access_token" in ok.json()
    bad_pw = client.post("/api/auth/login", json={"email": "asha@example.com", "password": "wrong-password"})
    assert bad_pw.status_code == 401
    unknown = client.post("/api/auth/login", json={"email": "nobody@example.com", "password": "whatever123"})
    assert unknown.status_code == 401
    assert bad_pw.json() == unknown.json()


def test_me_requires_valid_token(client):
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/auth/me", headers=auth_header("garbage")).status_code == 401


def test_refresh_token_cannot_be_used_as_access_token(client):
    register(client)
    refresh_cookie = client.cookies.get("refresh_token")
    assert refresh_cookie
    assert client.get("/api/auth/me", headers=auth_header(refresh_cookie)).status_code == 401


def test_refresh_and_logout_flow(client):
    register(client)
    r = client.post("/api/auth/refresh")
    assert r.status_code == 200
    assert client.get("/api/auth/me", headers=auth_header(r.json()["access_token"])).status_code == 200
    assert client.post("/api/auth/logout").status_code == 204
    client.cookies.clear()
    assert client.post("/api/auth/refresh").status_code == 401


def test_audit_log_written_for_register_and_login(client):
    register(client)
    client.post("/api/auth/login", json={"email": "asha@example.com", "password": REGISTER["password"]})
    actions = [a["action"] for a in client.db.audit_logs.find({})]
    assert actions == ["auth.register", "auth.login"]