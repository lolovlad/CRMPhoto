from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.database.session import get_db
from app.models import User
from app.schemas.requests import LoginIn, PasswordIn, RecoveryConfirmIn, RecoveryIn, RefreshIn, RegisterIn
from app.services import auth as auth_service

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", status_code=201, summary="Регистрация клиента")
def register(payload: RegisterIn, db: Session = Depends(get_db)) -> dict:
    return auth_service.register(db, **payload.model_dump())


@router.post("/login", summary="Вход по телефону или почте")
def login(payload: LoginIn, db: Session = Depends(get_db)) -> dict:
    return auth_service.login(db, payload.identifier, payload.password)


@router.post("/refresh", summary="Обновление токенов")
def refresh(payload: RefreshIn, db: Session = Depends(get_db)) -> dict:
    return auth_service.refresh(db, payload.refresh_token)


@router.post("/logout", summary="Выход и отзыв refresh-токена")
def logout(payload: RefreshIn, db: Session = Depends(get_db)) -> dict:
    auth_service.logout(db, payload.refresh_token)
    return {"detail": "Сессия завершена"}


@router.post("/password", summary="Смена пароля")
def change_password(payload: PasswordIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    return auth_service.change_password(db, user, payload.current_password, payload.new_password)


@router.post("/recovery", summary="Запрос кода восстановления")
def recovery(payload: RecoveryIn, db: Session = Depends(get_db)) -> dict:
    return auth_service.request_recovery(db, payload.identifier)


@router.post("/recovery/confirm", summary="Подтверждение кода и новый пароль")
def recovery_confirm(payload: RecoveryConfirmIn, db: Session = Depends(get_db)) -> dict:
    return auth_service.confirm_recovery(db, payload.identifier, payload.code, payload.new_password)
