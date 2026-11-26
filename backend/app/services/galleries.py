from __future__ import annotations

import re
import uuid
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.config import get_settings
from app.core.exceptions import AppError, not_found
from app.core.security import create_media_token, decode_token
from app.integrations import minio_storage
from app.models import Gallery, Order, Photo, User
from app.services.access import can_read_order, client_for_user, codes
from app.services.notifications import notify
from app.services.orders import _client_user_id
from app.utils.time import ensure_aware, utcnow

_PNG = b"\x89PNG\r\n\x1a\n"
_JPEG = b"\xff\xd8\xff"


def validate_image(data: bytes, content_type: str) -> None:
    settings = get_settings()
    if content_type not in settings.allowed_image_types:
        raise AppError("Допустимы только JPEG, PNG и WEBP", 415, "unsupported_media")
    if len(data) == 0 or len(data) > settings.max_upload_bytes:
        raise AppError("Недопустимый размер файла", 413, "file_too_large")
    valid = (
        (content_type == "image/jpeg" and data.startswith(_JPEG))
        or (content_type == "image/png" and data.startswith(_PNG))
        or (content_type == "image/webp" and data.startswith(b"RIFF") and data[8:12] == b"WEBP")
    )
    if not valid:
        raise AppError("Содержимое файла не соответствует типу", 415, "unsupported_media")


def safe_filename(name: str) -> str:
    base = re.sub(r"[^A-Za-z0-9._-]", "_", (name or "photo").rsplit("/", 1)[-1].rsplit("\\", 1)[-1])
    return (base[:120] or "photo")


def _can_view(db: Session, user: User, gallery: Gallery) -> bool:
    if gallery.organization_id != user.organization_id:
        return False
    perms = codes(db, user)
    if "galleries:read_all" in perms:
        return True
    order = db.get(Order, gallery.order_id)
    if order is None:
        return False
    if "galleries:read_own" in perms:
        client = client_for_user(db, user)
        if client and order.client_id == client.id and gallery.is_published:
            if gallery.access_expires_at and gallery.access_expires_at < utcnow():
                return False
            return True
    if "galleries:write" in perms or "retouch:read" in perms or "retouch:write" in perms:
        return can_read_order(db, user, order)
    return False


def _serialize(db: Session, user: User, gallery: Gallery) -> dict:
    return {
        "id": gallery.id,
        "order_id": gallery.order_id,
        "title": gallery.title,
        "is_published": gallery.is_published,
        "access_expires_at": gallery.access_expires_at,
        "photos": [_photo(db, user, photo) for photo in gallery.photos],
    }


def _photo(db: Session, user: User, photo: Photo) -> dict:
    scope = "staff" if "galleries:read_own" not in codes(db, user) or "galleries:read_all" in codes(db, user) else "published"
    if "galleries:read_all" in codes(db, user) or "galleries:write" in codes(db, user):
        scope = "staff"
    token = create_media_token(photo_id=photo.id, scope=scope)
    return {
        "id": photo.id,
        "gallery_id": photo.gallery_id,
        "kind": photo.kind,
        "filename": photo.filename,
        "content_type": photo.content_type,
        "size_bytes": photo.size_bytes,
        "created_at": photo.created_at,
        "download_path": f"/api/v1/photos/{photo.id}/download",
        "signed_url": f"{get_settings().public_base_url.rstrip('/')}/storage/{token}",
    }


def list_galleries(db: Session, user: User, order_id: uuid.UUID | None) -> list[dict]:
    stmt = select(Gallery).options(selectinload(Gallery.photos)).where(Gallery.organization_id == user.organization_id)
    if order_id:
        stmt = stmt.where(Gallery.order_id == order_id)
    rows = []
    for gallery in db.scalars(stmt.order_by(Gallery.created_at.desc())).all():
        if _can_view(db, user, gallery):
            rows.append(_serialize(db, user, gallery))
    return rows


def get_gallery(db: Session, user: User, gallery_id: uuid.UUID) -> dict:
    gallery = db.scalar(
        select(Gallery).options(selectinload(Gallery.photos)).where(Gallery.id == gallery_id, Gallery.organization_id == user.organization_id)
    )
    if gallery is None or not _can_view(db, user, gallery):
        raise not_found()
    return _serialize(db, user, gallery)


def create_gallery(db: Session, user: User, *, order_id: uuid.UUID, title: str) -> dict:
    order = db.get(Order, order_id)
    if order is None or order.organization_id != user.organization_id or not can_read_order(db, user, order):
        raise not_found()
    perms = codes(db, user)
    if "galleries:read_all" not in perms and "galleries:write" not in perms:
        raise AppError("Недостаточно прав", 403, "forbidden")
    gallery = Gallery(
        organization_id=user.organization_id,
        order_id=order.id,
        title=title.strip(),
        is_published=False,
        created_by=user.id,
    )
    db.add(gallery)
    db.flush()
    return get_gallery(db, user, gallery.id)


