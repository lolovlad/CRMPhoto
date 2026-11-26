from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, permissions_required
from app.core.exceptions import not_found
from app.database.session import get_db
from app.models import Organization, User
from app.schemas.requests import OrganizationUpdate
from app.services import organization as organization_service

router = APIRouter(prefix="/organization", tags=["organization"])


@router.get("", summary="Организация текущего пользователя")
def get_org(user: User = Depends(permissions_required("organization:read")), db: Session = Depends(get_db)) -> dict:
    return organization_service.get_organization(db, user)


@router.patch("", summary="Настройки организации")
def update_org(
    payload: OrganizationUpdate,
    user: User = Depends(permissions_required("organization:manage")),
    db: Session = Depends(get_db),
) -> dict:
    return organization_service.update_organization(db, user, payload.model_dump(exclude_unset=True))


@router.get("/public/{slug}", summary="Публичная карточка студии")
def public_org(slug: str, db: Session = Depends(get_db)) -> dict:
    org = db.scalar(select(Organization).where(Organization.slug == slug, Organization.is_active.is_(True)))
    if org is None:
        raise not_found()
    return {"name": org.name, "slug": org.slug, "phone": org.phone, "address": org.address, "description": org.description}
