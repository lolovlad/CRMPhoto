from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.deps import permissions_any, permissions_required
from app.database.session import get_db
from app.models import User
from app.schemas.requests import ReviewIn
from app.services import reviews as review_service

router = APIRouter(prefix="/reviews", tags=["reviews"])


@router.get("", summary="Отзывы")
def list_reviews(user: User = Depends(permissions_any("reviews:read", "reviews:write")), db: Session = Depends(get_db)) -> list[dict]:
    return review_service.list_reviews(db, user)


@router.post("", status_code=201, summary="Отзыв по завершённому заказу")
def create_review(payload: ReviewIn, user: User = Depends(permissions_required("reviews:write")), db: Session = Depends(get_db)) -> dict:
    return review_service.create_review(db, user, **payload.model_dump())
