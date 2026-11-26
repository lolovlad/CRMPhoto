from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.exceptions import AppError, not_found
from app.domain.status import RETOUCH_TRANSITIONS
from app.models import Employee, Gallery, Order, RetouchHistory, RetouchTask, User
from app.services.access import can_read_order, codes, employee_for_user, roles
from app.services.orders import apply_status, load_order
from app.utils.time import ensure_aware


def _serialize(task: RetouchTask) -> dict:
    return {
        "id": task.id,
        "order_id": task.order_id,
        "order_number": task.order.number if task.order else None,
        "gallery_id": task.gallery_id,
        "assignee_id": task.assignee_id,
        "assignee_name": task.assignee.user.full_name if task.assignee and task.assignee.user else None,
        "status": task.status,
        "due_at": task.due_at,
        "comment": task.comment,
        "history": [
            {
                "from_status": item.from_status,
                "to_status": item.to_status,
                "comment": item.comment,
                "created_at": item.created_at,
            }
            for item in sorted(task.history, key=lambda row: row.created_at or "")
        ],
    }


def _query():
    return (
        selectinload(RetouchTask.order),
        selectinload(RetouchTask.history),
        selectinload(RetouchTask.assignee).selectinload(Employee.user),
    )


def _visible(db: Session, actor: User, task: RetouchTask) -> bool:
    if "orders:read_all" in codes(db, actor):
        return True
    employee = employee_for_user(db, actor)
    if employee is not None and task.assignee_id == employee.id:
        return True
    return task.order is not None and can_read_order(db, actor, task.order)


def list_tasks(db: Session, actor: User) -> list[dict]:
    stmt = select(RetouchTask).options(*_query()).where(RetouchTask.organization_id == actor.organization_id)
    rows = db.scalars(stmt.order_by(RetouchTask.created_at.desc())).all()
    return [_serialize(row) for row in rows if _visible(db, actor, row)]


def get_task(db: Session, actor: User, task_id: uuid.UUID) -> dict:
    task = db.scalar(
        select(RetouchTask).options(*_query()).where(RetouchTask.id == task_id, RetouchTask.organization_id == actor.organization_id)
    )
    if task is None or not _visible(db, actor, task):
        raise not_found()
    return _serialize(task)


def create_task(db: Session, actor: User, *, order_id: uuid.UUID, assignee_id: uuid.UUID | None, due_at, comment: str | None) -> dict:
    order = db.scalar(select(Order).where(Order.id == order_id, Order.organization_id == actor.organization_id))
    if order is None or not can_read_order(db, actor, order):
        raise not_found()
    perms = codes(db, actor)
    employee = employee_for_user(db, actor)
    is_owner_photo = employee is not None and order.photographer_id == employee.id
    if "orders:write" not in perms and not is_owner_photo:
        raise AppError("Недостаточно прав", 403, "forbidden")
    if order.status not in {"SHOOTING_COMPLETED", "PROCESSING", "READY"}:
        raise AppError("Передать материалы можно после завершения съёмки", 409, "invalid_transition")
    assignee = None
    status = "NOT_ASSIGNED"
    if assignee_id is not None:
        assignee = db.scalar(
            select(Employee).options(selectinload(Employee.user)).where(Employee.id == assignee_id, Employee.organization_id == actor.organization_id)
        )
        if assignee is None or "RETOUCHER" not in roles(db, assignee.user):
            raise AppError("Выберите ретушёра", 400, "not_retoucher")
        status = "ASSIGNED"
    gallery = db.scalar(select(Gallery).where(Gallery.order_id == order.id).order_by(Gallery.created_at.desc()))
    task = RetouchTask(
        organization_id=actor.organization_id,
        order_id=order.id,
        gallery_id=gallery.id if gallery else None,
        assignee_id=assignee.id if assignee else None,
        status=status,
        due_at=ensure_aware(due_at) if due_at else None,
        comment=comment,
    )
    db.add(task)
    db.flush()
    db.add(RetouchHistory(task_id=task.id, from_status=None, to_status=status, changed_by=actor.id, comment=comment))
    if order.status == "SHOOTING_COMPLETED":
        apply_status(db, actor, order, "PROCESSING", "Передано на ретушь")
    db.flush()
    return get_task(db, actor, task.id)


def transition_task(db: Session, actor: User, task_id: uuid.UUID, target: str, comment: str | None) -> dict:
    task = db.scalar(
        select(RetouchTask).options(selectinload(RetouchTask.order)).where(RetouchTask.id == task_id, RetouchTask.organization_id == actor.organization_id).with_for_update()
    )
    if task is None:
        raise not_found()
    employee = employee_for_user(db, actor)
    if "orders:write" not in codes(db, actor) and (employee is None or task.assignee_id != employee.id):
        raise AppError("Недостаточно прав", 403, "forbidden")
    if target not in RETOUCH_TRANSITIONS.get(task.status, set()):
        raise AppError("Недопустимый переход статуса обработки", 409, "invalid_transition")
    previous = task.status
    task.status = target
    db.add(RetouchHistory(task_id=task.id, from_status=previous, to_status=target, changed_by=actor.id, comment=comment))
    if target == "READY" and task.order and task.order.status == "PROCESSING":
        apply_status(db, actor, task.order, "READY", "Обработка завершена")
    db.flush()
    return get_task(db, actor, task.id)
