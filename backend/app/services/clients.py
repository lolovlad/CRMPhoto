from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.models import Client, ClientInteraction, User
from app.services.access import get_for_org, paginate
from app.services.loyalty import get_or_create_account
from app.utils.contacts import normalize_email, normalize_phone
from app.utils.time import utcnow


def _serialize(client: Client) -> dict:
    return {
        "id": client.id,
        "full_name": client.full_name,
        "phone": client.phone,
        "email": client.email,
        "birth_date": client.birth_date,
        "comments": client.comments,
        "preferences": client.preferences,
        "registered_at": client.registered_at,
        "is_archived": client.is_archived,
        "user_id": client.user_id,
    }


def list_clients(db: Session, actor: User, *, query: str | None, include_archived: bool, page: int, size: int) -> dict:
    stmt = select(Client).where(Client.organization_id == actor.organization_id)
    if not include_archived:
        stmt = stmt.where(Client.is_archived.is_(False))
    if query:
        pattern = f"%{query.strip()}%"
        stmt = stmt.where(or_(Client.full_name.ilike(pattern), Client.phone.ilike(pattern), Client.email.ilike(pattern)))
    stmt = stmt.order_by(Client.full_name)
    page_data = paginate(db, stmt, page, size)
    page_data["items"] = [_serialize(item) for item in page_data["items"]]
    return page_data


def get_client(db: Session, actor: User, client_id: uuid.UUID) -> dict:
    return _serialize(get_for_org(db, Client, client_id, actor.organization_id))


def create_client(
    db: Session,
    actor: User,
    *,
    full_name: str,
    phone: str | None,
    email: str | None,
    birth_date: date | None,
    comments: str | None,
    preferences: str | None,
) -> dict:
    phone_n = normalize_phone(phone) if phone else None
    email_n = normalize_email(email) if email else None
    if phone_n is None and email_n is None:
        raise AppError("Укажите телефон или электронную почту", 422, "contact_required")
    client = Client(
        organization_id=actor.organization_id,
        full_name=full_name.strip(),
        phone=phone_n,
        email=email_n,
        birth_date=birth_date,
        comments=comments,
        preferences=preferences,
        registered_at=utcnow(),
    )
    db.add(client)
    db.flush()
    get_or_create_account(db, client)
    return _serialize(client)


def update_client(db: Session, actor: User, client_id: uuid.UUID, data: dict) -> dict:
    client = get_for_org(db, Client, client_id, actor.organization_id)
    if "full_name" in data and data["full_name"] is not None:
        client.full_name = data["full_name"].strip()
    if "phone" in data:
        client.phone = normalize_phone(data["phone"]) if data["phone"] else None
    if "email" in data:
        client.email = normalize_email(data["email"]) if data["email"] else None
    for field in ("birth_date", "comments", "preferences"):
        if field in data:
            setattr(client, field, data[field])
    if client.phone is None and client.email is None:
        raise AppError("Укажите телефон или электронную почту", 422, "contact_required")
    db.flush()
    return _serialize(client)


def set_archived(db: Session, actor: User, client_id: uuid.UUID, archived: bool) -> dict:
    client = get_for_org(db, Client, client_id, actor.organization_id)
    client.is_archived = archived
    db.flush()
    return _serialize(client)


def add_interaction(db: Session, actor: User, client_id: uuid.UUID, type_: str, note: str) -> dict:
    client = get_for_org(db, Client, client_id, actor.organization_id)
    row = ClientInteraction(
        organization_id=actor.organization_id,
        client_id=client.id,
        type=type_,
        note=note,
        created_by=actor.id,
    )
    db.add(row)
    db.flush()
    db.refresh(row)
    return {"id": row.id, "type": row.type, "note": row.note, "created_at": row.created_at}


def list_interactions(db: Session, actor: User, client_id: uuid.UUID) -> list[dict]:
    get_for_org(db, Client, client_id, actor.organization_id)
    rows = db.scalars(
        select(ClientInteraction)
        .where(ClientInteraction.client_id == client_id, ClientInteraction.organization_id == actor.organization_id)
        .order_by(ClientInteraction.created_at.desc())
    ).all()
    return [{"id": row.id, "type": row.type, "note": row.note, "created_at": row.created_at} for row in rows]
