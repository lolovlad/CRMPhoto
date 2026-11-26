from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.deps import permission_codes, role_codes
from app.core.exceptions import not_found
from app.models import Client, Employee, Order, RetouchTask, User


def codes(db: Session, user: User) -> set[str]:
    cache: dict = db.info.setdefault("permission_cache", {})
    if user.id not in cache:
        cache[user.id] = permission_codes(db, user.id)
    return cache[user.id]


def roles(db: Session, user: User) -> set[str]:
    cache: dict = db.info.setdefault("role_cache", {})
    if user.id not in cache:
        cache[user.id] = role_codes(db, user.id)
    return cache[user.id]


def clear_access_cache(db: Session) -> None:
    db.info.pop("permission_cache", None)
    db.info.pop("role_cache", None)


def get_for_org(db: Session, model, object_id: uuid.UUID, organization_id: uuid.UUID):
    obj = db.get(model, object_id)
    if obj is None or getattr(obj, "organization_id", None) != organization_id:
        raise not_found()
    return obj


def employee_for_user(db: Session, user: User) -> Employee | None:
    return db.scalar(
        select(Employee).where(
            Employee.user_id == user.id,
            Employee.organization_id == user.organization_id,
        )
    )


def client_for_user(db: Session, user: User) -> Client | None:
    return db.scalar(
        select(Client).where(
            Client.user_id == user.id,
            Client.organization_id == user.organization_id,
        )
    )


def can_read_order(db: Session, user: User, order: Order) -> bool:
    if order.organization_id != user.organization_id:
        return False
    perms = codes(db, user)
    if "orders:read_all" in perms:
        return True
    if "orders:read_own" in perms:
        client = client_for_user(db, user)
        if client is not None and order.client_id == client.id:
            return True
    if "orders:read_assigned" in perms:
        employee = employee_for_user(db, user)
        if employee is None:
            return False
        if order.photographer_id == employee.id:
            return True
        task_id = db.scalar(
            select(RetouchTask.id).where(
                RetouchTask.order_id == order.id,
                RetouchTask.assignee_id == employee.id,
            )
        )
        if task_id is not None:
            return True
    return False


def paginate(db: Session, stmt, page_number: int, size: int):
    from app.repositories.common import page

    items, total, current, current_size = page(db, stmt, page_number, size)
    return {"items": items, "total": total, "page": current, "size": current_size}
