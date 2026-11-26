from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.deps import permissions_required
from app.database.session import get_db
from app.models import User
from app.schemas.requests import ExpenseIn, ExpenseUpdate
from app.services import expenses as expense_service

router = APIRouter(prefix="/expenses", tags=["expenses"])


@router.get("", summary="Расходы")
def list_expenses(
    date_from: date | None = None,
    date_to: date | None = None,
    user: User = Depends(permissions_required("expenses:read")),
    db: Session = Depends(get_db),
) -> list[dict]:
    return expense_service.list_expenses(db, user, date_from, date_to)


@router.post("", status_code=201, summary="Новый расход")
def create_expense(payload: ExpenseIn, user: User = Depends(permissions_required("expenses:write")), db: Session = Depends(get_db)) -> dict:
    return expense_service.create_expense(db, user, **payload.model_dump())


@router.patch("/{expense_id}", summary="Изменение расхода")
def update_expense(
    expense_id: UUID,
    payload: ExpenseUpdate,
    user: User = Depends(permissions_required("expenses:write")),
    db: Session = Depends(get_db),
) -> dict:
    return expense_service.update_expense(db, user, expense_id, payload.model_dump(exclude_unset=True))


@router.delete("/{expense_id}", status_code=204, summary="Удаление расхода")
def delete_expense(expense_id: UUID, user: User = Depends(permissions_required("expenses:write")), db: Session = Depends(get_db)) -> None:
    expense_service.delete_expense(db, user, expense_id)
