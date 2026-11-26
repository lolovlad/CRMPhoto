from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.deps import permissions_any, permissions_required
from app.database.session import get_db
from app.models import User
from app.schemas.requests import EmployeeIn, EmployeeUpdate, ScheduleDay
from app.services import employees as employee_service

router = APIRouter(prefix="/employees", tags=["employees"])


@router.get("", summary="Сотрудники")
def list_employees(
    role: str | None = None,
    user: User = Depends(permissions_required("employees:read")),
    db: Session = Depends(get_db),
) -> list[dict]:
    return employee_service.list_employees(db, user, role)


@router.post("", status_code=201, summary="Создание сотрудника и назначение ролей")
def create_employee(payload: EmployeeIn, user: User = Depends(permissions_required("employees:write")), db: Session = Depends(get_db)) -> dict:
    return employee_service.create_employee(db, user, payload.model_dump())


@router.get("/{employee_id}", summary="Карточка сотрудника")
def get_employee(employee_id: UUID, user: User = Depends(permissions_required("employees:read")), db: Session = Depends(get_db)) -> dict:
    return employee_service._serialize(db, user, employee_service._load(db, user, employee_id))


@router.patch("/{employee_id}", summary="Изменение профиля и ролей")
def update_employee(
    employee_id: UUID,
    payload: EmployeeUpdate,
    user: User = Depends(permissions_required("employees:write")),
    db: Session = Depends(get_db),
) -> dict:
    return employee_service.update_employee(db, user, employee_id, payload.model_dump(exclude_unset=True))


@router.put("/{employee_id}/schedule", summary="График сотрудника")
def schedule(
    employee_id: UUID,
    items: list[ScheduleDay],
    user: User = Depends(permissions_required("employees:write")),
    db: Session = Depends(get_db),
) -> list[dict]:
    return employee_service.replace_schedule(db, user, employee_id, [item.model_dump() for item in items])


@router.get("/{employee_id}/schedule", summary="Просмотр графика")
def get_schedule(
    employee_id: UUID,
    user: User = Depends(permissions_any("employees:read", "schedule:read")),
    db: Session = Depends(get_db),
) -> list[dict]:
    return employee_service.get_schedule(db, user, employee_id)


@router.post("/{employee_id}/block", summary="Блокировка сотрудника")
def block(employee_id: UUID, user: User = Depends(permissions_required("employees:write")), db: Session = Depends(get_db)) -> dict:
    return employee_service.set_blocked(db, user, employee_id, True)


@router.post("/{employee_id}/unblock", summary="Разблокировка сотрудника")
def unblock(employee_id: UUID, user: User = Depends(permissions_required("employees:write")), db: Session = Depends(get_db)) -> dict:
    return employee_service.set_blocked(db, user, employee_id, False)


@router.get("/{employee_id}/orders", summary="Назначенные заказы")
def orders(employee_id: UUID, user: User = Depends(permissions_required("employees:read")), db: Session = Depends(get_db)) -> list[dict]:
    return employee_service.employee_orders(db, user, employee_id)


@router.get("/{employee_id}/stats", summary="Статистика сотрудника")
def stats(employee_id: UUID, user: User = Depends(permissions_required("employees:read")), db: Session = Depends(get_db)) -> dict:
    return employee_service.employee_stats(db, user, employee_id)
