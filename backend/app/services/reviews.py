from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import AppError, not_found
from app.models import Client, Order, Review, User
from app.services.access import client_for_user, codes
from app.utils.integrity import raise_integrity


def _serialize(row: Review, client_name: str | None = None) -> dict:
    return {
        "id": row.id,
        "order_id": row.order_id,
        "client_id": row.client_id,
        "client_name": client_name,
        "rating": row.rating,
        "text": row.text,
        "created_at": row.created_at,
    }


def list_reviews(db: Session, actor: User) -> list[dict]:
    stmt = select(Review, Client.full_name).join(Client, Client.id == Review.client_id).where(
        Review.organization_id == actor.organization_id,
        Review.is_active.is_(True),
    )
    if "orders:read_all" not in codes(db, actor):
        client = client_for_user(db, actor)
        if client is None:
            return []
        stmt = stmt.where(Review.client_id == client.id)
    rows = db.execute(stmt.order_by(Review.created_at.desc())).all()
    return [_serialize(review, name) for review, name in rows]


def create_review(db: Session, actor: User, *, order_id: uuid.UUID, rating: int, text: str | None) -> dict:
    if not 1 <= rating <= 5:
        raise AppError("Оценка должна быть от 1 до 5", 422, "invalid_rating")
    client = client_for_user(db, actor)
    if client is None:
        raise AppError("Отзыв может оставить клиент заказа", 403, "forbidden")
    order = db.get(Order, order_id)
    if order is None or order.organization_id != actor.organization_id or order.client_id != client.id:
        raise not_found()
    if order.status != "COMPLETED":
        raise AppError("Отзыв доступен после завершения заказа", 409, "order_not_completed")
    review = Review(
        organization_id=actor.organization_id,
        order_id=order.id,
        client_id=client.id,
        rating=rating,
        text=text,
        is_active=True,
    )
    db.add(review)
    try:
        db.flush()
    except IntegrityError as exc:
        raise_integrity(exc)
    db.refresh(review)
    return _serialize(review, client.full_name)
