from __future__ import annotations

import uuid
from datetime import datetime, timedelta
from decimal import Decimal

from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.exceptions import AppError, not_found
from app.domain.status import (
    CLIENT_CANCEL_FROM,
    PHOTOGRAPHER_TRANSITIONS,
    RESCHEDULE_STATUSES,
    can_transition,
)
from app.models import (
    Booking,
    Client,
    ClientInteraction,
    Employee,
    Order,
    OrderAddon,
    OrderHistory,
    Organization,
    Payment,
    RetouchTask,
    Service,
    User,
)
from app.services.access import can_read_order, client_for_user, codes, employee_for_user, paginate
from app.services.booking import (
    ACTIVE_STATUSES,
    assert_interval,
    assert_photographer_required,
    duration_minutes,
    load_photographer,
    load_service,
    load_studio,
    resolve_addons,
)
from app.services.loyalty import accrue_for_completed, refund_spent, spend
from app.services.notifications import notify, write_audit
from app.utils.integrity import raise_integrity
from app.utils.money import money
from app.utils.time import ensure_aware, utcnow, zone


def _staff_ids(db: Session, organization_id: uuid.UUID) -> list[uuid.UUID]:
    from app.models import Role, UserRole

    return list(
        db.scalars(
            select(User.id)
            .join(UserRole, UserRole.user_id == User.id)
            .join(Role, Role.id == UserRole.role_id)
            .where(
                User.organization_id == organization_id,
                Role.code.in_(("OWNER", "ADMIN")),
                User.is_active.is_(True),
                User.is_blocked.is_(False),
            )
        ).all()
    )


def _client_user_id(db: Session, client_id: uuid.UUID) -> uuid.UUID | None:
    client = db.get(Client, client_id)
    return client.user_id if client else None


def _photographer_user_id(db: Session, photographer_id: uuid.UUID | None) -> uuid.UUID | None:
    if photographer_id is None:
        return None
    employee = db.scalar(select(Employee).options(selectinload(Employee.user)).where(Employee.id == photographer_id))
    return employee.user_id if employee else None


def order_options():
    return (
        selectinload(Order.client),
        selectinload(Order.service),
        selectinload(Order.studio),
        selectinload(Order.addons),
        selectinload(Order.payments),
        selectinload(Order.history),
        selectinload(Order.photographer).selectinload(Employee.user),
    )


def load_order(db: Session, actor: User, order_id: uuid.UUID) -> Order:
    order = db.scalar(select(Order).options(*order_options()).where(Order.id == order_id))
    if order is None or not can_read_order(db, actor, order):
        raise not_found()
    return order


def balance(order: Order) -> dict:
    paid = sum((item.amount for item in order.payments if item.kind in {"PAYMENT", "PREPAYMENT"}), Decimal("0"))
    refunded = sum((item.amount for item in order.payments if item.kind == "REFUND"), Decimal("0"))
    net = money(paid - refunded)
    debt = money(order.total_price - net)
    return {"total": order.total_price, "paid": paid, "refunded": refunded, "net": net, "debt": debt}


