from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.config import get_settings
from app.core.exceptions import AppError, not_found
from app.models import Booking, Employee, Organization, Role, Service, ServiceAddon, Studio, User, UserRole
from app.services.access import codes, roles
from app.utils.integrity import raise_integrity
from app.utils.time import ensure_aware, overlaps, utcnow, zone

ACTIVE_STATUSES = ("HOLD", "CONFIRMED")


def _organization(db: Session, organization_id: uuid.UUID) -> Organization:
    org = db.get(Organization, organization_id)
    if org is None:
        raise not_found()
    return org


def load_studio(db: Session, studio_id: uuid.UUID, organization_id: uuid.UUID, *, allow_blocked: bool = False) -> Studio:
    studio = db.scalar(
        select(Studio)
        .options(selectinload(Studio.hours), selectinload(Studio.zones))
        .where(Studio.id == studio_id, Studio.organization_id == organization_id, Studio.is_active.is_(True))
    )
    if studio is None:
        raise not_found()
    if studio.is_blocked and not allow_blocked:
        raise AppError("Помещение заблокировано", 409, "studio_blocked")
    return studio


def load_service(db: Session, service_id: uuid.UUID, organization_id: uuid.UUID) -> Service:
    service = db.scalar(
        select(Service)
        .options(selectinload(Service.category), selectinload(Service.addons))
        .where(Service.id == service_id, Service.organization_id == organization_id, Service.is_active.is_(True))
    )
    if service is None:
        raise not_found()
    return service


def load_photographer(db: Session, photographer_id: uuid.UUID, organization_id: uuid.UUID) -> Employee:
    employee = db.scalar(
        select(Employee)
        .options(selectinload(Employee.schedules), selectinload(Employee.user))
        .where(Employee.id == photographer_id, Employee.organization_id == organization_id, Employee.is_active.is_(True))
    )
    if employee is None or employee.user.is_blocked or not employee.user.is_active:
        raise AppError("Фотограф недоступен", 400, "photographer_unavailable")
    if "PHOTOGRAPHER" not in roles(db, employee.user):
        raise AppError("Сотрудник не является фотографом", 400, "not_photographer")
    return employee


def resolve_addons(service: Service, addon_ids: list[uuid.UUID]) -> list[ServiceAddon]:
    found = {item.id: item for item in service.addons if item.is_active}
    selected = []
    for addon_id in addon_ids:
        addon = found.get(addon_id)
        if addon is None:
            raise AppError("Дополнительная услуга не найдена", 404, "not_found")
        selected.append(addon)
    return selected


def duration_minutes(service: Service, addons: list[ServiceAddon]) -> int:
    return service.duration_minutes + sum(item.extra_minutes for item in addons)


def assert_photographer_required(service: Service, photographer: Employee | None) -> None:
    if service.category is not None and service.category.code == "STUDIO_RENTAL":
        return
    if photographer is None:
        raise AppError("Для этой услуги нужно выбрать фотографа", 400, "photographer_required")


def assert_interval(studio: Studio, photographer: Employee | None, start: datetime, end: datetime, tz) -> None:
    local_start = start.astimezone(tz)
    local_end = end.astimezone(tz)
    if local_start.date() != local_end.date():
        raise AppError("Интервал должен укладываться в один рабочий день", 400, "outside_hours")
    hours = next((row for row in studio.hours if row.weekday == local_start.weekday()), None)
    if hours is None or hours.is_closed or hours.opens_at is None or hours.closes_at is None:
        raise AppError("Помещение не работает в этот день", 400, "outside_hours")
    if local_start.time() < hours.opens_at or local_end.time() > hours.closes_at:
        raise AppError("Время вне рабочих часов помещения", 400, "outside_hours")
    if photographer is None or not photographer.schedules:
        return
    day = next((row for row in photographer.schedules if row.weekday == local_start.weekday()), None)
    if day is None or day.is_day_off or day.start_time is None or day.end_time is None:
        raise AppError("Фотограф не работает в этот день", 400, "photographer_off")
    if local_start.time() < day.start_time or local_end.time() > day.end_time:
        raise AppError("Время вне графика фотографа", 400, "photographer_off")


