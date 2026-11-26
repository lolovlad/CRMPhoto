from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.core.exceptions import AppError


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def ensure_aware(value: datetime) -> datetime:
    if value.tzinfo is None or value.tzinfo.utcoffset(value) is None:
        raise AppError("Укажите часовой пояс даты и времени", 422, "timezone_required")
    return value.astimezone(timezone.utc)


def zone(name: str) -> ZoneInfo:
    try:
        return ZoneInfo(name)
    except ZoneInfoNotFoundError as exc:
        raise AppError("Некорректный часовой пояс", 400, "invalid_timezone") from exc


def period_bounds(date_from: date, date_to: date, tz: ZoneInfo) -> tuple[datetime, datetime]:
    if date_to < date_from:
        raise AppError("Дата окончания раньше даты начала", 400, "invalid_period")
    if (date_to - date_from).days > 366:
        raise AppError("Период не может быть длиннее 366 дней", 400, "invalid_period")
    start = datetime.combine(date_from, time.min, tzinfo=tz)
    end = datetime.combine(date_to + timedelta(days=1), time.min, tzinfo=tz)
    return start.astimezone(timezone.utc), end.astimezone(timezone.utc)


def overlaps(start_a: datetime, end_a: datetime, start_b: datetime, end_b: datetime) -> bool:
    return start_a < end_b and end_a > start_b


def same_local_day(start: datetime, end: datetime, tz: ZoneInfo) -> bool:
    return start.astimezone(tz).date() == end.astimezone(tz).date()