def serialize_order(order: Order, *, detailed: bool) -> dict:
    bal = balance(order)
    photographer_name = order.photographer.user.full_name if order.photographer and order.photographer.user else None
    payload = {
        "id": order.id,
        "number": order.number,
        "status": order.status,
        "starts_at": order.starts_at,
        "ends_at": order.ends_at,
        "duration_minutes": order.duration_minutes,
        "total_price": order.total_price,
        "prepayment_required": order.prepayment_required,
        "debt": bal["debt"],
        "paid": bal["net"],
        "service_id": order.service_id,
        "service_name": order.service.name,
        "studio_id": order.studio_id,
        "studio_name": order.studio.name,
        "client_id": order.client_id,
        "client_name": order.client.full_name,
        "photographer_id": order.photographer_id,
        "photographer_name": photographer_name,
        "comment": order.comment,
    }
    if not detailed:
        return payload
    payload.update(
        {
            "base_price": order.base_price,
            "addons_price": order.addons_price,
            "discount_amount": order.discount_amount,
            "bonus_spent": order.bonus_spent,
            "client_phone": order.client.phone,
            "client_email": order.client.email,
            "client_preferences": order.client.preferences,
            "client_comments": order.client.comments,
            "addons": [
                {"id": item.id, "name": item.name, "price": item.price, "extra_minutes": item.extra_minutes}
                for item in order.addons
            ],
            "payments": [
                {
                    "id": item.id,
                    "amount": item.amount,
                    "method": item.method,
                    "kind": item.kind,
                    "comment": item.comment,
                    "created_at": item.created_at,
                }
                for item in sorted(order.payments, key=lambda row: row.created_at)
            ],
            "history": [
                {
                    "id": item.id,
                    "from_status": item.from_status,
                    "to_status": item.to_status,
                    "comment": item.comment,
                    "created_at": item.created_at,
                }
                for item in sorted(order.history, key=lambda row: row.created_at)
            ],
            "balance": bal,
        }
    )
    return payload


def _next_number(db: Session, organization_id: uuid.UUID) -> str:
    org = db.scalar(select(Organization).where(Organization.id == organization_id).with_for_update())
    if org is None:
        raise not_found()
    number = org.next_order_number
    org.next_order_number = number + 1
    return f"PS-{utcnow().year}-{number:05d}"


def _quote(service: Service, addons, bonus: Decimal) -> dict:
    bonus = money(bonus)
    base = money(service.price)
    addons_price = money(sum((money(item.price) for item in addons), Decimal("0")))
    extra = sum(item.extra_minutes for item in addons)
    gross = money(base + addons_price)
    if bonus < 0 or bonus > gross:
        raise AppError("Некорректная сумма бонусов", 400, "bonus")
    return {
        "base_price": base,
        "addons_price": addons_price,
        "duration": service.duration_minutes + extra,
        "bonus": bonus,
        "total": money(gross - bonus),
    }


def list_orders(
    db: Session,
    actor: User,
    *,
    page: int,
    size: int,
    status: str | None,
    client_id: uuid.UUID | None,
    photographer_id: uuid.UUID | None,
    date_from: datetime | None,
    date_to: datetime | None,
    query: str | None,
) -> dict:
    perms = codes(db, actor)
    stmt = select(Order).options(*order_options()).where(Order.organization_id == actor.organization_id)
    if "orders:read_all" not in perms:
        employee = employee_for_user(db, actor)
        client = client_for_user(db, actor)
        filters = []
        if "orders:read_own" in perms and client is not None:
            filters.append(Order.client_id == client.id)
        if "orders:read_assigned" in perms and employee is not None:
            filters.append(Order.photographer_id == employee.id)
            assigned_ids = select(RetouchTask.order_id).where(RetouchTask.assignee_id == employee.id)
            filters.append(Order.id.in_(assigned_ids))
        if not filters:
            raise AppError("Недостаточно прав", 403, "forbidden")
        stmt = stmt.where(or_(*filters))
    if status:
        stmt = stmt.where(Order.status == status)
    if client_id and "orders:read_all" in perms:
        stmt = stmt.where(Order.client_id == client_id)
    if photographer_id and "orders:read_all" in perms:
        stmt = stmt.where(Order.photographer_id == photographer_id)
    if date_from:
        stmt = stmt.where(Order.starts_at >= ensure_aware(date_from))
    if date_to:
        stmt = stmt.where(Order.starts_at <= ensure_aware(date_to))
    if query:
        stmt = stmt.where(Order.number.ilike(f"%{query.strip()}%"))
    stmt = stmt.order_by(Order.starts_at.desc())
    page_data = paginate(db, stmt, page, size)
    page_data["items"] = [serialize_order(item, detailed=False) for item in page_data["items"]]
    return page_data


