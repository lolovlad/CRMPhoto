from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import Decimal

from sqlalchemy import extract, func, select
from sqlalchemy.orm import Session, selectinload

from app.models import (
    Booking,
    Client,
    Employee,
    Expense,
    Order,
    Organization,
    Payment,
    Service,
    Studio,
    User,
)
from app.services.access import roles
from app.services.booking import ACTIVE_STATUSES
from app.services.orders import balance
from app.utils.money import money
from app.utils.time import period_bounds, zone


def _org(db: Session, actor: User) -> Organization:
    org = db.get(Organization, actor.organization_id)
    if org is None:
        raise RuntimeError("organization missing")
    return org


def summary(db: Session, actor: User, date_from: date, date_to: date) -> dict:
    org = _org(db, actor)
    start, end = period_bounds(date_from, date_to, zone(org.timezone))
    org_id = actor.organization_id
    booked = db.scalar(
        select(func.coalesce(func.sum(Order.total_price), 0)).where(
            Order.organization_id == org_id,
            Order.status != "CANCELLED",
            Order.created_at >= start,
            Order.created_at < end,
        )
    )
    order_count = db.scalar(
        select(func.count()).select_from(Order).where(
            Order.organization_id == org_id,
            Order.status != "CANCELLED",
            Order.created_at >= start,
            Order.created_at < end,
        )
    ) or 0
    cancelled = db.scalar(
        select(func.count()).select_from(Order).where(
            Order.organization_id == org_id,
            Order.status == "CANCELLED",
            Order.created_at >= start,
            Order.created_at < end,
        )
    ) or 0
    paid = db.scalar(
        select(func.coalesce(func.sum(Payment.amount), 0)).where(
            Payment.organization_id == org_id,
            Payment.kind.in_(("PAYMENT", "PREPAYMENT")),
            Payment.created_at >= start,
            Payment.created_at < end,
        )
    )
    refunded = db.scalar(
        select(func.coalesce(func.sum(Payment.amount), 0)).where(
            Payment.organization_id == org_id,
            Payment.kind == "REFUND",
            Payment.created_at >= start,
            Payment.created_at < end,
        )
    )
    expenses = db.scalar(
        select(func.coalesce(func.sum(Expense.amount), 0)).where(
            Expense.organization_id == org_id,
            Expense.occurred_on >= date_from,
            Expense.occurred_on <= date_to,
        )
    )
    new_clients = db.scalar(
        select(func.count()).select_from(Client).where(
            Client.organization_id == org_id,
            Client.registered_at >= start,
            Client.registered_at < end,
        )
    ) or 0
    period_client_ids = select(Order.client_id).where(
        Order.organization_id == org_id,
        Order.status != "CANCELLED",
        Order.created_at >= start,
        Order.created_at < end,
    )
    repeat_clients = db.scalar(
        select(func.count()).select_from(
            select(Order.client_id)
            .where(Order.organization_id == org_id, Order.status != "CANCELLED", Order.client_id.in_(period_client_ids))
            .group_by(Order.client_id)
            .having(func.count() >= 2)
            .subquery()
        )
    ) or 0
    open_orders = db.scalars(
        select(Order).options(selectinload(Order.payments)).where(Order.organization_id == org_id, Order.status != "CANCELLED")
    ).all()
    debt = money(sum((max(balance(item)["debt"], Decimal("0")) for item in open_orders), Decimal("0")))
    net_payments = money(Decimal(paid or 0) - Decimal(refunded or 0))
    expense_total = money(expenses or 0)
    booked_total = money(booked or 0)
    count = int(order_count)
    return {
        "date_from": date_from,
        "date_to": date_to,
        "booked_revenue": booked_total,
        "payments_received": net_payments,
        "expenses": expense_total,
        "profit": money(net_payments - expense_total),
        "order_count": count,
        "average_check": money(booked_total / count) if count else Decimal("0.00"),
        "new_clients": int(new_clients),
        "repeat_clients": int(repeat_clients),
        "cancelled_orders": int(cancelled),
        "outstanding_debt": debt,
    }


def revenue_by_month(db: Session, actor: User, date_from: date, date_to: date) -> list[dict]:
    org = _org(db, actor)
    start, end = period_bounds(date_from, date_to, zone(org.timezone))
    payment_rows = db.execute(
        select(
            extract("year", Payment.created_at).label("year"),
            extract("month", Payment.created_at).label("month"),
            Payment.kind,
            func.coalesce(func.sum(Payment.amount), 0),
        )
        .where(Payment.organization_id == actor.organization_id, Payment.created_at >= start, Payment.created_at < end)
        .group_by("year", "month", Payment.kind)
    ).all()
    order_rows = db.execute(
        select(
            extract("year", Order.created_at).label("year"),
            extract("month", Order.created_at).label("month"),
            func.coalesce(func.sum(Order.total_price), 0),
        )
        .where(
            Order.organization_id == actor.organization_id,
            Order.status != "CANCELLED",
            Order.created_at >= start,
            Order.created_at < end,
        )
        .group_by("year", "month")
    ).all()
    bucket: dict[tuple[int, int], dict] = {}

    def cell(year: int, month: int) -> dict:
        key = (int(year), int(month))
        if key not in bucket:
            bucket[key] = {"year": key[0], "month": key[1], "booked_revenue": Decimal("0.00"), "payments_received": Decimal("0.00")}
        return bucket[key]

    for year, month, kind, total in payment_rows:
        item = cell(year, month)
        signed = Decimal(total or 0) if kind != "REFUND" else -Decimal(total or 0)
        item["payments_received"] = money(item["payments_received"] + signed)
    for year, month, total in order_rows:
        cell(year, month)["booked_revenue"] = money(total or 0)
    return [bucket[key] for key in sorted(bucket)]


