from datetime import date, timedelta
from decimal import Decimal

from fastapi.testclient import TestClient

from app.main import app
from tests.factories import auth_header, future_start, make_client, make_org, make_photographer, make_service, make_studio, make_user
from tests.test_orders import _order


def test_gallery_is_private_until_published_and_hidden_from_other_client(db):
    org = make_org(db, "demo-studio")
    make_user(db, org, "owner@example.test", ["OWNER"])
    studio = make_studio(db, org)
    service = make_service(db, org)
    photographer = make_photographer(db, org)
    customer = make_client(db, org, "Владелец заказа")
    client = TestClient(app)
    owner_headers = auth_header(client, "owner@example.test")
    order = _order(client, owner_headers, studio, service, photographer, customer)
    for status in ("SHOOTING_COMPLETED", "PROCESSING", "READY", "COMPLETED"):
        moved = client.post(f"/api/v1/orders/{order['id']}/transition", headers=owner_headers, json={"status": status})
        assert moved.status_code == 200, moved.text
    gallery = client.post("/api/v1/galleries", headers=owner_headers, json={"order_id": order["id"], "title": "Альбом"})
    assert gallery.status_code == 201, gallery.text
    uploaded = client.post(
        f"/api/v1/galleries/{gallery.json()['id']}/photos",
        headers=owner_headers,
        data={"kind": "ORIGINAL"},
        files={"file": ("shot.jpg", b"not-a-jpeg", "image/jpeg")},
    )
    assert uploaded.status_code == 415
    jpeg = bytes.fromhex(
        "ffd8ffe000104a46494600010100000100010000ffdb004300080606070605080707070909080a0c140d0c0b0b0c1912130f141d1a1f1e1d1a1c1c20242e2720222c231c1c2837292c30313434341f27393d38323c2e333432ffc0000b080001000101011100ffc4001f0000010501010101010100000000000000000102030405060708090a0bffda00080001000100003f00fbffd9"
    )
    uploaded = client.post(
        f"/api/v1/galleries/{gallery.json()['id']}/photos",
        headers=owner_headers,
        data={"kind": "ORIGINAL"},
        files={"file": ("shot.jpg", jpeg, "image/jpeg")},
    )
    assert uploaded.status_code == 201, uploaded.text
    photo_id = uploaded.json()["id"]
    registered = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Другой клиент",
            "email": "other@example.test",
            "phone": "+79006660009",
            "password": "test-password-1",
            "organization_slug": "demo-studio",
        },
    )
    other_headers = {"Authorization": f"Bearer {registered.json()['access_token']}"}
    hidden = client.get(f"/api/v1/galleries/{gallery.json()['id']}", headers=other_headers)
    assert hidden.status_code == 404
    download = client.get(f"/api/v1/photos/{photo_id}/download", headers=owner_headers)
    assert download.status_code == 200
    assert download.content.startswith(b"\xff\xd8\xff")


def test_analytics_separates_orders_payments_and_profit(db):
    org = make_org(db)
    make_user(db, org, "owner@example.test", ["OWNER"])
    client = TestClient(app)
    headers = auth_header(client, "owner@example.test")
    order = _order(
        client,
        headers,
        make_studio(db, org),
        make_service(db, org),
        make_photographer(db, org),
        make_client(db, org),
    )
    client.post("/api/v1/payments", headers=headers, json={"order_id": order["id"], "amount": "5000.00", "method": "CASHLESS", "kind": "PAYMENT"})
    today = date.today()
    expense = client.post(
        "/api/v1/expenses",
        headers=headers,
        json={"category": "Реквизит", "amount": "1000.00", "description": "Фон", "occurred_on": today.isoformat()},
    )
    assert expense.status_code == 201
    summary = client.get(
        "/api/v1/analytics/summary",
        headers=headers,
        params={"date_from": (today - timedelta(days=1)).isoformat(), "date_to": today.isoformat()},
    )
    assert summary.status_code == 200, summary.text
    body = summary.json()
    assert Decimal(str(body["booked_revenue"])) == Decimal("5000.00")
    assert Decimal(str(body["payments_received"])) == Decimal("5000.00")
    assert Decimal(str(body["expenses"])) == Decimal("1000.00")
    assert Decimal(str(body["profit"])) == Decimal("4000.00")
    assert body["order_count"] == 1