def _insert_booking(
    db: Session,
    *,
    organization_id: uuid.UUID,
    studio_id: uuid.UUID,
    photographer_id: uuid.UUID | None,
    client_id: uuid.UUID,
    service_id: uuid.UUID,
    start: datetime,
    end: datetime,
    actor_id: uuid.UUID,
    existing: Booking | None,
) -> Booking:
    from app.services.booking import _lock_resources

    _lock_resources(db, studio_id, photographer_id)
    if existing is None:
        booking = Booking(
            organization_id=organization_id,
            studio_id=studio_id,
            photographer_id=photographer_id,
            client_id=client_id,
            service_id=service_id,
            starts_at=start,
            ends_at=end,
            status="CONFIRMED",
            created_by=actor_id,
        )
        db.add(booking)
    else:
        booking = existing
        booking.studio_id = studio_id
        booking.photographer_id = photographer_id
        booking.client_id = client_id
        booking.service_id = service_id
        booking.starts_at = start
        booking.ends_at = end
        booking.status = "CONFIRMED"
        booking.hold_expires_at = None
    try:
        db.flush()
    except IntegrityError as exc:
        raise_integrity(exc)
    return booking


def create_order(
    db: Session,
    *,
    actor: User,
    client_id: uuid.UUID,
    service_id: uuid.UUID,
    studio_id: uuid.UUID,
    photographer_id: uuid.UUID | None,
    starts_at: datetime,
    addon_ids: list[uuid.UUID],
    comment: str | None,
    bonus_to_spend: Decimal,
    prepayment_required: Decimal,
    status: str,
    allow_past: bool,
    booking: Booking | None = None,
) -> Order:
    if status not in {"NEW", "PENDING_CONFIRMATION", "CONFIRMED"}:
        raise AppError("Недопустимый начальный статус", 400, "invalid_status")
    org = db.get(Organization, actor.organization_id)
    if org is None:
        raise not_found()
    tz = zone(org.timezone)
    client = db.get(Client, client_id)
    if client is None or client.organization_id != actor.organization_id or client.is_archived:
        raise AppError("Клиент не найден", 404, "not_found")
    service = load_service(db, service_id, actor.organization_id)
    studio = load_studio(db, studio_id, actor.organization_id)
    photographer = load_photographer(db, photographer_id, actor.organization_id) if photographer_id else None
    assert_photographer_required(service, photographer)
    addons = resolve_addons(service, addon_ids)
    quoted = _quote(service, addons, bonus_to_spend)
    start = ensure_aware(starts_at)
    if not allow_past and start < utcnow() - timedelta(minutes=1):
        raise AppError("Нельзя создать заказ в прошлом", 400, "past_slot")
    end = start + timedelta(minutes=quoted["duration"])
    assert_interval(studio, photographer, start, end, tz)
    prepayment = money(prepayment_required)
    if prepayment < 0 or prepayment > quoted["total"]:
        raise AppError("Некорректная сумма предоплаты", 400, "prepayment")
    saved_booking = _insert_booking(
        db,
        organization_id=actor.organization_id,
        studio_id=studio.id,
        photographer_id=photographer.id if photographer else None,
        client_id=client.id,
        service_id=service.id,
        start=start,
        end=end,
        actor_id=actor.id,
        existing=booking,
    )
    order = Order(
        organization_id=actor.organization_id,
        number=_next_number(db, actor.organization_id),
        client_id=client.id,
        service_id=service.id,
        photographer_id=photographer.id if photographer else None,
        studio_id=studio.id,
        booking_id=saved_booking.id,
        starts_at=start,
        ends_at=end,
        duration_minutes=quoted["duration"],
        base_price=quoted["base_price"],
        addons_price=quoted["addons_price"],
        discount_amount=Decimal("0.00"),
        bonus_spent=quoted["bonus"],
        total_price=quoted["total"],
        prepayment_required=prepayment,
        comment=comment,
        status=status,
        created_by=actor.id,
    )
    db.add(order)
    db.flush()
    for addon in addons:
        db.add(
            OrderAddon(
                order_id=order.id,
                addon_id=addon.id,
                name=addon.name,
                price=money(addon.price),
                extra_minutes=addon.extra_minutes,
            )
        )
    db.add(OrderHistory(order_id=order.id, from_status=None, to_status=status, comment="Заказ создан", changed_by=actor.id))
    db.add(
        ClientInteraction(
            organization_id=actor.organization_id,
            client_id=client.id,
            type="order_created",
            note=f"Создан заказ {order.number}",
            created_by=actor.id,
        )
    )
    if quoted["bonus"] > 0:
        if "loyalty:redeem" not in codes(db, actor) and "orders:write" not in codes(db, actor):
            raise AppError("Недостаточно прав для списания бонусов", 403, "forbidden")
        spend(db, client, order, quoted["bonus"], actor.id)
    notify(
        db,
        organization_id=actor.organization_id,
        user_ids=[client.user_id, *(_staff_ids(db, actor.organization_id) if status == "PENDING_CONFIRMATION" else [])],
        type_="NEW_REQUEST" if status == "PENDING_CONFIRMATION" else "ORDER_CONFIRMED",
        title="Новая заявка" if status == "PENDING_CONFIRMATION" else "Заказ создан",
        body=f"Заказ {order.number}",
        payload={"order_id": str(order.id)},
    )
    write_audit(
        db,
        organization_id=actor.organization_id,
        user_id=actor.id,
        action="order.create",
        entity_type="order",
        entity_id=order.id,
    )
    db.flush()
    return load_order(db, actor, order.id)


