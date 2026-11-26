from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from uuid import UUID

import jwt
from pwdlib import PasswordHash
from pwdlib.hashers.argon2 import Argon2Hasher

from app.core.config import get_settings
from app.core.exceptions import AppError


def _hasher() -> PasswordHash:
    settings = get_settings()
    if settings.app_env == "test":
        return PasswordHash((Argon2Hasher(time_cost=1, memory_cost=8192, parallelism=1),))
    return PasswordHash.recommended()


_password_hash = None


def password_hasher() -> PasswordHash:
    global _password_hash
    if _password_hash is None:
        _password_hash = _hasher()
    return _password_hash


def hash_password(password: str) -> str:
    return password_hasher().hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return password_hasher().verify(password, password_hash)
    except Exception:
        return False


def validate_password_strength(password: str) -> None:
    if len(password) < 8:
        raise AppError("Пароль должен содержать не меньше 8 символов", 422, "weak_password")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def create_access_token(*, user_id: UUID, organization_id: UUID) -> str:
    settings = get_settings()
    now = _now()
    payload = {
        "sub": str(user_id),
        "org": str(organization_id),
        "type": "access",
        "iat": int(now.timestamp()),
        "exp": now + timedelta(minutes=settings.jwt_access_token_expire_minutes),
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def create_media_token(*, photo_id: UUID, scope: str) -> str:
    settings = get_settings()
    now = _now()
    payload = {
        "sub": str(photo_id),
        "type": "media",
        "scope": scope,
        "iat": int(now.timestamp()),
        "exp": now + timedelta(minutes=settings.gallery_link_minutes),
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def decode_token(token: str) -> dict:
    settings = get_settings()
    try:
        return jwt.decode(token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm])
    except jwt.ExpiredSignatureError as exc:
        raise AppError("Сессия истекла", 401, "token_expired") from exc
    except jwt.PyJWTError as exc:
        raise AppError("Некорректный токен", 401, "token_invalid") from exc


def new_refresh_token() -> str:
    return secrets.token_urlsafe(48)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def new_recovery_code() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"
