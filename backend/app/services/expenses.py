from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import not_found
from app.models import Expense, User
from app.services.notifications import write_audit
from app.utils.money import money


def _serialize(row: Expense) -> dict:
    return {
        "id": row.id,
        "category": row.category,
        "amount": row.amount,
        "description": row.description,
        "occurred_on": row.occurred_on,
        "created_at": row.created_at,
    }


def list_expenses(db: Session, actor: User, date_from: date | None, date_to: date | None) -> list[dict]:
    stmt = select(Expense).where(Expense.organization_id == actor.organization_id)
    if date_from:
        stmt = stmt.where(Expense.occurred_on >= date_from)
    if date_to:
        stmt = stmt.where(Expense.occurred_on <= date_to)
    rows = db.scalars(stmt.order_by(Expense.occurred_on.desc())).all()
    return [_serialize(row) for row in rows]


def create_expense(db: Session, actor: User, *, category: str, amount: Decimal, description: str, occurred_on: date) -> dict:
    row = Expense(
        organization_id=actor.organization_id,
        category=category.strip(),
        amount=money(amount),
        description=description.strip(),
        occurred_on=occurred_on,
        created_by=actor.id,
    )
    db.add(row)
    db.flush()
    db.refresh(row)
    write_audit(db, organization_id=actor.organization_id, user_id=actor.id, action="expense.create", entity_type="expense", entity_id=row.id)
    return _serialize(row)


def update_expense(db: Session, actor: User, expense_id: uuid.UUID, data: dict) -> dict:
    row = db.get(Expense, expense_id)
    if row is None or row.organization_id != actor.organization_id:
        raise not_found()
    if data.get("category"):
        row.category = data["category"].strip()
    if data.get("amount") is not None:
        row.amount = money(data["amount"])
    if data.get("description"):
        row.description = data["description"].strip()
    if data.get("occurred_on"):
        row.occurred_on = data["occurred_on"]
    db.flush()
    return _serialize(row)


def delete_expense(db: Session, actor: User, expense_id: uuid.UUID) -> None:
    row = db.get(Expense, expense_id)
    if row is None or row.organization_id != actor.organization_id:
        raise not_found()
    db.delete(row)