def popular_services(db: Session, actor: User, date_from: date, date_to: date) -> list[dict]:
    org = _org(db, actor)
    start, end = period_bounds(date_from, date_to, zone(org.timezone))
    rows = db.execute(
        select(Service.name, func.count(Order.id), func.coalesce(func.sum(Order.total_price), 0))
        .join(Service, Service.id == Order.service_id)
        .where(
            Order.organization_id == actor.organization_id,
            Order.status != "CANCELLED",
            Order.created_at >= start,
            Order.created_at < end,
        )
        .group_by(Service.name)
        .order_by(func.count(Order.id).desc())
    ).all()
    return [{"service_name": name, "order_count": int(count), "revenue": money(total)} for name, count, total in rows]


def _available_minutes(hours, date_from: date, date_to: date) -> int:
    by_day = {row.weekday: row for row in hours}
    total = 0
    current = date_from
    while current <= date_to:
        row = by_day.get(current.weekday())
        if row and not row.is_closed and row.opens_at and row.closes_at:
            start = datetime.combine(current, row.opens_at)
            end = datetime.combine(current, row.closes_at)
            total += int((end - start).total_seconds() // 60)
        current += timedelta(days=1)
    return total


def _overlap_minutes(start: datetime, end: datetime, period_start: datetime, period_end: datetime) -> int:
    left = max(start, period_start)
    right = min(end, period_end)
    if right <= left:
        return 0
    return int((right - left).total_seconds() // 60)


def studio_load(db: Session, actor: User, date_from: date, date_to: date) -> list[dict]:
    org = _org(db, actor)
    period_start, period_end = period_bounds(date_from, date_to, zone(org.timezone))
    studios = db.scalars(select(Studio).options(selectinload(Studio.hours)).where(Studio.organization_id == actor.organization_id)).all()
    bookings = db.scalars(
        select(Booking).where(
            Booking.organization_id == actor.organization_id,
            Booking.status.in_(ACTIVE_STATUSES),
            Booking.starts_at < period_end,
            Booking.ends_at > period_start,
        )
    ).all()
    result = []
    for studio in studios:
        available = _available_minutes(studio.hours, date_from, date_to)
        booked = sum(_overlap_minutes(item.starts_at, item.ends_at, period_start, period_end) for item in bookings if item.studio_id == studio.id)
        result.append(
            {
                "studio_id": studio.id,
                "studio_name": studio.name,
                "available_minutes": available,
                "booked_minutes": booked,
                "load_percent": round((booked / available) * 100, 1) if available else 0,
            }
        )
    return result


def photographer_load(db: Session, actor: User, date_from: date, date_to: date) -> list[dict]:
    org = _org(db, actor)
    period_start, period_end = period_bounds(date_from, date_to, zone(org.timezone))
    employees = db.scalars(
        select(Employee).options(selectinload(Employee.user), selectinload(Employee.schedules)).where(
            Employee.organization_id == actor.organization_id,
            Employee.is_active.is_(True),
        )
    ).all()
    bookings = db.scalars(
        select(Booking).where(
            Booking.organization_id == actor.organization_id,
            Booking.photographer_id.is_not(None),
            Booking.status.in_(ACTIVE_STATUSES),
            Booking.starts_at < period_end,
            Booking.ends_at > period_start,
        )
    ).all()
    result = []
    for employee in employees:
        if "PHOTOGRAPHER" not in roles(db, employee.user):
            continue
        available = _available_minutes_schedule(employee.schedules, date_from, date_to)
        booked = sum(
            _overlap_minutes(item.starts_at, item.ends_at, period_start, period_end)
            for item in bookings
            if item.photographer_id == employee.id
        )
        result.append(
            {
                "employee_id": employee.id,
                "full_name": employee.user.full_name,
                "available_minutes": available,
                "booked_minutes": booked,
                "load_percent": round((booked / available) * 100, 1) if available else 0,
            }
        )
    return result


def _available_minutes_schedule(schedules, date_from: date, date_to: date) -> int:
    if not schedules:
        return _available_minutes([], date_from, date_to)
    by_day = {row.weekday: row for row in schedules}
    total = 0
    current = date_from
    while current <= date_to:
        row = by_day.get(current.weekday())
        if row and not row.is_day_off and row.start_time and row.end_time:
            start = datetime.combine(current, row.start_time)
            end = datetime.combine(current, row.end_time)
            total += int((end - start).total_seconds() // 60)
        current += timedelta(days=1)
    return total
