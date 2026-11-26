from __future__ import annotations

import uuid
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.exceptions import AppError, not_found
from app.models import Service, ServiceAddon, ServiceCategory, User
from app.services.access import codes
from app.utils.money import money

CATEGORIES = (
    ("INDIVIDUAL", "Индивидуальная фотосессия"),
    ("FAMILY", "Семейная фотосессия"),
    ("WEDDING", "Свадебная фотосессия"),
    ("CHILDREN", "Детская фотосессия"),
    ("PRODUCT", "Предметная съёмка"),
    ("BUSINESS", "Деловой портрет"),
    ("STUDIO_RENTAL", "Аренда фотостудии"),
)


def ensure_default_categories(db: Session, organization_id: uuid.UUID) -> None:
    existing = {
        row.code
        for row in db.scalars(select(ServiceCategory).where(ServiceCategory.organization_id == organization_id)).all()
    }
    for index, (code, name) in enumerate(CATEGORIES):
        if code not in existing:
            db.add(ServiceCategory(organization_id=organization_id, code=code, name=name, sort_order=index))
    db.flush()


def _addon(row: ServiceAddon) -> dict:
    return {
        "id": row.id,
        "name": row.name,
        "description": row.description,
        "price": row.price,
        "extra_minutes": row.extra_minutes,
        "is_active": row.is_active,
    }


def _service(row: Service, *, include_inactive_addons: bool) -> dict:
    addons = row.addons if include_inactive_addons else [item for item in row.addons if item.is_active]
    return {
        "id": row.id,
        "category_id": row.category_id,
        "category_code": row.category.code,
        "category_name": row.category.name,
        "name": row.name,
        "description": row.description,
        "price": row.price,
        "duration_minutes": row.duration_minutes,
        "image_object_key": row.image_object_key,
        "is_active": row.is_active,
        "addons": [_addon(item) for item in addons],
    }


def list_categories(db: Session, actor: User) -> list[dict]:
    rows = db.scalars(
        select(ServiceCategory)
        .where(ServiceCategory.organization_id == actor.organization_id)
        .order_by(ServiceCategory.sort_order)
    ).all()
    return [{"id": row.id, "code": row.code, "name": row.name, "description": row.description} for row in rows]


def list_services(db: Session, actor: User, *, category_id: uuid.UUID | None, include_inactive: bool) -> list[dict]:
    stmt = (
        select(Service)
        .options(selectinload(Service.category), selectinload(Service.addons))
        .where(Service.organization_id == actor.organization_id)
        .order_by(Service.name)
    )
    if category_id:
        stmt = stmt.where(Service.category_id == category_id)
    if not include_inactive or "services:write" not in codes(db, actor):
        stmt = stmt.where(Service.is_active.is_(True))
    return [_service(row, include_inactive_addons="services:write" in codes(db, actor)) for row in db.scalars(stmt).all()]


def get_service(db: Session, actor: User, service_id: uuid.UUID) -> dict:
    row = db.scalar(
        select(Service)
        .options(selectinload(Service.category), selectinload(Service.addons))
        .where(Service.id == service_id, Service.organization_id == actor.organization_id)
    )
    if row is None or (not row.is_active and "services:write" not in codes(db, actor)):
        raise not_found()
    return _service(row, include_inactive_addons="services:write" in codes(db, actor))


def _category(db: Session, actor: User, category_id: uuid.UUID) -> ServiceCategory:
    row = db.get(ServiceCategory, category_id)
    if row is None or row.organization_id != actor.organization_id:
        raise not_found()
    return row


def create_service(db: Session, actor: User, data: dict) -> dict:
    _category(db, actor, data["category_id"])
    if data["price"] < 0 or data["duration_minutes"] <= 0:
        raise AppError("Укажите стоимость и длительность", 422, "invalid_service")
    row = Service(
        organization_id=actor.organization_id,
        category_id=data["category_id"],
        name=data["name"].strip(),
        description=data.get("description"),
        price=money(data["price"]),
        duration_minutes=data["duration_minutes"],
        is_active=data.get("is_active", True),
    )
    db.add(row)
    db.flush()
    return get_service(db, actor, row.id)


def update_service(db: Session, actor: User, service_id: uuid.UUID, data: dict) -> dict:
    row = db.scalar(select(Service).where(Service.id == service_id, Service.organization_id == actor.organization_id))
    if row is None:
        raise not_found()
    if data.get("category_id"):
        _category(db, actor, data["category_id"])
        row.category_id = data["category_id"]
    for field in ("name", "description", "is_active"):
        if field in data and data[field] is not None:
            setattr(row, field, data[field].strip() if field == "name" else data[field])
    if data.get("price") is not None:
        row.price = money(data["price"])
    if data.get("duration_minutes") is not None:
        if data["duration_minutes"] <= 0:
            raise AppError("Длительность должна быть больше нуля", 422, "invalid_service")
        row.duration_minutes = data["duration_minutes"]
    db.flush()
    return get_service(db, actor, row.id)


def add_addon(db: Session, actor: User, service_id: uuid.UUID, data: dict) -> dict:
    service = db.scalar(select(Service).where(Service.id == service_id, Service.organization_id == actor.organization_id))
    if service is None:
        raise not_found()
    db.add(
        ServiceAddon(
            service_id=service.id,
            name=data["name"].strip(),
            description=data.get("description"),
            price=money(data["price"]),
            extra_minutes=data.get("extra_minutes", 0),
            is_active=True,
        )
    )
    db.flush()
    return get_service(db, actor, service.id)


def update_addon(db: Session, actor: User, service_id: uuid.UUID, addon_id: uuid.UUID, data: dict) -> dict:
    addon = db.get(ServiceAddon, addon_id)
    service = db.get(Service, service_id)
    if addon is None or service is None or addon.service_id != service.id or service.organization_id != actor.organization_id:
        raise not_found()
    if data.get("name"):
        addon.name = data["name"].strip()
    if "description" in data:
        addon.description = data["description"]
    if data.get("price") is not None:
        addon.price = money(data["price"])
    if data.get("extra_minutes") is not None:
        addon.extra_minutes = data["extra_minutes"]
    if data.get("is_active") is not None:
        addon.is_active = data["is_active"]
    db.flush()
    return get_service(db, actor, service.id)


def set_image_key(db: Session, actor: User, service_id: uuid.UUID, object_key: str) -> dict:
    service = db.scalar(select(Service).where(Service.id == service_id, Service.organization_id == actor.organization_id))
    if service is None:
        raise not_found()
    service.image_object_key = object_key
    db.flush()
    return get_service(db, actor, service.id)
