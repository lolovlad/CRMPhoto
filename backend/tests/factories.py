from datetime import date, datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models import Client, Employee, Organization, Service, ServiceCategory, Studio, StudioWorkingHours, User
from app.services.catalog import ensure_default_categories
from app.services.loyalty import get_or_create_account
from app.services.rbac_sync import set_user_roles

PASSWORD = "test-password-1"
TZ = ZoneInfo("Europe/Moscow")


def make_org(db: Session, slug: str = "studio") -> Organization:
    org = Organization(name=f"Студия {slug}", slug=slug, timezone="Europe/Moscow")
    db.add(org)
    db.flush()
    ensure_default_categories(db, org.id)
    db.commit()
    return org


def make_user(db: Session, org: Organization, email: str, roles: list[str], full_name: str = "Тест") -> User:
    user = User(
        organization_id=org.id,
        email=email,
        phone=None,
        full_name=full_name,
        password_hash=hash_password(PASSWORD),
    )
    db.add(user)
    db.flush()
    set_user_roles(db, user.id, roles)
    db.commit()
    db.refresh(user)
    return user


def auth_header(client: TestClient, email: str) -> dict:
    response = client.post("/api/v1/auth/login", json={"identifier": email, "password": PASSWORD})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def make_studio(db: Session, org: Organization) -> Studio:
    studio = Studio(organization_id=org.id, name="Зал", capacity=4, is_active=True, is_blocked=False)
    db.add(studio)
    db.flush()
    for weekday in range(7):
        db.add(StudioWorkingHours(studio_id=studio.id, weekday=weekday, opens_at=time(9, 0), closes_at=time(21, 0), is_closed=False))
    db.commit()
    return studio


def make_service(db: Session, org: Organization, minutes: int = 60) -> Service:
    category = db.scalar(select(ServiceCategory).where(ServiceCategory.organization_id == org.id, ServiceCategory.code == "INDIVIDUAL"))
    service = Service(
        organization_id=org.id,
        category_id=category.id,
        name="Портрет",
        price=Decimal("5000.00"),
        duration_minutes=minutes,
        is_active=True,
    )
    db.add(service)
    db.commit()
    return service


def make_client(db: Session, org: Organization, name: str = "Клиент") -> Client:
    client = Client(organization_id=org.id, full_name=name, phone="+79001112233", email="client@example.test", registered_at=datetime.now(TZ))
    db.add(client)
    db.flush()
    get_or_create_account(db, client)
    db.commit()
    return client


def make_photographer(db: Session, org: Organization) -> Employee:
    user = make_user(db, org, "photo@example.test", ["PHOTOGRAPHER"], "Фотограф")
    employee = Employee(organization_id=org.id, user_id=user.id, position="Фотограф", is_active=True)
    db.add(employee)
    db.commit()
    return employee


def future_start(days: int = 3, hour: int = 12) -> datetime:
    moment = datetime.combine(date.today() + timedelta(days=days), time(hour, 0), tzinfo=TZ)
    return moment