def busy_bookings(
    db: Session,
    *,
    studio_id: uuid.UUID,
    photographer_id: uuid.UUID | None,
    range_start: datetime,
    range_end: datetime,
    ignore_booking_id: uuid.UUID | None = None,
) -> list[Booking]:
    def query(column, value):
        stmt = select(Booking).where(
            column == value,
            Booking.status.in_(ACTIVE_STATUSES),
            Booking.starts_at < range_end,
            Booking.ends_at > range_start,
        )
        if ignore_booking_id is not None:
            stmt = stmt.where(Booking.id != ignore_booking_id)
        return list(db.scalars(stmt).all())

    rows = {item.id: item for item in query(Booking.studio_id, studio_id)}
    if photographer_id is not None:
        for item in query(Booking.photographer_id, photographer_id):
            rows[item.id] = item
    return list(rows.values())


def _window(studio: Studio, photographer: Employee | None, day: date, tz):
    hours = next((row for row in studio.hours if row.weekday == day.weekday()), None)
    if hours is None or hours.is_closed or hours.opens_at is None or hours.closes_at is None:
        return None
    start = datetime.combine(day, hours.opens_at, tzinfo=tz)
    end = datetime.combine(day, hours.closes_at, tzinfo=tz)
    if photographer is not None and photographer.schedules:
        day_row = next((row for row in photographer.schedules if row.weekday == day.weekday()), None)
        if day_row is None or day_row.is_day_off or day_row.start_time is None or day_row.end_time is None:
            return None
        photo_start = datetime.combine(day, day_row.start_time, tzinfo=tz)
        photo_end = datetime.combine(day, day_row.end_time, tzinfo=tz)
        start = max(start, photo_start)
        end = min(end, photo_end)
    if end <= start:
        return None
    return start, end


def slots_for_day(
    db: Session,
    *,
    organization_id: uuid.UUID,
    service_id: uuid.UUID,
    studio_id: uuid.UUID,
    day: date,
    photographer_id: uuid.UUID | None,
    addon_ids: list[uuid.UUID],
) -> list[dict]:
    org = _organization(db, organization_id)
    tz = zone(org.timezone)
    studio = load_studio(db, studio_id, organization_id)
    service = load_service(db, service_id, organization_id)
    photographer = load_photographer(db, photographer_id, organization_id) if photographer_id else None
    assert_photographer_required(service, photographer)
    addons = resolve_addons(service, addon_ids)
    duration = duration_minutes(service, addons)
    window = _window(studio, photographer, day, tz)
    if window is None:
        return []
    window_start, window_end = window
    busy = busy_bookings(
        db,
        studio_id=studio.id,
        photographer_id=photographer.id if photographer else None,
        range_start=window_start.astimezone(timezone.utc),
        range_end=window_end.astimezone(timezone.utc),
    )
    now = utcnow()
    cursor = window_start
    step = timedelta(minutes=30)
    length = timedelta(minutes=duration)
    result = []
    while cursor + length <= window_end:
        slot_end = cursor + length
        slot_start_utc = cursor.astimezone(timezone.utc)
        slot_end_utc = slot_end.astimezone(timezone.utc)
        taken = any(overlaps(slot_start_utc, slot_end_utc, item.starts_at, item.ends_at) for item in busy)
        if not taken and slot_end_utc > now:
            result.append(
                {
                    "starts_at": cursor.isoformat(),
                    "ends_at": slot_end.isoformat(),
                    "duration_minutes": duration,
                }
            )
        cursor += step
    return result


def dates_with_slots(
    db: Session,
    *,
    organization_id: uuid.UUID,
    service_id: uuid.UUID,
    studio_id: uuid.UUID,
    date_from: date,
    date_to: date,
    photographer_id: uuid.UUID | None,
    addon_ids: list[uuid.UUID],
) -> list[str]:
    if date_to < date_from or (date_to - date_from).days > 62:
        raise AppError("Интервал дат должен быть не длиннее 62 дней", 400, "invalid_period")
    found = []
    current = date_from
    while current <= date_to:
        if slots_for_day(
            db,
            organization_id=organization_id,
            service_id=service_id,
            studio_id=studio_id,
            day=current,
            photographer_id=photographer_id,
            addon_ids=addon_ids,
        ):
            found.append(current.isoformat())
        current += timedelta(days=1)
    return found


