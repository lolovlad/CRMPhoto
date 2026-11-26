from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

from kivy.core.text import LabelBase
from kivy.utils import get_color_from_hex

BG = get_color_from_hex("#F7F7F5")
SURFACE = get_color_from_hex("#FFFFFF")
INK = get_color_from_hex("#242424")
MUTED = get_color_from_hex("#858585")
ACCENT = get_color_from_hex("#B58A68")
ACCENT_BG = get_color_from_hex("#F4EBE3")
LINE = get_color_from_hex("#EBEBE8")
SOFT = get_color_from_hex("#F1F0EC")
SUCCESS = get_color_from_hex("#3E6B52")
SUCCESS_BG = get_color_from_hex("#E7F1EB")
WARNING = get_color_from_hex("#8A5A32")
WARNING_BG = get_color_from_hex("#F6EEE6")
ERROR = get_color_from_hex("#8F3D3D")
ERROR_BG = get_color_from_hex("#F8ECEC")
WHITE = get_color_from_hex("#FFFFFF")
SCRIM = (0.14, 0.13, 0.12, 0.55)

# Совместимость со старыми импортами.
GRAPHITE = INK
PURPLE = ACCENT
CANVAS = BG

_FONTS = Path(__file__).resolve().parent / "fonts"
_REGULAR = _FONTS / "Inter-Regular.ttf"
_MEDIUM = _FONTS / "Inter-Medium.ttf"
_SEMI = _FONTS / "Inter-SemiBold.ttf"
if _REGULAR.exists():
    LabelBase.register(name="Inter", fn_regular=str(_REGULAR), fn_bold=str(_SEMI if _SEMI.exists() else _REGULAR))
    LabelBase.register(name="InterMedium", fn_regular=str(_MEDIUM if _MEDIUM.exists() else _REGULAR))
    FONT = "Inter"
    FONT_MEDIUM = "InterMedium"
else:
    FONT = "Roboto"
    FONT_MEDIUM = "RobotoMedium"

AVATAR_COLORS = (
    INK,
    ACCENT,
    get_color_from_hex("#5C534C"),
    get_color_from_hex("#3E4A45"),
    get_color_from_hex("#6E5A4E"),
)

MONTHS = (
    "января",
    "февраля",
    "марта",
    "апреля",
    "мая",
    "июня",
    "июля",
    "августа",
    "сентября",
    "октября",
    "ноября",
    "декабря",
)
MONTHS_NOM = (
    "январь",
    "февраль",
    "март",
    "апрель",
    "май",
    "июнь",
    "июль",
    "август",
    "сентябрь",
    "октябрь",
    "ноябрь",
    "декабрь",
)
WEEKDAYS = ("пн", "вт", "ср", "чт", "пт", "сб", "вс")
WEEKDAYS_FULL = ("понедельник", "вторник", "среда", "четверг", "пятница", "суббота", "воскресенье")

STATUS_LABEL = {
    "NEW": "Новая заявка",
    "PENDING_CONFIRMATION": "Ожидает",
    "CONFIRMED": "Подтверждён",
    "SHOOTING_COMPLETED": "Съёмка",
    "PROCESSING": "Обработка",
    "READY": "Готов",
    "COMPLETED": "Выдан",
    "CANCELLED": "Отменён",
    "HOLD": "Удержание",
    "IN_PROGRESS": "В работе",
    "REVIEW": "На проверке",
    "ASSIGNED": "Назначена",
    "NOT_ASSIGNED": "Без исполнителя",
}
PIPELINE = (
    ("NEW", "Заявка"),
    ("CONFIRMED", "Ок"),
    ("SHOOTING_COMPLETED", "Съёмка"),
    ("PROCESSING", "Ретушь"),
    ("READY", "Готов"),
    ("COMPLETED", "Выдан"),
)
ROLE_LABEL = {
    "OWNER": "Руководитель",
    "ADMIN": "Администратор",
    "PHOTOGRAPHER": "Фотограф",
    "RETOUCHER": "Ретушёр",
    "CLIENT": "Клиент",
}
PAYMENT_KIND = {"PAYMENT": "Оплата", "PREPAYMENT": "Предоплата", "REFUND": "Возврат"}
PAYMENT_METHOD = {"CASH": "Наличные", "CASHLESS": "Безнал"}
PHOTO_KIND = {"ORIGINAL": "Оригинал", "RETOUCHED": "Обработка"}
ACTIVE_BOOKING = {"NEW", "PENDING_CONFIRMATION", "CONFIRMED"}
CLIENT_CANCEL = {"NEW", "PENDING_CONFIRMATION", "CONFIRMED"}


