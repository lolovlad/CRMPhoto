from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.deps import permissions_any
from app.database.session import get_db
from app.models import User
from app.schemas.requests import HoldIn
from app.services import booking as booking_service

router = APIRouter(prefix="/bookings", tags=["bookings"])


@router.get("/dates", summary="Даты со свободными интервалами")
def dates(
    service_id: UUID,
    studio_id: UUID,
    date_from: date,
    date_to: date,
    photographer_id: UUID | None = None,
    addon_ids: list[UUID] = Query(default=[]),
    user: User = Depends(permissions_any("bookings:read", "bookings:create")),
    db: Session = Depends(get_db),
) -> dict:
    return {
        "dates": booking_service.dates_with_slots(
            db,
            organization_id=user.organization_id,
            service_id=service_id,
            studio_id=studio_id,
            date_from=date_from,
            date_to=date_to,
            photographer_id=photographer_id,
            addon_ids=addon_ids,
        )
    }


@router.get("/slots", summary="Свободные интервалы на дату")
def slots(
    service_id: UUID,
    studio_id: UUID,
    day: date,
    photographer_id: UUID | None = None,
    addon_ids: list[UUID] = Query(default=[]),
    user: User = Depends(permissions_any("bookings:read", "bookings:create")),
    db: Session = Depends(get_db),
) -> dict:
    return {
        "slots": booking_service.slots_for_day(
            db,
            organization_id=user.organization_id,
            service_id=service_id,
            studio_id=studio_id,
            day=day,
            photographer_id=photographer_id,
            addon_ids=addon_ids,
        )
    }


@router.get("/photographers", summary="Фотографы, доступные для бронирования")
def photographers(
    user: User = Depends(permissions_any("bookings:read", "bookings:create")),
    db: Session = Depends(get_db),
) -> list[dict]:
    return booking_service.list_bookable_photographers(db, user.organization_id)


@router.post("/holds", status_code=201, summary="Временная бронь")
def hold(payload: HoldIn, user: User = Depends(permissions_any("bookings:create", "bookings:manage")), db: Session = Depends(get_db)) -> dict:
    booking = booking_service.create_hold(db, actor=user, **payload.model_dump())
    return {
        "id": booking.id,
        "status": booking.status,
        "starts_at": booking.starts_at,
        "ends_at": booking.ends_at,
        "hold_expires_at": booking.hold_expires_at,
        "studio_id": booking.studio_id,
        "photographer_id": booking.photographer_id,
        "service_id": booking.service_id,
    }


@router.post("/{booking_id}/cancel", summary="Отмена брони")
def cancel(booking_id: UUID, user: User = Depends(permissions_any("bookings:create", "bookings:manage")), db: Session = Depends(get_db)) -> dict:
    booking = booking_service.cancel_booking(db, user, booking_id)
    return {"id": booking.id, "status": booking.status}
