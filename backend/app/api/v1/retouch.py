from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.deps import permissions_any
from app.database.session import get_db
from app.models import User
from app.schemas.requests import RetouchIn, TransitionIn
from app.services import retouch as retouch_service

router = APIRouter(prefix="/retouch", tags=["retouch"])


@router.get("", summary="Задачи ретуши")
def list_tasks(user: User = Depends(permissions_any("retouch:read", "retouch:write", "orders:read_all")), db: Session = Depends(get_db)) -> list[dict]:
    return retouch_service.list_tasks(db, user)


@router.post("", status_code=201, summary="Назначение ретушёра")
def create_task(
    payload: RetouchIn,
    user: User = Depends(permissions_any("retouch:read", "orders:write")),
    db: Session = Depends(get_db),
) -> dict:
    return retouch_service.create_task(db, user, **payload.model_dump())


@router.get("/{task_id}", summary="Карточка задачи")
def get_task(
    task_id: UUID,
    user: User = Depends(permissions_any("retouch:read", "retouch:write", "orders:read_all")),
    db: Session = Depends(get_db),
) -> dict:
    return retouch_service.get_task(db, user, task_id)


@router.post("/{task_id}/transition", summary="Статус обработки")
def transition(
    task_id: UUID,
    payload: TransitionIn,
    user: User = Depends(permissions_any("retouch:write", "orders:write")),
    db: Session = Depends(get_db),
) -> dict:
    return retouch_service.transition_task(db, user, task_id, payload.status, payload.comment)
