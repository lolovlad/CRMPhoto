from __future__ import annotations

from sqlalchemy.exc import IntegrityError

from app.core.exceptions import AppError

_MAP = (
    ("bookings_studio_no_overlap", "Помещение уже занято на это время", "studio_overlap"),
    ("bookings_photographer_no_overlap", "Фотограф уже занят на это время", "photographer_overlap"),
    ("uq_users_email", "Пользователь с такой почтой уже существует", "email_taken"),
    ("uq_users_phone", "Пользователь с таким телефоном уже существует", "phone_taken"),
    ("users_email_key", "Пользователь с такой почтой уже существует", "email_taken"),
    ("users_phone_key", "Пользователь с таким телефоном уже существует", "phone_taken"),
    ("uq_reviews_order_client_active", "Отзыв по этому заказу уже оставлен", "review_exists"),
    ("uq_orders_org_number", "Номер заказа уже используется", "order_number"),
    ("ck_loyalty_balance", "Недостаточно бонусов", "loyalty_balance"),
)


def raise_integrity(exc: IntegrityError) -> None:
    message = str(getattr(exc, "orig", exc))
    for key, detail, code in _MAP:
        if key in message:
            raise AppError(detail, 409, code) from exc
    raise AppError("Нарушение целостности данных", 409, "integrity") from exc
