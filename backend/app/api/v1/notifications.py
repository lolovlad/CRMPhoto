from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, permissions_required
from app.database.session import get_db
from app.models import User
from app.services import notifications as notification_service

router = APIRouter(prefix="/notifications", tags=["notifications"])


@router.get("", summary="Уведомления пользователя")
def list_notifications(user: User = Depends(permissions_required("notifications:read")), db: Session = Depends(get_db)) -> list[dict]:
    return notification_service.list_for_user(db, user)


@router.post("/{notification_id}/read", summary="Отметить прочитанным")
def read(notification_id: UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    return notification_service.mark_read(db, user, notification_id)


@router.post("/read-all", summary="Отметить все прочитанными")
def read_all(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    return notification_service.mark_all_read(db, user)