def create_from_hold(
    db: Session,
    *,
    actor: User,
    hold_id: uuid.UUID,
    addon_ids: list[uuid.UUID],
    comment: str | None,
    bonus_to_spend: Decimal,
) -> Order:
    client = client_for_user(db, actor)
    if client is None:
        raise AppError("Профиль клиента не найден", 400, "client_required")
    booking = db.scalar(
        select(Booking).where(Booking.id == hold_id, Booking.organization_id == actor.organization_id).with_for_update()
    )
    if booking is None:
        raise not_found()
    if booking.created_by != actor.id and "orders:write" not in codes(db, actor):
        raise AppError("Недостаточно прав", 403, "forbidden")
    if booking.status != "HOLD":
        raise AppError("Временная бронь недоступна", 409, "hold_unavailable")
    if booking.hold_expires_at and booking.hold_expires_at < utcnow():
        booking.status = "EXPIRED"
        db.flush()
        raise AppError("Время брони истекло", 409, "hold_expired")
    if booking.service_id is None:
        raise AppError("В брони не указана услуга", 400, "service_required")
    service = load_service(db, booking.service_id, actor.organization_id)
    addons = resolve_addons(service, addon_ids)
    end = booking.starts_at + timedelta(minutes=duration_minutes(service, addons))
    studio = load_studio(db, booking.studio_id, actor.organization_id)
    photographer = load_photographer(db, booking.photographer_id, actor.organization_id) if booking.photographer_id else None
    org = db.get(Organization, actor.organization_id)
    assert_interval(studio, photographer, booking.starts_at, end, zone(org.timezone))
    booking.ends_at = end
    try:
        db.flush()
    except IntegrityError as exc:
        raise_integrity(exc)
    return create_order(
        db,
        actor=actor,
        client_id=client.id,
        service_id=service.id,
        studio_id=studio.id,
        photographer_id=photographer.id if photographer else None,
        starts_at=booking.starts_at,
        addon_ids=addon_ids,
        comment=comment,
        bonus_to_spend=bonus_to_spend,
        prepayment_required=Decimal("0"),
        status="PENDING_CONFIRMATION",
        allow_past=False,
        booking=booking,
    )


