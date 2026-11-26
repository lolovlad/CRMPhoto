from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models import Order, Payment, User
from app.services.access import client_for_user, codes


def list_payments(db: Session, actor: User) -> list[dict]:
    stmt = (
        select(Payment)
        .options(selectinload(Payment.order))
        .where(Payment.organization_id == actor.organization_id)
        .order_by(Payment.created_at.desc())
    )
    perms = codes(db, actor)
    if "payments:read_all" not in perms:
        client = client_for_user(db, actor)
        if client is None or "payments:read_own" not in perms:
            return []
        stmt = stmt.where(Payment.order_id.in_(select(Order.id).where(Order.client_id == client.id)))
    rows = db.scalars(stmt).all()
    return [
        {
            "id": row.id,
            "order_id": row.order_id,
            "order_number": row.order.number if row.order else None,
            "amount": row.amount,
            "method": row.method,
            "kind": row.kind,
            "comment": row.comment,
            "created_at": row.created_at,
        }
        for row in rows
    ]
