from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, permissions_required
from app.database.session import get_db
from app.models import User
from app.schemas.requests import ProfileUpdate
from app.services import auth as auth_service
from app.services import users as user_service

router = APIRouter(prefix="/users", tags=["users"])


@router.get("/me", summary="Профиль текущего пользователя")
def me(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    data = auth_service.profile(db, user)
    from app.services.access import codes

    data["permissions"] = sorted(codes(db, user))
    return data


@router.patch("/me", summary="Изменение профиля")
def update_me(payload: ProfileUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    auth_service.update_profile(db, user, **payload.model_dump(exclude_unset=True))
    return auth_service.profile(db, user)


@router.get("", summary="Пользователи организации")
def list_users(user: User = Depends(permissions_required("users:read")), db: Session = Depends(get_db)) -> list[dict]:
    return user_service.list_users(db, user)


@router.post("/{user_id}/block", summary="Блокировка учётной записи")
def block(user_id: UUID, user: User = Depends(permissions_required("users:write")), db: Session = Depends(get_db)) -> dict:
    return user_service.set_blocked(db, user, user_id, True)


@router.post("/{user_id}/unblock", summary="Разблокировка учётной записи")
def unblock(user_id: UUID, user: User = Depends(permissions_required("users:write")), db: Session = Depends(get_db)) -> dict:
    return user_service.set_blocked(db, user, user_id, False)