def apply_status(db: Session, actor: User, order: Order, target: str, comment: str | None) -> Order:
    if not can_transition(order.status, target):
        raise AppError("Недопустимый переход статуса", 409, "invalid_transition")
    previous = order.status
    order.status = target
    db.add(
        OrderHistory(
            order_id=order.id,
            from_status=previous,
            to_status=target,
            comment=comment,
            changed_by=actor.id,
        )
    )
    if target == "CANCELLED" and order.booking_id:
        booking = db.get(Booking, order.booking_id)
        if booking and booking.status in ACTIVE_STATUSES:
            booking.status = "CANCELLED"
        refund_spent(db, order, actor.id)
        notify(
            db,
            organization_id=order.organization_id,
            user_ids=[_client_user_id(db, order.client_id), _photographer_user_id(db, order.photographer_id), *_staff_ids(db, order.organization_id)],
            type_="ORDER_CANCELLED",
            title="Заказ отменён",
            body=f"Заказ {order.number} отменён",
            payload={"order_id": str(order.id)},
        )
    elif target == "CONFIRMED":
        notify(
            db,
            organization_id=order.organization_id,
            user_ids=[_client_user_id(db, order.client_id)],
            type_="ORDER_CONFIRMED",
            title="Заказ подтверждён",
            body=f"Заказ {order.number} подтверждён",
            payload={"order_id": str(order.id)},
        )
    elif target == "COMPLETED":
        accrue_for_completed(db, order, actor.id)
    elif target == "READY":
        notify(
            db,
            organization_id=order.organization_id,
            user_ids=[_client_user_id(db, order.client_id)],
            type_="PHOTOS_READY",
            title="Фотографии готовы",
            body=f"Материалы по заказу {order.number} готовы",
            payload={"order_id": str(order.id)},
        )
    write_audit(
        db,
        organization_id=order.organization_id,
        user_id=actor.id,
        action="order.transition",
        entity_type="order",
        entity_id=order.id,
        details={"from": previous, "to": target},
    )
    db.flush()
    return load_order(db, actor, order.id)


def transition(db: Session, actor: User, order_id: uuid.UUID, target: str, comment: str | None) -> Order:
    order = db.scalar(select(Order).where(Order.id == order_id, Order.organization_id == actor.organization_id).with_for_update())
    if order is None or not can_read_order(db, actor, order):
        raise not_found()
    perms = codes(db, actor)
    allowed = "orders:read_all" in perms and ("orders:write" in perms or "orders:transition" in perms)
    if not allowed:
        employee = employee_for_user(db, actor)
        client = client_for_user(db, actor)
        if employee and order.photographer_id == employee.id and (order.status, target) in PHOTOGRAPHER_TRANSITIONS:
            allowed = True
        if client and order.client_id == client.id and target == "CANCELLED" and order.status in CLIENT_CANCEL_FROM:
            allowed = True
    if not allowed:
        raise AppError("Недостаточно прав для смены статуса", 403, "forbidden")
    return apply_status(db, actor, order, target, comment)


