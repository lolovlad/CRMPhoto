from decimal import Decimal

from fastapi.testclient import TestClient

from app.main import app
from tests.factories import auth_header, future_start, make_client, make_org, make_photographer, make_service, make_studio, make_user


def _order(client, headers, studio, service, photographer, customer):
    response = client.post(
        "/api/v1/orders",
        headers=headers,
        json={
            "client_id": str(customer.id),
            "service_id": str(service.id),
            "studio_id": str(studio.id),
            "photographer_id": str(photographer.id),
            "starts_at": future_start(days=5).isoformat(),
            "status": "CONFIRMED",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_payment_debt_and_refund(db):
    org = make_org(db)
    make_user(db, org, "owner@example.test", ["OWNER"])
    studio = make_studio(db, org)
    service = make_service(db, org)
    photographer = make_photographer(db, org)
    customer = make_client(db, org)
    client = TestClient(app)
    headers = auth_header(client, "owner@example.test")
    order = _order(client, headers, studio, service, photographer, customer)
    partial = client.post(
        "/api/v1/payments",
        headers=headers,
        json={"order_id": order["id"], "amount": "2000.00", "method": "CASH", "kind": "PREPAYMENT"},
    )
    assert partial.status_code == 201, partial.text
    balance = client.get(f"/api/v1/orders/{order['id']}/balance", headers=headers)
    assert balance.status_code == 200
    assert Decimal(str(balance.json()["debt"])) == Decimal("3000.00")
    too_much = client.post(
        "/api/v1/payments",
        headers=headers,
        json={"order_id": order["id"], "amount": "99999.00", "method": "CASH", "kind": "PAYMENT"},
    )
    assert too_much.status_code == 400
    refund = client.post(
        "/api/v1/payments",
        headers=headers,
        json={"order_id": order["id"], "amount": "500.00", "method": "CASH", "kind": "REFUND"},
    )
    assert refund.status_code == 201, refund.text
    balance = client.get(f"/api/v1/orders/{order['id']}/balance", headers=headers)
    assert Decimal(str(balance.json()["debt"])) == Decimal("3500.00")


def test_invalid_transition(db):
    org = make_org(db)
    make_user(db, org, "owner@example.test", ["OWNER"])
    order = _order(
        TestClient(app),
        auth_header(TestClient(app), "owner@example.test"),
        make_studio(db, org),
        make_service(db, org),
        make_photographer(db, org),
        make_client(db, org),
    )
    client = TestClient(app)
    headers = auth_header(client, "owner@example.test")
    response = client.post(f"/api/v1/orders/{order['id']}/transition", headers=headers, json={"status": "COMPLETED"})
    assert response.status_code == 409


def test_organizations_are_isolated(db):
    first = make_org(db, "one")
    second = make_org(db, "two")
    make_user(db, first, "owner1@example.test", ["OWNER"])
    make_user(db, second, "owner2@example.test", ["OWNER"])
    client = TestClient(app)
    headers = auth_header(client, "owner1@example.test")
    created = client.post("/api/v1/clients", headers=headers, json={"full_name": "Только первая", "phone": "+79008880001"})
    assert created.status_code == 201
    other = auth_header(client, "owner2@example.test")
    listing = client.get("/api/v1/clients", headers=other)
    assert listing.json()["total"] == 0
    hidden = client.get(f"/api/v1/clients/{created.json()['id']}", headers=other)
    assert hidden.status_code == 404
