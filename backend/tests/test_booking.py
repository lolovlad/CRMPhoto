import threading
from datetime import timedelta

from fastapi.testclient import TestClient

from app.database.session import SessionLocal
from app.main import app
from app.services.booking import create_hold
from tests.factories import auth_header, future_start, make_client, make_org, make_photographer, make_service, make_studio, make_user


def test_client_sees_photographers_for_booking_only(db):
    org = make_org(db, "demo-studio")
    make_photographer(db, org)
    client = TestClient(app)
    registered = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Клиент брони",
            "email": "booker@example.test",
            "phone": "+79006660011",
            "password": "test-password-1",
            "organization_slug": "demo-studio",
        },
    )
    headers = {"Authorization": f"Bearer {registered.json()['access_token']}"}
    people = client.get("/api/v1/bookings/photographers", headers=headers)
    assert people.status_code == 200, people.text
    assert people.json()[0]["full_name"] == "Фотограф"
    assert "phone" not in people.json()[0]
    assert client.get("/api/v1/employees", headers=headers).status_code == 403


def test_double_booking_is_rejected(db):
    org = make_org(db)
    owner = make_user(db, org, "owner@example.test", ["OWNER"], "Руководитель")
    studio = make_studio(db, org)
    service = make_service(db, org)
    photographer = make_photographer(db, org)
    start = future_start()
    results = []
    barrier = threading.Barrier(2)

    def attempt():
        session = SessionLocal()
        barrier.wait()
        try:
            create_hold(
                session,
                actor=owner,
                studio_id=studio.id,
                service_id=service.id,
                starts_at=start,
                photographer_id=photographer.id,
            )
            session.commit()
            results.append("ok")
        except Exception as exc:
            session.rollback()
            results.append(exc.__class__.__name__)
        finally:
            session.close()

    threads = [threading.Thread(target=attempt) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert results.count("ok") == 1
    assert len(results) == 2


def test_client_books_and_admin_sees_order(db):
    org = make_org(db, "demo-studio")
    make_user(db, org, "owner@example.test", ["OWNER"], "Руководитель")
    studio = make_studio(db, org)
    service = make_service(db, org)
    photographer = make_photographer(db, org)
    client = TestClient(app)
    registered = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Бронирующий",
            "email": "book@example.test",
            "phone": "+79006660002",
            "password": "test-password-1",
            "organization_slug": "demo-studio",
        },
    )
    assert registered.status_code == 201, registered.text
    headers = {"Authorization": f"Bearer {registered.json()['access_token']}"}
    start = future_start(days=4, hour=11)
    hold = client.post(
        "/api/v1/bookings/holds",
        headers=headers,
        json={
            "studio_id": str(studio.id),
            "service_id": str(service.id),
            "photographer_id": str(photographer.id),
            "starts_at": start.isoformat(),
        },
    )
    assert hold.status_code == 201, hold.text
    order = client.post("/api/v1/orders/from-hold", headers=headers, json={"hold_id": hold.json()["id"], "addon_ids": []})
    assert order.status_code == 201, order.text
    assert order.json()["status"] == "PENDING_CONFIRMATION"
    owner_headers = auth_header(client, "owner@example.test")
    listing = client.get("/api/v1/orders", headers=owner_headers)
    assert listing.status_code == 200
    assert any(item["number"] == order.json()["number"] for item in listing.json()["items"])
    overlap = client.post(
        "/api/v1/bookings/holds",
        headers=headers,
        json={
            "studio_id": str(studio.id),
            "service_id": str(service.id),
            "photographer_id": str(photographer.id),
            "starts_at": (start + timedelta(minutes=30)).isoformat(),
        },
    )
    assert overlap.status_code == 409