def reschedule(
    db: Session,
    actor: User,
    order_id: uuid.UUID,
    starts_at: datetime,
    studio_id: uuid.UUID | None,
    photographer_id: uuid.UUID | None,
) -> Order:
    if "orders:write" not in codes(db, actor):
        raise AppError("Недостаточно прав", 403, "forbidden")
    order = db.scalar(
        select(Order).options(*order_options()).where(Order.id == order_id, Order.organization_id == actor.organization_id).with_for_update()
    )
    if order is None:
        raise not_found()
    if order.status not in RESCHEDULE_STATUSES:
        raise AppError("Этот заказ уже нельзя перенести", 409, "invalid_transition")
    org = db.get(Organization, actor.organization_id)
    tz = zone(org.timezone)
    studio = load_studio(db, studio_id or order.studio_id, actor.organization_id)
    photo_id = photographer_id if photographer_id is not None else order.photographer_id
    photographer = load_photographer(db, photo_id, actor.organization_id) if photo_id else None
    service = load_service(db, order.service_id, actor.organization_id)
    assert_photographer_required(service, photographer)
    start = ensure_aware(starts_at)
    end = start + timedelta(minutes=order.duration_minutes)
    assert_interval(studio, photographer, start, end, tz)
    if order.booking_id:
        booking = db.scalar(select(Booking).where(Booking.id == order.booking_id).with_for_update())
    else:
        booking = None
    saved = _insert_booking(
        db,
        organization_id=actor.organization_id,
        studio_id=studio.id,
        photographer_id=photographer.id if photographer else None,
        client_id=order.client_id,
        service_id=order.service_id,
        start=start,
        end=end,
        actor_id=actor.id,
        existing=booking,
    )
    order.booking_id = saved.id
    order.studio_id = studio.id
    order.photographer_id = photographer.id if photographer else None
    order.starts_at = start
    order.ends_at = end
    db.add(
        OrderHistory(
            order_id=order.id,
            from_status=order.status,
            to_status=order.status,
            comment="Перенос фотосессии",
            changed_by=actor.id,
        )
    )
    notify(
        db,
        organization_id=order.organization_id,
        user_ids=[_client_user_id(db, order.client_id), _photographer_user_id(db, order.photographer_id)],
        type_="SESSION_RESCHEDULED",
        title="Фотосессия перенесена",
        body=f"Заказ {order.number} перенесён",
        payload={"order_id": str(order.id)},
    )
    db.flush()
    return load_order(db, actor, order.id)


def register_payment(
    db: Session,
    actor: User,
    *,
    order_id: uuid.UUID,
    amount: Decimal,
    method: str,
    kind: str,
    comment: str | None,
) -> Payment:
    if method not in {"CASH", "CASHLESS"} or kind not in {"PAYMENT", "PREPAYMENT", "REFUND"}:
        raise AppError("Некорректный тип платежа", 422, "invalid_payment")
    order = db.scalar(
        select(Order).options(selectinload(Order.payments)).where(Order.id == order_id, Order.organization_id == actor.organization_id).with_for_update()
    )
    if order is None:
        raise not_found()
    amount = money(amount)
    if amount <= 0:
        raise AppError("Сумма должна быть больше нуля", 422, "invalid_amount")
    bal = balance(order)
    if kind == "REFUND":
        if amount > bal["net"]:
            raise AppError("Сумма возврата больше оплаченной суммы", 400, "refund_too_large")
    else:
        if order.status == "CANCELLED":
            raise AppError("Нельзя принять оплату по отменённому заказу", 409, "order_cancelled")
        if amount > bal["debt"]:
            raise AppError("Сумма больше задолженности", 400, "payment_too_large")
    payment = Payment(
        organization_id=actor.organization_id,
        order_id=order.id,
        amount=amount,
        method=method,
        kind=kind,
        comment=comment,
        created_by=actor.id,
    )
    db.add(payment)
    db.flush()
    order.payments.append(payment)
    if kind != "REFUND":
        notify(
            db,
            organization_id=order.organization_id,
            user_ids=[_client_user_id(db, order.client_id), *_staff_ids(db, order.organization_id)],
            type_="PAYMENT_RECEIVED",
            title="Поступила оплата",
            body=f"По заказу {order.number} внесена оплата {amount}",
            payload={"order_id": str(order.id), "payment_id": str(payment.id)},
        )
    write_audit(
        db,
        organization_id=actor.organization_id,
        user_id=actor.id,
        action="payment.create",
        entity_type="payment",
        entity_id=payment.id,
        details={"order_id": str(order.id), "amount": str(amount), "kind": kind},
    )
    db.refresh(payment)
    return payment
