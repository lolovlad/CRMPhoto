from __future__ import annotations

import hmac
from datetime import timedelta

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.security import (
    create_access_token,
    hash_password,
    hash_token,
    new_recovery_code,
    new_refresh_token,
    validate_password_strength,
    verify_password,
)
from app.models import Client, Organization, PasswordResetToken, RefreshToken, User
from app.services.access import clear_access_cache, client_for_user, employee_for_user, roles
from app.services.notifications import write_audit
from app.services.rbac_sync import set_user_roles
from app.utils.contacts import normalize_email, normalize_phone
from app.utils.integrity import raise_integrity
from app.utils.time import utcnow
from sqlalchemy.exc import IntegrityError


def _issue_tokens(db: Session, user: User) -> dict:
    settings = get_settings()
    refresh = new_refresh_token()
    db.add(
        RefreshToken(
            user_id=user.id,
            token_hash=hash_token(refresh),
            expires_at=utcnow() + timedelta(days=settings.jwt_refresh_token_expire_days),
        )
    )
    db.flush()
    return {
        "access_token": create_access_token(user_id=user.id, organization_id=user.organization_id),
        "refresh_token": refresh,
        "token_type": "bearer",
    }


def revoke_all_refresh_tokens(db: Session, user_id) -> None:
    now = utcnow()
    rows = db.scalars(select(RefreshToken).where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))).all()
    for row in rows:
        row.revoked_at = now


def find_user(db: Session, identifier: str) -> User | None:
    value = identifier.strip()
    if "@" in value:
        try:
            email = normalize_email(value)
        except AppError:
            return None
        return db.scalar(select(User).where(User.email == email))
    try:
        phone = normalize_phone(value)
    except AppError:
        return None
    return db.scalar(select(User).where(User.phone == phone))


def profile(db: Session, user: User) -> dict:
    client = client_for_user(db, user)
    employee = employee_for_user(db, user)
    return {
        "id": user.id,
        "organization_id": user.organization_id,
        "full_name": user.full_name,
        "email": user.email,
        "phone": user.phone,
        "roles": sorted(roles(db, user)),
        "is_blocked": user.is_blocked,
        "client_id": client.id if client else None,
        "employee_id": employee.id if employee else None,
    }


def register(
    db: Session,
    *,
    full_name: str,
    email: str,
    phone: str,
    password: str,
    organization_slug: str | None,
) -> dict:
    validate_password_strength(password)
    email_n = normalize_email(email)
    phone_n = normalize_phone(phone)
    slug = organization_slug or get_settings().default_organization_slug
    org = db.scalar(select(Organization).where(Organization.slug == slug, Organization.is_active.is_(True)))
    if org is None:
        raise AppError("Организация не найдена", 404, "not_found")
    client = db.scalar(
        select(Client).where(
            Client.organization_id == org.id,
            Client.user_id.is_(None),
            or_(Client.email == email_n, Client.phone == phone_n),
        )
    )
    user = User(
        organization_id=org.id,
        email=email_n,
        phone=phone_n,
        password_hash=hash_password(password),
        full_name=full_name.strip(),
        is_active=True,
        is_blocked=False,
    )
    db.add(user)
    try:
        db.flush()
    except IntegrityError as exc:
        raise_integrity(exc)
    set_user_roles(db, user.id, ["CLIENT"])
    clear_access_cache(db)
    if client is None:
        client = Client(
            organization_id=org.id,
            user_id=user.id,
            full_name=user.full_name,
            phone=phone_n,
            email=email_n,
            registered_at=utcnow(),
        )
        db.add(client)
    else:
        client.user_id = user.id
        client.full_name = user.full_name
        client.phone = phone_n
        client.email = email_n
    db.flush()
    from app.services.loyalty import get_or_create_account

    get_or_create_account(db, client)
    write_audit(db, organization_id=org.id, user_id=user.id, action="auth.register", entity_type="user", entity_id=user.id)
    return _issue_tokens(db, user)