def publish(db: Session, user: User, gallery_id: uuid.UUID, access_expires_at) -> dict:
    gallery = db.scalar(select(Gallery).where(Gallery.id == gallery_id, Gallery.organization_id == user.organization_id))
    if gallery is None or not _can_view(db, user, gallery):
        raise not_found()
    if "galleries:write" not in codes(db, user) and "galleries:read_all" not in codes(db, user):
        raise AppError("Недостаточно прав", 403, "forbidden")
    gallery.is_published = True
    gallery.access_expires_at = ensure_aware(access_expires_at) if access_expires_at else utcnow() + timedelta(days=90)
    order = db.get(Order, gallery.order_id)
    notify(
        db,
        organization_id=gallery.organization_id,
        user_ids=[_client_user_id(db, order.client_id) if order else None],
        type_="GALLERY_PUBLISHED",
        title="Галерея опубликована",
        body=gallery.title,
        payload={"gallery_id": str(gallery.id), "order_id": str(gallery.order_id)},
    )
    db.flush()
    return get_gallery(db, user, gallery.id)


def upload_photo(db: Session, user: User, gallery_id: uuid.UUID, *, kind: str, filename: str, content_type: str, data: bytes) -> dict:
    if kind not in {"ORIGINAL", "RETOUCHED"}:
        raise AppError("Укажите тип фотографии", 422, "invalid_kind")
    validate_image(data, content_type)
    gallery = db.scalar(select(Gallery).where(Gallery.id == gallery_id, Gallery.organization_id == user.organization_id))
    if gallery is None:
        raise not_found()
    order = db.get(Order, gallery.order_id)
    if order is None or not can_read_order(db, user, order):
        raise not_found()
    perms = codes(db, user)
    if kind == "ORIGINAL" and "galleries:write" not in perms and "galleries:read_all" not in perms:
        raise AppError("Недостаточно прав", 403, "forbidden")
    if kind == "RETOUCHED" and "retouch:write" not in perms and "galleries:read_all" not in perms:
        raise AppError("Недостаточно прав", 403, "forbidden")
    key = f"org/{user.organization_id}/galleries/{gallery.id}/{uuid.uuid4()}_{safe_filename(filename)}"
    minio_storage.put_bytes(key, data, content_type)
    photo = Photo(
        organization_id=user.organization_id,
        gallery_id=gallery.id,
        object_key=key,
        kind=kind,
        filename=safe_filename(filename),
        content_type=content_type,
        size_bytes=len(data),
        uploaded_by=user.id,
    )
    db.add(photo)
    db.flush()
    db.refresh(photo)
    return _photo(db, user, photo)


def download_photo(db: Session, user: User, photo_id: uuid.UUID) -> tuple[bytes, Photo]:
    photo = db.get(Photo, photo_id)
    if photo is None:
        raise not_found()
    gallery = db.get(Gallery, photo.gallery_id)
    if gallery is None or not _can_view(db, user, gallery):
        raise not_found()
    return minio_storage.get_bytes(photo.object_key), photo


def delete_photo(db: Session, user: User, photo_id: uuid.UUID) -> None:
    photo = db.get(Photo, photo_id)
    if photo is None or photo.organization_id != user.organization_id:
        raise not_found()
    gallery = db.get(Gallery, photo.gallery_id)
    order = db.get(Order, gallery.order_id) if gallery else None
    if gallery is None or order is None or not can_read_order(db, user, order):
        raise not_found()
    perms = codes(db, user)
    allowed = "galleries:read_all" in perms or photo.uploaded_by == user.id
    if not allowed:
        raise AppError("Недостаточно прав", 403, "forbidden")
    minio_storage.remove(photo.object_key)
    db.delete(photo)


def open_signed(db: Session, token: str) -> tuple[bytes, Photo]:
    payload = decode_token(token)
    if payload.get("type") != "media":
        raise AppError("Некорректная ссылка", 401, "token_invalid")
    photo = db.get(Photo, uuid.UUID(payload["sub"]))
    if photo is None:
        raise not_found()
    gallery = db.get(Gallery, photo.gallery_id)
    if gallery is None:
        raise not_found()
    if gallery.access_expires_at and gallery.access_expires_at < utcnow():
        raise AppError("Срок доступа к галерее истёк", 403, "gallery_expired")
    if payload.get("scope") == "published" and not gallery.is_published:
        raise AppError("Галерея не опубликована", 403, "gallery_unpublished")
    return minio_storage.get_bytes(photo.object_key), photo
