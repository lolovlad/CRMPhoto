from __future__ import annotations

import uuid
from datetime import date, time

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.exceptions import AppError, not_found
from app.core.rbac import GRANTABLE_BY_ADMIN, STAFF_ROLES
from app.core.security import hash_password, validate_password_strength
from app.models import Employee, EmployeeSchedule, Order, User
from app.services.access import codes, employee_for_user, get_for_org, roles
from app.services.auth import revoke_all_refresh_tokens
from app.services.notifications import write_audit
from app.services.orders import order_options, serialize_order
from app.services.rbac_sync import set_user_roles
from app.utils.contacts import normalize_email, normalize_phone
from app.utils.integrity import raise_integrity
from app.utils.time import utcnow


def _serialize(db: Session, actor: User, employee: Employee) -> dict:
    perms = codes(db, actor)
    show_contacts = "employees:write" in perms or "users:read" in perms
    return {
        "id": employee.id,
        "user_id": employee.user_id,
        "full_name": employee.user.full_name,
        "position": employee.position,
        "bio": employee.bio,
        "hire_date": employee.hire_date,
        "is_active": employee.is_active,
        "is_blocked": employee.user.is_blocked,
        "email": employee.user.email if show_contacts else None,
        "phone": employee.user.phone if show_contacts else None,
        "roles": sorted(roles(db, employee.user)),
    }


def _load(db: Session, actor: User, employee_id: uuid.UUID) -> Employee:
    employee = db.scalar(
        select(Employee)
        .options(selectinload(Employee.user), selectinload(Employee.schedules))
        .where(Employee.id == employee_id, Employee.organization_id == actor.organization_id)
    )
    if employee is None:
        raise not_found()
    return employee


def list_employees(db: Session, actor: User, role: str | None) -> list[dict]:
    rows = db.scalars(
        select(Employee)
        .options(selectinload(Employee.user))
        .where(Employee.organization_id == actor.organization_id)
        .order_by(Employee.position)
    ).all()
    result = []
    for employee in rows:
        if role and role not in roles(db, employee.user):
            continue
        result.append(_serialize(db, actor, employee))
    return result


def _guard_roles(db: Session, actor: User, role_list: list[str]) -> None:
    unknown = set(role_list) - set(STAFF_ROLES) - {"CLIENT"}
    if unknown:
        raise AppError("Нельзя назначить эту роль", 400, "invalid_role")
    if "OWNER" in role_list and "OWNER" not in roles(db, actor):
        raise AppError("Только руководитель может назначать роль руководителя", 403, "forbidden")
    if "OWNER" not in roles(db, actor) and not set(role_list).issubset(GRANTABLE_BY_ADMIN):
        raise AppError("Недостаточно прав для назначения ролей", 403, "forbidden")


def create_employee(db: Session, actor: User, data: dict) -> dict:
    _guard_roles(db, actor, data["roles"])
    validate_password_strength(data["password"])
    user = User(
        organization_id=actor.organization_id,
        full_name=data["full_name"].strip(),
        email=normalize_email(data["email"]) if data.get("email") else None,
        phone=normalize_phone(data["phone"]) if data.get("phone") else None,
        password_hash=hash_password(data["password"]),
    )
    if user.email is None and user.phone is None:
        raise AppError("Укажите телефон или электронную почту", 422, "contact_required")
    db.add(user)
    try:
        db.flush()
    except IntegrityError as exc:
        raise_integrity(exc)
    set_user_roles(db, user.id, data["roles"])
    employee = Employee(
        organization_id=actor.organization_id,
        user_id=user.id,
        position=data["position"].strip(),
        bio=data.get("bio"),
        hire_date=data.get("hire_date"),
        is_active=True,
    )
    db.add(employee)
    db.flush()
    write_audit(db, organization_id=actor.organization_id, user_id=actor.id, action="employee.create", entity_type="employee", entity_id=employee.id)
    employee.user = user
    return _serialize(db, actor, employee)


