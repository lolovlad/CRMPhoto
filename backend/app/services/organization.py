from __future__ import annotations

from sqlalchemy.orm import Session

from app.core.exceptions import AppError, not_found
from app.models import Organization, User
from app.utils.time import zone


def get_organization(db: Session, actor: User) -> dict:
    org = db.get(Organization, actor.organization_id)
    if org is None:
        raise not_found()
    return {
        "id": org.id,
        "name": org.name,
        "slug": org.slug,
        "phone": org.phone,
        "email": org.email,
        "address": org.address,
        "timezone": org.timezone,
        "description": org.description,
    }


def update_organization(db: Session, actor: User, data: dict) -> dict:
    org = db.get(Organization, actor.organization_id)
    if org is None:
        raise not_found()
    if data.get("timezone"):
        zone(data["timezone"])
        org.timezone = data["timezone"]
    for field in ("name", "phone", "email", "address", "description"):
        if field in data and data[field] is not None:
            org.__setattr__(field, data[field].strip() if isinstance(data[field], str) else data[field])
    if not org.name:
        raise AppError("Укажите название", 422, "invalid_name")
    db.flush()
    return get_organization(db, actor)
