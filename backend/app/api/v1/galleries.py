from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, UploadFile
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.core.deps import permissions_any
from app.database.session import get_db
from app.models import User
from app.schemas.requests import GalleryIn, PublishIn
from app.services import galleries as gallery_service

router = APIRouter(tags=["galleries"])


@router.get("/galleries", summary="Галереи")
def list_galleries(
    order_id: UUID | None = None,
    user: User = Depends(permissions_any("galleries:read_all", "galleries:read_own", "galleries:write", "retouch:read")),
    db: Session = Depends(get_db),
) -> list[dict]:
    return gallery_service.list_galleries(db, user, order_id)


@router.post("/galleries", status_code=201, summary="Создание альбома")
def create_gallery(
    payload: GalleryIn,
    user: User = Depends(permissions_any("galleries:write", "galleries:read_all")),
    db: Session = Depends(get_db),
) -> dict:
    return gallery_service.create_gallery(db, user, order_id=payload.order_id, title=payload.title)


@router.get("/galleries/{gallery_id}", summary="Альбом")
def get_gallery(
    gallery_id: UUID,
    user: User = Depends(permissions_any("galleries:read_all", "galleries:read_own", "galleries:write", "retouch:read")),
    db: Session = Depends(get_db),
) -> dict:
    return gallery_service.get_gallery(db, user, gallery_id)


@router.post("/galleries/{gallery_id}/publish", summary="Публикация галереи")
def publish(
    gallery_id: UUID,
    payload: PublishIn,
    user: User = Depends(permissions_any("galleries:write", "galleries:read_all")),
    db: Session = Depends(get_db),
) -> dict:
    return gallery_service.publish(db, user, gallery_id, payload.access_expires_at)


@router.post("/galleries/{gallery_id}/photos", status_code=201, summary="Загрузка фотографии")
async def upload_photo(
    gallery_id: UUID,
    kind: str = Form(...),
    file: UploadFile = File(...),
    user: User = Depends(permissions_any("galleries:write", "retouch:write", "galleries:read_all")),
    db: Session = Depends(get_db),
) -> dict:
    data = await file.read()
    return gallery_service.upload_photo(
        db,
        user,
        gallery_id,
        kind=kind,
        filename=file.filename or "photo",
        content_type=file.content_type or "application/octet-stream",
        data=data,
    )


@router.get("/photos/{photo_id}/download", summary="Скачивание фотографии")
def download(
    photo_id: UUID,
    user: User = Depends(permissions_any("galleries:read_all", "galleries:read_own", "galleries:write", "retouch:read")),
    db: Session = Depends(get_db),
) -> Response:
    data, photo = gallery_service.download_photo(db, user, photo_id)
    return Response(content=data, media_type=photo.content_type, headers={"Content-Disposition": f'inline; filename="{photo.filename}"'})


@router.post("/photos/{photo_id}/link", summary="Временная подписанная ссылка")
def link(
    photo_id: UUID,
    user: User = Depends(permissions_any("galleries:read_all", "galleries:read_own", "galleries:write", "retouch:read")),
    db: Session = Depends(get_db),
) -> dict:
    photo_payload = None
    for gallery in gallery_service.list_galleries(db, user, None):
        for photo in gallery["photos"]:
            if photo["id"] == photo_id:
                photo_payload = photo
    if photo_payload is None:
        from app.core.exceptions import not_found

        raise not_found()
    return {"url": photo_payload["signed_url"], "expires_in_minutes": 30}


@router.delete("/photos/{photo_id}", status_code=204, summary="Удаление фотографии")
def delete_photo(
    photo_id: UUID,
    user: User = Depends(permissions_any("galleries:write", "galleries:read_all", "retouch:write")),
    db: Session = Depends(get_db),
) -> None:
    gallery_service.delete_photo(db, user, photo_id)


@router.get("/media/{token}", summary="Скачивание по подписанной ссылке")
def media(token: str, db: Session = Depends(get_db)) -> Response:
    data, photo = gallery_service.open_signed(db, token)
    return Response(content=data, media_type=photo.content_type)
