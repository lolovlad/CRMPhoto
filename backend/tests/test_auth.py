from fastapi.testclient import TestClient

from app.main import app
from tests.factories import PASSWORD, make_org, make_user


def test_register_login_refresh_and_logout(db):
    make_org(db, "demo-studio")
    client = TestClient(app)
    registered = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Новый клиент",
            "email": "new@example.test",
            "phone": "+79005550001",
            "password": PASSWORD,
            "organization_slug": "demo-studio",
        },
    )
    assert registered.status_code == 201, registered.text
    tokens = registered.json()
    me = client.get("/api/v1/users/me", headers={"Authorization": f"Bearer {tokens['access_token']}"})
    assert me.status_code == 200
    assert "CLIENT" in me.json()["roles"]
    refreshed = client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert refreshed.status_code == 200
    old = client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert old.status_code == 401
    logout = client.post("/api/v1/auth/logout", json={"refresh_token": refreshed.json()["refresh_token"]})
    assert logout.status_code == 200


def test_wrong_password_and_blocked_user(db):
    org = make_org(db)
    user = make_user(db, org, "user@example.test", ["CLIENT"])
    client = TestClient(app)
    bad = client.post("/api/v1/auth/login", json={"identifier": user.email, "password": "wrong-password"})
    assert bad.status_code == 401
    user.is_blocked = True
    db.commit()
    blocked = client.post("/api/v1/auth/login", json={"identifier": user.email, "password": PASSWORD})
    assert blocked.status_code == 403


def test_client_cannot_manage_clients_or_analytics(db):
    org = make_org(db)
    make_user(db, org, "client@example.test", ["CLIENT"], "Клиент")
    make_user(db, org, "owner@example.test", ["OWNER"], "Руководитель")
    client = TestClient(app)
    from tests.factories import auth_header

    client_headers = auth_header(client, "client@example.test")
    owner_headers = auth_header(client, "owner@example.test")
    assert client.get("/api/v1/clients", headers=client_headers).status_code == 403
    assert client.get("/api/v1/analytics/summary", headers=client_headers).status_code == 403
    assert client.get("/api/v1/clients", headers=owner_headers).status_code == 200
    created = client.post(
        "/api/v1/clients",
        headers=owner_headers,
        json={"full_name": "Архивный клиент", "phone": "+79007770001", "email": "arch@example.test"},
    )
    assert created.status_code == 201, created.text
