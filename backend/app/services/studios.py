from __future__ import annotations

import uuid
from datetime import time

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.exceptions import AppError, not_found
from app.models import Booking, Studio, StudioWorkingHours, StudioZone, User
from app.services.booking import ACTIVE_STATUSES
from app.utils.time import ensure_aware


def _hours(row: StudioWorkingHours) -> dict:
    return {
        "weekday": row.weekday,
        "opens_at": row.opens_at,
        "closes_at": row.closes_at,
        "is_closed": row.is_closed,
    }


def _zone(row: StudioZone) -> dict:
    return {"id": row.id, "name": row.name, "description": row.description, "sort_order": row.sort_order}


def _studio(row: Studio) -> dict:
    return {
        "id": row.id,
        "name": row.name,
        "description": row.description,
        "capacity": row.capacity,
        "is_blocked": row.is_blocked,
        "is_active": row.is_active,
        "zones": [_zone(item) for item in sorted(row.zones, key=lambda item: item.sort_order)],
        "hours": [_hours(item) for item in sorted(row.hours, key=lambda item: item.weekday)],
    }


def _load(db: Session, actor: User, studio_id: uuid.UUID) -> Studio:
    row = db.scalar(
        select(Studio)
        .options(selectinload(Studio.zones), selectinload(Studio.hours))
        .where(Studio.id == studio_id, Studio.organization_id == actor.organization_id)
    )
    if row is None:
        raise not_found()
    return row


def list_studios(db: Session, actor: User, include_inactive: bool) -> list[dict]:
    stmt = (
        select(Studio)
        .options(selectinload(Studio.zones), selectinload(Studio.hours))
        .where(Studio.organization_id == actor.organization_id)
        .order_by(Studio.name)
    )
    if not include_inactive:
        stmt = stmt.where(Studio.is_active.is_(True))
    return [_studio(row) for row in db.scalars(stmt).all()]


def create_studio(db: Session, actor: User, data: dict) -> dict:
    studio = Studio(
        organization_id=actor.organization_id,
        name=data["name"].strip(),
        description=data.get("description"),
        capacity=data.get("capacity", 1),
        is_active=True,
        is_blocked=False,
    )
    db.add(studio)
    db.flush()
    for weekday in range(7):
        db.add(
            StudioWorkingHours(
                studio_id=studio.id,
                weekday=weekday,
                opens_at=time(10, 0),
                closes_at=time(21, 0),
                is_closed=False,
            )
        )
    db.flush()
    return _studio(_load(db, actor, studio.id))


def update_studio(db: Session, actor: User, studio_id: uuid.UUID, data: dict) -> dict:
    studio = _load(db, actor, studio_id)
    if data.get("name"):
        studio.name = data["name"].strip()
    if "description" in data:
        studio.description = data["description"]
    if data.get("capacity") is not None:
        if data["capacity"] < 1:
            raise AppError("Вместимость должна быть больше нуля", 422, "invalid_capacity")
        studio.capacity = data["capacity"]
    if data.get("is_active") is not None:
        studio.is_active = data["is_active"]
    db.flush()
    return _studio(studio)


def set_blocked(db: Session, actor: User, studio_id: uuid.UUID, blocked: bool) -> dict:
    studio = _load(db, actor, studio_id)
    studio.is_blocked = blocked
    db.flush()
    return _studio(studio)


def replace_hours(db: Session, actor: User, studio_id: uuid.UUID, items: list[dict]) -> dict:
    studio = _load(db, actor, studio_id)
    if len(items) != 7 or {item["weekday"] for item in items} != set(range(7)):
        raise AppError("Передайте часы работы на все 7 дней", 422, "invalid_hours")
    studio.hours.clear()
    db.flush()
    for item in items:
        if not item["is_closed"] and (item["opens_at"] is None or item["closes_at"] is None or item["closes_at"] <= item["opens_at"]):
            raise AppError("Укажите корректные часы работы", 422, "invalid_hours")
        studio.hours.append(
            StudioWorkingHours(
                weekday=item["weekday"],
                opens_at=item["opens_at"],
                closes_at=item["closes_at"],
                is_closed=item["is_closed"],
            )
        )
    db.flush()
    return _studio(studio)


def add_zone(db: Session, actor: User, studio_id: uuid.UUID, name: str, description: str | None) -> dict:
    studio = _load(db, actor, studio_id)
    db.add(StudioZone(studio_id=studio.id, name=name.strip(), description=description, sort_order=len(studio.zones)))
    db.flush()
    return _studio(_load(db, actor, studio.id))


def update_zone(db: Session, actor: User, zone_id: uuid.UUID, data: dict) -> dict:
    zone = db.get(StudioZone, zone_id)
    if zone is None:
        raise not_found()
    studio = _load(db, actor, zone.studio_id)
    if data.get("name"):
        zone.name = data["name"].strip()
    if "description" in data:
        zone.description = data["description"]
    db.flush()
    return _studio(studio)


def delete_zone(db: Session, actor: User, zone_id: uuid.UUID) -> None:
    zone = db.get(StudioZone, zone_id)
    if zone is None:
        raise not_found()
    _load(db, actor, zone.studio_id)
    db.delete(zone)


def studio_bookings(db: Session, actor: User, studio_id: uuid.UUID, start, end) -> list[dict]:
    studio = _load(db, actor, studio_id)
    rows = db.scalars(
        select(Booking)
        .where(
            Booking.studio_id == studio.id,
            Booking.status.in_(ACTIVE_STATUSES),
            Booking.starts_at < ensure_aware(end),
            Booking.ends_at > ensure_aware(start),
        )
        .order_by(Booking.starts_at)
    ).all()
    return [
        {
            "id": row.id,
            "starts_at": row.starts_at,
            "ends_at": row.ends_at,
            "status": row.status,
            "photographer_id": row.photographer_id,
            "client_id": row.client_id,
            "service_id": row.service_id,
        }
        for row in rows
    ]
