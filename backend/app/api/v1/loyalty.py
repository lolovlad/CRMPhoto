from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.deps import permissions_any, permissions_required
from app.database.session import get_db
from app.models import User
from app.schemas.requests import LoyaltyAdjustIn
from app.services.access import client_for_user, get_for_org
from app.services import loyalty as loyalty_service
from app.models import Client

router = APIRouter(prefix="/loyalty", tags=["loyalty"])


@router.get("/me", summary="Баланс бонусов клиента")
def my_balance(user: User = Depends(permissions_required("loyalty:read_own")), db: Session = Depends(get_db)) -> dict:
    client = client_for_user(db, user)
    if client is None:
        return {"client_id": None, "balance": "0.00", "account_id": None}
    return loyalty_service.account_view(db, client)


@router.get("/me/transactions", summary="История своих бонусов")
def my_transactions(user: User = Depends(permissions_required("loyalty:read_own")), db: Session = Depends(get_db)) -> list[dict]:
    client = client_for_user(db, user)
    if client is None:
        return []
    return [_tx(row) for row in loyalty_service.transactions_for(db, client)]


@router.get("/accounts/{client_id}", summary="Баланс клиента")
def account(
    client_id: UUID,
    user: User = Depends(permissions_any("loyalty:read_all", "loyalty:adjust")),
    db: Session = Depends(get_db),
) -> dict:
    client = get_for_org(db, Client, client_id, user.organization_id)
    return loyalty_service.account_view(db, client)


@router.get("/accounts/{client_id}/transactions", summary="Журнал бонусов клиента")
def transactions(
    client_id: UUID,
    user: User = Depends(permissions_any("loyalty:read_all", "loyalty:adjust")),
    db: Session = Depends(get_db),
) -> list[dict]:
    client = get_for_org(db, Client, client_id, user.organization_id)
    return [_tx(row) for row in loyalty_service.transactions_for(db, client)]


@router.post("/accounts/{client_id}/adjust", summary="Ручная корректировка бонусов")
def adjust(
    client_id: UUID,
    payload: LoyaltyAdjustIn,
    user: User = Depends(permissions_required("loyalty:adjust")),
    db: Session = Depends(get_db),
) -> dict:
    account = loyalty_service.adjust(db, user, client_id, payload.amount, payload.comment)
    return {"client_id": client_id, "balance": account.balance, "account_id": account.id}


def _tx(row) -> dict:
    return {
        "id": row.id,
        "amount": row.amount,
        "kind": row.kind,
        "order_id": row.order_id,
        "comment": row.comment,
        "created_at": row.created_at,
    }
