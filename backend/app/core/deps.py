from __future__ import annotations

from collections.abc import Callable
from uuid import UUID

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.core.security import decode_token
from app.database.session import get_db
from app.models import Permission, Role, RolePermission, User, UserRole

bearer = HTTPBearer(auto_error=False)


def permission_codes(db: Session, user_id: UUID) -> set[str]:
    stmt = (
        select(Permission.code)
        .join(RolePermission, RolePermission.permission_id == Permission.id)
        .join(UserRole, UserRole.role_id == RolePermission.role_id)
        .where(UserRole.user_id == user_id)
    )
    return set(db.scalars(stmt).all())


def role_codes(db: Session, user_id: UUID) -> set[str]:
    stmt = select(Role.code).join(UserRole, UserRole.role_id == Role.id).where(UserRole.user_id == user_id)
    return set(db.scalars(stmt).all())


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None:
        raise AppError("Требуется авторизация", 401, "unauthorized")
    payload = decode_token(credentials.credentials)
    if payload.get("type") != "access":
        raise AppError("Некорректный токен", 401, "token_invalid")
    try:
        user_id = UUID(payload["sub"])
    except (KeyError, ValueError) as exc:
        raise AppError("Некорректный токен", 401, "token_invalid") from exc
    user = db.get(User, user_id)
    if user is None:
        raise AppError("Требуется авторизация", 401, "unauthorized")
    if not user.is_active or user.is_blocked:
        raise AppError("Учётная запись заблокирована", 403, "blocked")
    return user


def permissions_required(*codes: str) -> Callable:
    def _dep(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> User:
        have = permission_codes(db, user.id)
        missing = [code for code in codes if code not in have]
        if missing:
            raise AppError("Недостаточно прав", 403, "forbidden")
        return user

    return _dep


def permissions_any(*codes: str) -> Callable:
    def _dep(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> User:
        have = permission_codes(db, user.id)
        if not any(code in have for code in codes):
            raise AppError("Недостаточно прав", 403, "forbidden")
        return user

    return _dep