def login(db: Session, identifier: str, password: str) -> dict:
    user = find_user(db, identifier)
    if user is None or not verify_password(password, user.password_hash):
        raise AppError("Неверные учётные данные", 401, "invalid_credentials")
    if not user.is_active or user.is_blocked:
        raise AppError("Учётная запись заблокирована", 403, "blocked")
    write_audit(
        db,
        organization_id=user.organization_id,
        user_id=user.id,
        action="auth.login",
        entity_type="user",
        entity_id=user.id,
    )
    return _issue_tokens(db, user)


def refresh(db: Session, refresh_token: str) -> dict:
    row = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_token(refresh_token)))
    if row is None or row.revoked_at is not None or row.expires_at < utcnow():
        raise AppError("Сессия недействительна", 401, "invalid_refresh")
    user = db.get(User, row.user_id)
    if user is None or not user.is_active or user.is_blocked:
        raise AppError("Учётная запись заблокирована", 403, "blocked")
    row.revoked_at = utcnow()
    return _issue_tokens(db, user)


def logout(db: Session, refresh_token: str) -> None:
    row = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_token(refresh_token)))
    if row is None or row.revoked_at is not None:
        return
    row.revoked_at = utcnow()


def change_password(db: Session, user: User, current_password: str, new_password: str) -> dict:
    if not verify_password(current_password, user.password_hash):
        raise AppError("Текущий пароль указан неверно", 400, "invalid_password")
    validate_password_strength(new_password)
    user.password_hash = hash_password(new_password)
    revoke_all_refresh_tokens(db, user.id)
    write_audit(
        db,
        organization_id=user.organization_id,
        user_id=user.id,
        action="auth.password",
        entity_type="user",
        entity_id=user.id,
    )
    return _issue_tokens(db, user)


def request_recovery(db: Session, identifier: str) -> dict:
    user = find_user(db, identifier)
    result = {"detail": "Если учётная запись существует, создан код восстановления"}
    if user is None:
        return result
    code = new_recovery_code()
    db.add(
        PasswordResetToken(
            user_id=user.id,
            token_hash=hash_token(code),
            expires_at=utcnow() + timedelta(minutes=15),
        )
    )
    settings = get_settings()
    if settings.is_development and settings.debug:
        result["dev_code"] = code
    return result


def confirm_recovery(db: Session, identifier: str, code: str, new_password: str) -> dict:
    validate_password_strength(new_password)
    user = find_user(db, identifier)
    if user is None:
        raise AppError("Неверный код восстановления", 400, "invalid_code")
    rows = db.scalars(
        select(PasswordResetToken)
        .where(PasswordResetToken.user_id == user.id, PasswordResetToken.used_at.is_(None))
        .order_by(PasswordResetToken.created_at.desc())
    ).all()
    matched = None
    for row in rows:
        if row.expires_at < utcnow():
            continue
        if hmac.compare_digest(row.token_hash, hash_token(code.strip())):
            matched = row
            break
    if matched is None:
        raise AppError("Неверный код восстановления", 400, "invalid_code")
    matched.used_at = utcnow()
    user.password_hash = hash_password(new_password)
    revoke_all_refresh_tokens(db, user.id)
    return _issue_tokens(db, user)


def update_profile(db: Session, user: User, *, full_name: str | None, email: str | None, phone: str | None, fcm_token: str | None) -> User:
    if full_name is not None:
        user.full_name = full_name.strip()
    if email is not None:
        user.email = normalize_email(email)
    if phone is not None:
        user.phone = normalize_phone(phone)
    if fcm_token is not None:
        user.fcm_token = fcm_token or None
    client = client_for_user(db, user)
    if client is not None:
        client.full_name = user.full_name
        client.email = user.email
        client.phone = user.phone
    try:
        db.flush()
    except IntegrityError as exc:
        raise_integrity(exc)
    return user