def money(value) -> str:
    if value in (None, ""):
        return "0 ₽"
    try:
        number = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return f"{value} ₽"
    whole = number == number.to_integral()
    text = f"{number:,.0f}" if whole else f"{number:,.2f}"
    return text.replace(",", " ") + " ₽"


def as_float(value) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def status_label(code) -> str:
    return STATUS_LABEL.get(str(code or ""), str(code or "—"))


def status_tone(code) -> str:
    return {
        "NEW": "warning",
        "PENDING_CONFIRMATION": "warning",
        "CONFIRMED": "accent",
        "SHOOTING_COMPLETED": "accent",
        "HOLD": "accent",
        "PROCESSING": "neutral",
        "IN_PROGRESS": "accent",
        "REVIEW": "warning",
        "READY": "success",
        "COMPLETED": "success",
        "CANCELLED": "danger",
    }.get(str(code or ""), "neutral")


def tone_colors(tone: str):
    return {
        "success": (SUCCESS_BG, SUCCESS),
        "warning": (WARNING_BG, WARNING),
        "danger": (ERROR_BG, ERROR),
        "accent": (ACCENT_BG, ACCENT),
        "neutral": (SOFT, INK),
    }.get(tone, (SOFT, INK))


def parse_dt(value):
    if isinstance(value, datetime):
        return value
    if isinstance(value, date):
        return datetime(value.year, value.month, value.day)
    if not value:
        return None
    text = str(value).replace("Z", "+00:00")
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        return None


def time_hm(value) -> str:
    moment = parse_dt(value)
    if moment is None:
        return ""
    return f"{moment.hour:02d}:{moment.minute:02d}"


def short_date(value) -> str:
    moment = parse_dt(value)
    if moment is None:
        return str(value or "")
    return f"{moment.day} {MONTHS[moment.month - 1]}"


def when_label(value) -> str:
    moment = parse_dt(value)
    if moment is None:
        return str(value or "—")
    return f"{moment.day} {MONTHS[moment.month - 1]}, {moment.hour:02d}:{moment.minute:02d}"


def clock_range(start, end) -> str:
    left, right = time_hm(start), time_hm(end)
    if left and right:
        return f"{left}–{right}"
    return left or str(start or "")


def month_title(day: date) -> str:
    return f"{MONTHS_NOM[day.month - 1]} {day.year}"


def full_day(day: date) -> str:
    return f"{WEEKDAYS_FULL[day.weekday()]}, {day.day} {MONTHS[day.month - 1]}"


def greeting(moment: datetime | None = None) -> str:
    hour = (moment or datetime.now()).hour
    if hour < 12:
        return "Доброе утро"
    if hour < 18:
        return "Добрый день"
    return "Добрый вечер"


def first_name(full_name: str) -> str:
    parts = [part for part in str(full_name or "").split() if part]
    return parts[0] if parts else "гость"


def initials(full_name: str) -> str:
    parts = [part for part in str(full_name or "").split() if part]
    if not parts:
        return "•"
    if len(parts) == 1:
        return parts[0][:1].upper()
    return (parts[0][:1] + parts[1][:1]).upper()


def avatar_color(name: str):
    total = sum(ord(char) for char in (name or "x"))
    return AVATAR_COLORS[total % len(AVATAR_COLORS)]


def pipeline_index(status: str) -> int:
    if status in {"NEW", "PENDING_CONFIRMATION"}:
        return 0
    for index, (code, _label) in enumerate(PIPELINE):
        if code == status:
            return index
    return -1


def role_text(roles) -> str:
    return ", ".join(ROLE_LABEL.get(role, role) for role in (roles or [])) or "—"