def update_employee(db: Session, actor: User, employee_id: uuid.UUID, data: dict) -> dict:
    employee = _load(db, actor, employee_id)
    if data.get("roles") is not None:
        _guard_roles(db, actor, data["roles"])
        set_user_roles(db, employee.user_id, data["roles"])
    if data.get("full_name"):
        employee.user.full_name = data["full_name"].strip()
    if "email" in data and data["email"] is not None:
        employee.user.email = normalize_email(data["email"]) if data["email"] else None
    if "phone" in data and data["phone"] is not None:
        employee.user.phone = normalize_phone(data["phone"]) if data["phone"] else None
    if data.get("position"):
        employee.position = data["position"].strip()
    if "bio" in data:
        employee.bio = data["bio"]
    if "hire_date" in data:
        employee.hire_date = data["hire_date"]
    try:
        db.flush()
    except IntegrityError as exc:
        raise_integrity(exc)
    return _serialize(db, actor, employee)


def set_blocked(db: Session, actor: User, employee_id: uuid.UUID, blocked: bool) -> dict:
    employee = _load(db, actor, employee_id)
    if employee.user_id == actor.id:
        raise AppError("Нельзя заблокировать свою учётную запись", 400, "self_block")
    if "OWNER" in roles(db, employee.user) and "OWNER" not in roles(db, actor):
        raise AppError("Недостаточно прав", 403, "forbidden")
    employee.user.is_blocked = blocked
    employee.is_active = not blocked
    if blocked:
        revoke_all_refresh_tokens(db, employee.user_id)
    write_audit(
        db,
        organization_id=actor.organization_id,
        user_id=actor.id,
        action="employee.block" if blocked else "employee.unblock",
        entity_type="employee",
        entity_id=employee.id,
    )
    return _serialize(db, actor, employee)


def replace_schedule(db: Session, actor: User, employee_id: uuid.UUID, items: list[dict]) -> list[dict]:
    employee = _load(db, actor, employee_id)
    if len(items) != 7 or {item["weekday"] for item in items} != set(range(7)):
        raise AppError("Передайте график на все 7 дней недели", 422, "invalid_schedule")
    employee.schedules.clear()
    db.flush()
    for item in items:
        if not item["is_day_off"]:
            if item["start_time"] is None or item["end_time"] is None or item["end_time"] <= item["start_time"]:
                raise AppError("Укажите корректное время рабочего дня", 422, "invalid_schedule")
        employee.schedules.append(
            EmployeeSchedule(
                weekday=item["weekday"],
                start_time=item["start_time"],
                end_time=item["end_time"],
                is_day_off=item["is_day_off"],
            )
        )
    db.flush()
    return [
        {"weekday": row.weekday, "start_time": row.start_time, "end_time": row.end_time, "is_day_off": row.is_day_off}
        for row in sorted(employee.schedules, key=lambda row: row.weekday)
    ]


def get_schedule(db: Session, actor: User, employee_id: uuid.UUID) -> list[dict]:
    employee = _load(db, actor, employee_id)
    return [
        {"weekday": row.weekday, "start_time": row.start_time, "end_time": row.end_time, "is_day_off": row.is_day_off}
        for row in sorted(employee.schedules, key=lambda row: row.weekday)
    ]


def employee_orders(db: Session, actor: User, employee_id: uuid.UUID) -> list[dict]:
    employee = _load(db, actor, employee_id)
    rows = db.scalars(
        select(Order).options(*order_options()).where(Order.photographer_id == employee.id).order_by(Order.starts_at.desc())
    ).all()
    return [serialize_order(row, detailed=False) for row in rows if row.organization_id == actor.organization_id]


def employee_stats(db: Session, actor: User, employee_id: uuid.UUID) -> dict:
    employee = _load(db, actor, employee_id)
    base = select(func.count()).select_from(Order).where(Order.photographer_id == employee.id)
    now = utcnow()
    assigned = db.scalar(base) or 0
    completed = db.scalar(base.where(Order.status == "COMPLETED")) or 0
    cancelled = db.scalar(base.where(Order.status == "CANCELLED")) or 0
    upcoming = db.scalar(
        base.where(Order.status.in_(("CONFIRMED", "PENDING_CONFIRMATION", "NEW")), Order.starts_at >= now)
    ) or 0
    return {
        "employee_id": employee.id,
        "assigned_orders": int(assigned),
        "completed_orders": int(completed),
        "cancelled_orders": int(cancelled),
        "upcoming_orders": int(upcoming),
    }
