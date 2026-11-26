from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.deps import permissions_any, permissions_required
from app.database.session import get_db
from app.models import User
from app.schemas.requests import PaymentIn
from app.services import orders as order_service
from app.services import payments as payment_service

router = APIRouter(prefix="/payments", tags=["payments"])


@router.get("", summary="Платежи")
def list_payments(
    user: User = Depends(permissions_any("payments:read_all", "payments:read_own")),
    db: Session = Depends(get_db),
) -> list[dict]:
    return payment_service.list_payments(db, user)


@router.post("", status_code=201, summary="Регистрация оплаты, предоплаты или возврата")
def create_payment(payload: PaymentIn, user: User = Depends(permissions_required("payments:write")), db: Session = Depends(get_db)) -> dict:
    payment = order_service.register_payment(db, user, **payload.model_dump())
    return {
        "id": payment.id,
        "order_id": payment.order_id,
        "amount": payment.amount,
        "method": payment.method,
        "kind": payment.kind,
        "comment": payment.comment,
        "created_at": payment.created_at,
    }


@router.get("/orders/{order_id}", summary="Платежи заказа")
def order_payments(
    order_id: UUID,
    user: User = Depends(permissions_any("payments:read_all", "payments:read_own", "orders:read_all")),
    db: Session = Depends(get_db),
) -> dict:
    order = order_service.load_order(db, user, order_id)
    payload = order_service.serialize_order(order, detailed=True)
    return {"payments": payload["payments"], "balance": payload["balance"]}
