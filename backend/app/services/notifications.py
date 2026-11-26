from __future__ import annotations

import logging
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import not_found
from app.models import AuditLog, Notification, User

logger = logging.getLogger(__name__)


def write_audit(
    db: Session,
    *,
    organization_id: uuid.UUID | None,
    user_id: uuid.UUID | None,
    action: str,
    entity_type: str,
    entity_id: uuid.UUID | None = None,
    details: dict | None = None,
) -> None:
    db.add(
        AuditLog(
            organization_id=organization_id,
            user_id=user_id,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            details=details,
        )
    )


def notify(
    db: Session,
    *,
    organization_id: uuid.UUID,
    user_ids: list[uuid.UUID | None],
    type_: str,
    title: str,
    body: str,
    payload: dict | None = None,
) -> list[Notification]:
    seen: set[uuid.UUID] = set()
    rows: list[Notification] = []
    for user_id in user_ids:
        if user_id is None or user_id in seen:
            continue
        seen.add(user_id)
        row = Notification(
            organization_id=organization_id,
            user_id=user_id,
            type=type_,
            title=title,
            body=body,
            payload=payload,
            is_read=False,
        )
        db.add(row)
        rows.append(row)
    db.flush()
    if not rows or get_settings().app_env == "test":
        return rows
    try:
        from app.workers.tasks import dispatch_push

        for row in rows:
            dispatch_push.delay(str(row.id))
    except Exception:
        logger.exception("Не удалось поставить уведомление в очередь")
    return rows


def list_for_user(db: Session, user: User) -> list[dict]:
    rows = db.scalars(
        select(Notification).where(Notification.user_id == user.id).order_by(Notification.created_at.desc()).limit(100)
    ).all()
    return [
        {
            "id": row.id,
            "type": row.type,
            "title": row.title,
            "body": row.body,
            "payload": row.payload,
            "is_read": row.is_read,
            "created_at": row.created_at,
        }
        for row in rows
    ]


def mark_read(db: Session, user: User, notification_id: uuid.UUID) -> dict:
    row = db.get(Notification, notification_id)
    if row is None or row.user_id != user.id:
        raise not_found()
    row.is_read = True
    return {"id": row.id, "is_read": True}


def mark_all_read(db: Session, user: User) -> dict:
    rows = db.scalars(select(Notification).where(Notification.user_id == user.id, Notification.is_read.is_(False))).all()
    for row in rows:
        row.is_read = True
    return {"updated": len(list(rows))}
