from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError, not_found
from app.models import User
from app.services.access import roles
from app.services.auth import profile, revoke_all_refresh_tokens
from app.services.notifications import write_audit


def list_users(db: Session, actor: User) -> list[dict]:
    rows = db.scalars(select(User).where(User.organization_id == actor.organization_id).order_by(User.full_name)).all()
    return [profile(db, row) for row in rows]


def set_blocked(db: Session, actor: User, user_id: uuid.UUID, blocked: bool) -> dict:
    user = db.get(User, user_id)
    if user is None or user.organization_id != actor.organization_id:
        raise not_found()
    if user.id == actor.id:
        raise AppError("Нельзя заблокировать свою учётную запись", 400, "self_block")
    if "OWNER" in roles(db, user) and "OWNER" not in roles(db, actor):
        raise AppError("Недостаточно прав", 403, "forbidden")
    user.is_blocked = blocked
    if blocked:
        revoke_all_refresh_tokens(db, user.id)
    write_audit(
        db,
        organization_id=actor.organization_id,
        user_id=actor.id,
        action="user.block" if blocked else "user.unblock",
        entity_type="user",
        entity_id=user.id,
    )
    return profile(db, user)