def _lock_resources(db: Session, studio_id: uuid.UUID, photographer_id: uuid.UUID | None) -> None:
    db.execute(select(Studio).where(Studio.id == studio_id).with_for_update())
    if photographer_id is not None:
        db.execute(select(Employee).where(Employee.id == photographer_id).with_for_update())


def list_bookable_photographers(db: Session, organization_id: uuid.UUID) -> list[dict]:
    rows = db.execute(
        select(Employee.id, User.full_name)
        .join(User, User.id == Employee.user_id)
        .join(UserRole, UserRole.user_id == User.id)
        .join(Role, Role.id == UserRole.role_id)
        .where(
            Employee.organization_id == organization_id,
            Employee.is_active.is_(True),
            User.is_blocked.is_(False),
            Role.code == "PHOTOGRAPHER",
        )
        .order_by(User.full_name)
    ).all()
    return [{"id": row.id, "full_name": row.full_name} for row in rows]


def create_hold(
    db: Session,
    *,
    actor: User,
    studio_id: uuid.UUID,
    service_id: uuid.UUID,
    starts_at: datetime,
    photographer_id: uuid.UUID | None,
) -> Booking:
    start = ensure_aware(starts_at)
    if start < utcnow() - timedelta(minutes=1):
        raise AppError("Нельзя забронировать прошедшее время", 400, "past_slot")
    org = _organization(db, actor.organization_id)
    tz = zone(org.timezone)
    studio = load_studio(db, studio_id, actor.organization_id)
    service = load_service(db, service_id, actor.organization_id)
    photographer = load_photographer(db, photographer_id, actor.organization_id) if photographer_id else None
    assert_photographer_required(service, photographer)
    end = start + timedelta(minutes=service.duration_minutes)
    assert_interval(studio, photographer, start, end, tz)
    _lock_resources(db, studio.id, photographer.id if photographer else None)
    booking = Booking(
        organization_id=actor.organization_id,
        studio_id=studio.id,
        photographer_id=photographer.id if photographer else None,
        service_id=service.id,
        starts_at=start,
        ends_at=end,
        status="HOLD",
        hold_expires_at=utcnow() + timedelta(minutes=get_settings().booking_hold_minutes),
        created_by=actor.id,
    )
    db.add(booking)
    try:
        db.flush()
    except IntegrityError as exc:
        raise_integrity(exc)
    return booking


def cancel_booking(db: Session, actor: User, booking_id: uuid.UUID) -> Booking:
    booking = db.scalar(
        select(Booking).where(Booking.id == booking_id, Booking.organization_id == actor.organization_id).with_for_update()
    )
    if booking is None:
        raise not_found()
    if booking.created_by != actor.id and "bookings:manage" not in codes(db, actor):
        raise AppError("Недостаточно прав", 403, "forbidden")
    if booking.status not in {"HOLD", "CONFIRMED"}:
        raise AppError("Бронь уже закрыта", 409, "booking_closed")
    booking.status = "CANCELLED"
    booking.hold_expires_at = None
    db.flush()
    return booking


def expire_due_holds(db: Session) -> int:
    now = utcnow()
    rows = db.scalars(
        select(Booking).where(Booking.status == "HOLD", Booking.hold_expires_at.is_not(None), Booking.hold_expires_at < now)
    ).all()
    for row in rows:
        row.status = "EXPIRED"
    db.flush()
    return len(rows)


def studio_schedule(db: Session, studio: Studio, range_start: datetime, range_end: datetime) -> list[Booking]:
    return list(
        db.scalars(
            select(Booking)
            .where(
                Booking.studio_id == studio.id,
                Booking.status.in_(ACTIVE_STATUSES),
                Booking.starts_at < range_end,
                Booking.ends_at > range_start,
            )
            .order_by(Booking.starts_at)
        ).all()
    )
