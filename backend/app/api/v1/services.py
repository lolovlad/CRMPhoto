from uuid import UUID

from fastapi import APIRouter, Depends, File, UploadFile
from sqlalchemy.orm import Session

from app.core.deps import permissions_required
from app.database.session import get_db
from app.integrations import minio_storage
from app.models import User
from app.schemas.requests import AddonIn, AddonUpdate, ServiceIn, ServiceUpdate
from app.services import catalog as catalog_service
from app.services.galleries import safe_filename, validate_image

router = APIRouter(tags=["services"])


@router.get("/service-categories", summary="Категории услуг")
def categories(user: User = Depends(permissions_required("services:read")), db: Session = Depends(get_db)) -> list[dict]:
    return catalog_service.list_categories(db, user)


@router.get("/services", summary="Каталог услуг")
def list_services(
    category_id: UUID | None = None,
    include_inactive: bool = False,
    user: User = Depends(permissions_required("services:read")),
    db: Session = Depends(get_db),
) -> list[dict]:
    return catalog_service.list_services(db, user, category_id=category_id, include_inactive=include_inactive)


@router.post("/services", status_code=201, summary="Создание услуги")
def create_service(payload: ServiceIn, user: User = Depends(permissions_required("services:write")), db: Session = Depends(get_db)) -> dict:
    return catalog_service.create_service(db, user, payload.model_dump())


@router.get("/services/{service_id}", summary="Карточка услуги")
def get_service(service_id: UUID, user: User = Depends(permissions_required("services:read")), db: Session = Depends(get_db)) -> dict:
    return catalog_service.get_service(db, user, service_id)


@router.patch("/services/{service_id}", summary="Изменение услуги")
def update_service(
    service_id: UUID,
    payload: ServiceUpdate,
    user: User = Depends(permissions_required("services:write")),
    db: Session = Depends(get_db),
) -> dict:
    return catalog_service.update_service(db, user, service_id, payload.model_dump(exclude_unset=True))


@router.post("/services/{service_id}/addons", summary="Дополнительная опция")
def add_addon(
    service_id: UUID,
    payload: AddonIn,
    user: User = Depends(permissions_required("services:write")),
    db: Session = Depends(get_db),
) -> dict:
    return catalog_service.add_addon(db, user, service_id, payload.model_dump())


@router.patch("/services/{service_id}/addons/{addon_id}", summary="Изменение опции")
def update_addon(
    service_id: UUID,
    addon_id: UUID,
    payload: AddonUpdate,
    user: User = Depends(permissions_required("services:write")),
    db: Session = Depends(get_db),
) -> dict:
    return catalog_service.update_addon(db, user, service_id, addon_id, payload.model_dump(exclude_unset=True))


@router.post("/services/{service_id}/image", summary="Изображение услуги")
async def upload_image(
    service_id: UUID,
    file: UploadFile = File(...),
    user: User = Depends(permissions_required("services:write")),
    db: Session = Depends(get_db),
) -> dict:
    data = await file.read()
    content_type = file.content_type or "application/octet-stream"
    validate_image(data, content_type)
    key = f"org/{user.organization_id}/services/{service_id}_{safe_filename(file.filename or 'service.jpg')}"
    minio_storage.put_bytes(key, data, content_type)
    return catalog_service.set_image_key(db, user, service_id, key)
