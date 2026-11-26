from datetime import date, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.deps import permissions_required
from app.database.session import get_db
from app.models import User
from app.services import analytics as analytics_service
from app.utils.time import utcnow

router = APIRouter(prefix="/analytics", tags=["analytics"])


def _period(date_from: date | None, date_to: date | None) -> tuple[date, date]:
    today = utcnow().date()
    return date_from or (today - timedelta(days=30)), date_to or today


@router.get("/summary", summary="Сводка за период")
def summary(
    date_from: date | None = None,
    date_to: date | None = None,
    user: User = Depends(permissions_required("analytics:read")),
    db: Session = Depends(get_db),
) -> dict:
    start, end = _period(date_from, date_to)
    return analytics_service.summary(db, user, start, end)


@router.get("/revenue-by-month", summary="Выручка по месяцам")
def revenue(
    date_from: date | None = None,
    date_to: date | None = None,
    user: User = Depends(permissions_required("analytics:read")),
    db: Session = Depends(get_db),
) -> list[dict]:
    start, end = _period(date_from, date_to)
    return analytics_service.revenue_by_month(db, user, start, end)


@router.get("/services", summary="Популярные услуги")
def services(
    date_from: date | None = None,
    date_to: date | None = None,
    user: User = Depends(permissions_required("analytics:read")),
    db: Session = Depends(get_db),
) -> list[dict]:
    start, end = _period(date_from, date_to)
    return analytics_service.popular_services(db, user, start, end)


@router.get("/studios", summary="Загрузка помещений")
def studios(
    date_from: date | None = None,
    date_to: date | None = None,
    user: User = Depends(permissions_required("analytics:read")),
    db: Session = Depends(get_db),
) -> list[dict]:
    start, end = _period(date_from, date_to)
    return analytics_service.studio_load(db, user, start, end)


@router.get("/photographers", summary="Загрузка фотографов")
def photographers(
    date_from: date | None = None,
    date_to: date | None = None,
    user: User = Depends(permissions_required("analytics:read")),
    db: Session = Depends(get_db),
) -> list[dict]:
    start, end = _period(date_from, date_to)
    return analytics_service.photographer_load(db, user, start, end)
