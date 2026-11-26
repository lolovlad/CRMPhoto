from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.deps import permissions_any, permissions_required
from app.database.session import get_db
from app.models import User
from app.schemas.requests import HoldOrderIn, OrderIn, RescheduleIn, TransitionIn
from app.services import orders as order_service

router = APIRouter(prefix="/orders", tags=["orders"])


@router.get("", summary="Список заказов")
def list_orders(
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    status: str | None = None,
    client_id: UUID | None = None,
    photographer_id: UUID | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    q: str | None = None,
    user: User = Depends(permissions_any("orders:read_all", "orders:read_assigned", "orders:read_own")),
    db: Session = Depends(get_db),
) -> dict:
    return order_service.list_orders(
        db,
        user,
        page=page,
        size=size,
        status=status,
        client_id=client_id,
        photographer_id=photographer_id,
        date_from=date_from,
        date_to=date_to,
        query=q,
    )


@router.post("", status_code=201, summary="Создание заказа")
def create_order(payload: OrderIn, user: User = Depends(permissions_required("orders:write")), db: Session = Depends(get_db)) -> dict:
    order = order_service.create_order(db, actor=user, allow_past=False, booking=None, **payload.model_dump())
    return order_service.serialize_order(order, detailed=True)


@router.post("/from-hold", status_code=201, summary="Заказ из временной брони")
def from_hold(
    payload: HoldOrderIn,
    user: User = Depends(permissions_any("bookings:create", "orders:write")),
    db: Session = Depends(get_db),
) -> dict:
    order = order_service.create_from_hold(db, actor=user, **payload.model_dump())
    return order_service.serialize_order(order, detailed=True)


@router.get("/{order_id}", summary="Детали заказа")
def get_order(
    order_id: UUID,
    user: User = Depends(permissions_any("orders:read_all", "orders:read_assigned", "orders:read_own")),
    db: Session = Depends(get_db),
) -> dict:
    return order_service.serialize_order(order_service.load_order(db, user, order_id), detailed=True)


@router.post("/{order_id}/transition", summary="Смена статуса")
def transition(
    order_id: UUID,
    payload: TransitionIn,
    user: User = Depends(permissions_any("orders:transition", "orders:write", "orders:read_own")),
    db: Session = Depends(get_db),
) -> dict:
    order = order_service.transition(db, user, order_id, payload.status, payload.comment)
    return order_service.serialize_order(order, detailed=True)


@router.post("/{order_id}/reschedule", summary="Перенос фотосессии")
def reschedule(
    order_id: UUID,
    payload: RescheduleIn,
    user: User = Depends(permissions_required("orders:write")),
    db: Session = Depends(get_db),
) -> dict:
    order = order_service.reschedule(db, user, order_id, payload.starts_at, payload.studio_id, payload.photographer_id)
    return order_service.serialize_order(order, detailed=True)


@router.get("/{order_id}/balance", summary="Задолженность по заказу")
def order_balance(
    order_id: UUID,
    user: User = Depends(permissions_any("payments:read_all", "payments:read_own", "orders:read_all")),
    db: Session = Depends(get_db),
) -> dict:
    order = order_service.load_order(db, user, order_id)
    return order_service.balance(order)
