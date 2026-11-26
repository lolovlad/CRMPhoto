from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.deps import permissions_required
from app.database.session import get_db
from app.models import User
from app.schemas.requests import HoursDay, StudioIn, StudioUpdate, ZoneIn
from app.services import studios as studio_service

router = APIRouter(prefix="/studios", tags=["studios"])


@router.get("", summary="Помещения")
def list_studios(
    include_inactive: bool = False,
    user: User = Depends(permissions_required("studios:read")),
    db: Session = Depends(get_db),
) -> list[dict]:
    return studio_service.list_studios(db, user, include_inactive)


@router.post("", status_code=201, summary="Создание помещения")
def create_studio(payload: StudioIn, user: User = Depends(permissions_required("studios:write")), db: Session = Depends(get_db)) -> dict:
    return studio_service.create_studio(db, user, payload.model_dump())


@router.get("/{studio_id}", summary="Карточка помещения")
def get_studio(studio_id: UUID, user: User = Depends(permissions_required("studios:read")), db: Session = Depends(get_db)) -> dict:
    return studio_service._studio(studio_service._load(db, user, studio_id))


@router.patch("/{studio_id}", summary="Изменение помещения")
def update_studio(
    studio_id: UUID,
    payload: StudioUpdate,
    user: User = Depends(permissions_required("studios:write")),
    db: Session = Depends(get_db),
) -> dict:
    return studio_service.update_studio(db, user, studio_id, payload.model_dump(exclude_unset=True))


@router.put("/{studio_id}/hours", summary="Часы работы")
def hours(
    studio_id: UUID,
    items: list[HoursDay],
    user: User = Depends(permissions_required("studios:write")),
    db: Session = Depends(get_db),
) -> dict:
    return studio_service.replace_hours(db, user, studio_id, [item.model_dump() for item in items])


@router.post("/{studio_id}/block", summary="Блокировка помещения")
def block(studio_id: UUID, user: User = Depends(permissions_required("studios:write")), db: Session = Depends(get_db)) -> dict:
    return studio_service.set_blocked(db, user, studio_id, True)


@router.post("/{studio_id}/unblock", summary="Снятие блокировки")
def unblock(studio_id: UUID, user: User = Depends(permissions_required("studios:write")), db: Session = Depends(get_db)) -> dict:
    return studio_service.set_blocked(db, user, studio_id, False)


@router.post("/{studio_id}/zones", summary="Фотозона")
def add_zone(
    studio_id: UUID,
    payload: ZoneIn,
    user: User = Depends(permissions_required("studios:write")),
    db: Session = Depends(get_db),
) -> dict:
    return studio_service.add_zone(db, user, studio_id, payload.name, payload.description)


@router.patch("/zones/{zone_id}", summary="Изменение фотозоны")
def update_zone(
    zone_id: UUID,
    payload: ZoneIn,
    user: User = Depends(permissions_required("studios:write")),
    db: Session = Depends(get_db),
) -> dict:
    return studio_service.update_zone(db, user, zone_id, payload.model_dump(exclude_unset=True))


@router.delete("/zones/{zone_id}", status_code=204, summary="Удаление фотозоны")
def delete_zone(zone_id: UUID, user: User = Depends(permissions_required("studios:write")), db: Session = Depends(get_db)) -> None:
    studio_service.delete_zone(db, user, zone_id)


@router.get("/{studio_id}/schedule", summary="Расписание помещения")
def schedule(
    studio_id: UUID,
    start: datetime,
    end: datetime,
    user: User = Depends(permissions_required("studios:read")),
    db: Session = Depends(get_db),
) -> list[dict]:
    return studio_service.studio_bookings(db, user, studio_id, start, end)
