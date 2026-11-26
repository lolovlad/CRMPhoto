from __future__ import annotations

import uuid
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import AppError, not_found
from app.models import Client, LoyaltyAccount, LoyaltyTransaction, Order, User
from app.services.access import get_for_org
from app.services.notifications import write_audit
from app.utils.integrity import raise_integrity
from app.utils.money import money
from app.utils.time import utcnow


def get_or_create_account(db: Session, client: Client) -> LoyaltyAccount:
    account = db.scalar(select(LoyaltyAccount).where(LoyaltyAccount.client_id == client.id).with_for_update())
    if account is not None:
        return account
    account = LoyaltyAccount(organization_id=client.organization_id, client_id=client.id, balance=Decimal("0.00"))
    db.add(account)
    try:
        db.flush()
    except IntegrityError as exc:
        raise_integrity(exc)
    return account


def lock_account(db: Session, client: Client) -> LoyaltyAccount:
    account = get_or_create_account(db, client)
    locked = db.scalar(select(LoyaltyAccount).where(LoyaltyAccount.id == account.id).with_for_update())
    if locked is None:
        raise not_found()
    return locked


def account_view(db: Session, client: Client) -> dict:
    account = db.scalar(select(LoyaltyAccount).where(LoyaltyAccount.client_id == client.id))
    balance = account.balance if account else Decimal("0.00")
    return {"client_id": client.id, "balance": balance, "account_id": account.id if account else None}


def transactions_for(db: Session, client: Client) -> list[LoyaltyTransaction]:
    account = db.scalar(select(LoyaltyAccount).where(LoyaltyAccount.client_id == client.id))
    if account is None:
        return []
    return list(
        db.scalars(
            select(LoyaltyTransaction)
            .where(LoyaltyTransaction.account_id == account.id)
            .order_by(LoyaltyTransaction.created_at.desc())
        ).all()
    )


def spend(db: Session, client: Client, order: Order, amount: Decimal, actor_id: uuid.UUID | None) -> None:
    amount = money(amount)
    if amount <= 0:
        return
    account = lock_account(db, client)
    if account.balance < amount:
        raise AppError("Недостаточно бонусов", 400, "loyalty_balance")
    account.balance = money(account.balance - amount)
    account.updated_at = utcnow()
    db.add(
        LoyaltyTransaction(
            organization_id=client.organization_id,
            account_id=account.id,
            order_id=order.id,
            amount=money(-amount),
            kind="REDEEM",
            comment=f"Списание по заказу {order.number}",
            created_by=actor_id,
        )
    )
    db.flush()


def refund_spent(db: Session, order: Order, actor_id: uuid.UUID | None) -> None:
    if order.bonus_spent <= 0:
        return
    existing = db.scalar(
        select(LoyaltyTransaction.id).where(
            LoyaltyTransaction.order_id == order.id,
            LoyaltyTransaction.kind == "ADJUSTMENT",
            LoyaltyTransaction.comment.like("Возврат бонусов%"),
        )
    )
    if existing is not None:
        return
    client = db.get(Client, order.client_id)
    if client is None:
        return
    account = lock_account(db, client)
    account.balance = money(account.balance + order.bonus_spent)
    account.updated_at = utcnow()
    db.add(
        LoyaltyTransaction(
            organization_id=order.organization_id,
            account_id=account.id,
            order_id=order.id,
            amount=money(order.bonus_spent),
            kind="ADJUSTMENT",
            comment=f"Возврат бонусов при отмене заказа {order.number}",
            created_by=actor_id,
        )
    )
    db.flush()


def accrue_for_completed(db: Session, order: Order, actor_id: uuid.UUID | None) -> None:
    existing = db.scalar(
        select(LoyaltyTransaction.id).where(
            LoyaltyTransaction.order_id == order.id,
            LoyaltyTransaction.kind == "ACCRUAL",
        )
    )
    if existing is not None:
        return
    percent = Decimal(get_settings().loyalty_accrual_percent)
    amount = money(order.total_price * percent / Decimal("100"))
    if amount <= 0:
        return
    client = db.get(Client, order.client_id)
    if client is None:
        return
    account = lock_account(db, client)
    account.balance = money(account.balance + amount)
    account.updated_at = utcnow()
    db.add(
        LoyaltyTransaction(
            organization_id=order.organization_id,
            account_id=account.id,
            order_id=order.id,
            amount=amount,
            kind="ACCRUAL",
            comment=f"Начисление за заказ {order.number}",
            created_by=actor_id,
        )
    )
    db.flush()


def adjust(db: Session, actor: User, client_id: uuid.UUID, amount: Decimal, comment: str) -> LoyaltyAccount:
    client = get_for_org(db, Client, client_id, actor.organization_id)
    account = lock_account(db, client)
    updated = money(account.balance + money(amount))
    if updated < 0:
        raise AppError("Баланс бонусов не может стать отрицательным", 400, "loyalty_balance")
    account.balance = updated
    account.updated_at = utcnow()
    db.add(
        LoyaltyTransaction(
            organization_id=client.organization_id,
            account_id=account.id,
            amount=money(amount),
            kind="ADJUSTMENT",
            comment=comment,
            created_by=actor.id,
        )
    )
    write_audit(
        db,
        organization_id=actor.organization_id,
        user_id=actor.id,
        action="loyalty.adjust",
        entity_type="client",
        entity_id=client.id,
        details={"amount": str(money(amount))},
    )
    db.flush()
    return account
