from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.deps import permissions_required
from app.database.session import get_db
from app.models import User
from app.schemas.requests import ClientIn, ClientUpdate, InteractionIn
from app.services import clients as client_service

router = APIRouter(prefix="/clients", tags=["clients"])


@router.get("", summary="Поиск и список клиентов")
def list_clients(
    q: str | None = None,
    include_archived: bool = False,
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    user: User = Depends(permissions_required("clients:read")),
    db: Session = Depends(get_db),
) -> dict:
    return client_service.list_clients(db, user, query=q, include_archived=include_archived, page=page, size=size)


@router.post("", status_code=201, summary="Создание клиента без регистрации в приложении")
def create_client(payload: ClientIn, user: User = Depends(permissions_required("clients:write")), db: Session = Depends(get_db)) -> dict:
    return client_service.create_client(db, user, **payload.model_dump())


@router.get("/{client_id}", summary="Карточка клиента")
def get_client(client_id: UUID, user: User = Depends(permissions_required("clients:read")), db: Session = Depends(get_db)) -> dict:
    return client_service.get_client(db, user, client_id)


@router.patch("/{client_id}", summary="Изменение клиента")
def update_client(
    client_id: UUID,
    payload: ClientUpdate,
    user: User = Depends(permissions_required("clients:write")),
    db: Session = Depends(get_db),
) -> dict:
    return client_service.update_client(db, user, client_id, payload.model_dump(exclude_unset=True))


@router.post("/{client_id}/archive", summary="Архивирование клиента")
def archive(client_id: UUID, user: User = Depends(permissions_required("clients:write")), db: Session = Depends(get_db)) -> dict:
    return client_service.set_archived(db, user, client_id, True)


@router.post("/{client_id}/restore", summary="Возврат клиента из архива")
def restore(client_id: UUID, user: User = Depends(permissions_required("clients:write")), db: Session = Depends(get_db)) -> dict:
    return client_service.set_archived(db, user, client_id, False)


@router.get("/{client_id}/interactions", summary="История взаимодействий")
def interactions(client_id: UUID, user: User = Depends(permissions_required("clients:read")), db: Session = Depends(get_db)) -> list[dict]:
    return client_service.list_interactions(db, user, client_id)


@router.post("/{client_id}/interactions", status_code=201, summary="Новая запись взаимодействия")
def add_interaction(
    client_id: UUID,
    payload: InteractionIn,
    user: User = Depends(permissions_required("clients:write")),
    db: Session = Depends(get_db),
) -> dict:
    return client_service.add_interaction(db, user, client_id, payload.type, payload.note)
