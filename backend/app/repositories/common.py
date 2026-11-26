"""Повторно используемые запросы к данным организации."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session


def page(db: Session, stmt, page_number: int, size: int):
    page_number = max(page_number, 1)
    size = min(max(size, 1), 100)
    total = db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery())) or 0
    items = list(db.scalars(stmt.offset((page_number - 1) * size).limit(size)).all())
    return items, int(total), page_number, size
