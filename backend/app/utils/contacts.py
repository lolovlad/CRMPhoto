from __future__ import annotations

import re

from app.core.exceptions import AppError


def normalize_email(value: str) -> str:
    email = value.strip().lower()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise AppError("Некорректная электронная почта", 422, "invalid_email")
    return email


def normalize_phone(value: str) -> str:
    raw = re.sub(r"[^\d+]", "", value.strip())
    if raw.startswith("00"):
        raw = "+" + raw[2:]
    if raw.startswith("8") and len(raw) == 11:
        raw = "+7" + raw[1:]
    elif raw.startswith("7") and len(raw) == 11:
        raw = "+" + raw
    elif not raw.startswith("+"):
        raw = "+" + raw
    digits = raw[1:]
    if not digits.isdigit() or not 10 <= len(digits) <= 15:
        raise AppError("Некорректный телефон", 422, "invalid_phone")
    return "+" + digits
