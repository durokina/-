"""Formatting and validation helpers shared by handlers."""

from __future__ import annotations

import html
import re
from datetime import UTC, datetime

from timeutils import resolve_timezone

PHONE_RE = re.compile(r"^[+\d][\d\s\-()]{6,30}$")
TELEGRAM_RE = re.compile(
    r"^(?:@[A-Za-z0-9_]{4,32}|(?:https?://)?t\.me/[A-Za-z0-9_]{4,32})$",
    re.IGNORECASE,
)
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class ValidationError(ValueError):
    pass


def normalize_spaces(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()


def clean_name(value: str) -> str:
    value = normalize_spaces(value)
    if len(value) < 2:
        raise ValidationError("Имя слишком короткое. Укажите минимум 2 символа.")
    if len(value) > 80:
        raise ValidationError("Имя слишком длинное. Максимум 80 символов.")
    if value.startswith("/"):
        raise ValidationError("Пожалуйста, отправьте имя, а не команду.")
    return value


def clean_contact(value: str) -> str:
    value = normalize_spaces(value)
    if len(value) < 3:
        raise ValidationError("Контакт слишком короткий. Укажите Telegram или телефон.")
    if len(value) > 120:
        raise ValidationError("Контакт слишком длинный. Максимум 120 символов.")
    if value.startswith("/"):
        raise ValidationError("Пожалуйста, отправьте контакт, а не команду.")
    return value


def clean_phone(value: str) -> str:
    value = normalize_spaces(value)
    if not PHONE_RE.fullmatch(value):
        raise ValidationError(
            "Не удалось распознать номер. Укажите телефон в формате +7 999 123-45-67 "
            "или нажмите «Пропустить»."
        )
    digits = re.sub(r"\D", "", value)
    if not 10 <= len(digits) <= 15:
        raise ValidationError("В номере должно быть от 10 до 15 цифр.")
    return value


def clean_comment(value: str, *, min_len: int = 2, max_len: int = 1000) -> str:
    value = value.strip()
    if len(value) < min_len:
        raise ValidationError(f"Комментарий слишком короткий. Минимум {min_len} символа.")
    if len(value) > max_len:
        raise ValidationError(f"Комментарий слишком длинный. Максимум {max_len} символов.")
    if value.startswith("/"):
        raise ValidationError("Пожалуйста, отправьте текст, а не команду.")
    return value


def clean_content_text(value: str, *, max_len: int = 3000) -> str:
    value = value.strip()
    if len(value) < 10:
        raise ValidationError("Текст слишком короткий. Минимум 10 символов.")
    if len(value) > max_len:
        raise ValidationError(f"Текст слишком длинный. Максимум {max_len} символов.")
    return value


def validate_channel_url(value: str) -> str:
    value = value.strip()
    if not re.match(r"^https?://(t\.me|telegram\.me)/[A-Za-z0-9_+/%-]+$", value):
        raise ValidationError("Ссылка должна быть вида https://t.me/username.")
    return value


def validate_channel_id(value: str) -> str:
    value = value.strip()
    if re.fullmatch(r"-?\d{5,20}", value):
        return value
    if re.fullmatch(r"@?[A-Za-z][A-Za-z0-9_]{4,31}", value):
        return value if value.startswith("@") else f"@{value}"
    raise ValidationError(
        "Укажите @username канала или числовой ID вида -1001234567890."
    )


def format_datetime(value: datetime, timezone: str = "Europe/Moscow") -> str:
    tz = resolve_timezone(timezone)
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.astimezone(tz).strftime("%d.%m.%Y, %H:%M")


def format_date_short(value: datetime, timezone: str = "Europe/Moscow") -> str:
    tz = resolve_timezone(timezone)
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    local = value.astimezone(tz)
    months = (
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
    return f"{local.day} {months[local.month - 1]}, {local:%H:%M}"


def parse_event_datetime(value: str, timezone: str = "Europe/Moscow") -> datetime:
    value = normalize_spaces(value)
    formats = ("%d.%m.%Y %H:%M", "%d.%m.%y %H:%M", "%Y-%m-%d %H:%M")
    parsed: datetime | None = None
    for fmt in formats:
        try:
            parsed = datetime.strptime(value, fmt)
            break
        except ValueError:
            continue
    if parsed is None:
        raise ValidationError("Укажите дату и время в формате ДД.ММ.ГГГГ ЧЧ:ММ.")
    local = parsed.replace(tzinfo=resolve_timezone(timezone))
    result = local.astimezone(UTC).replace(tzinfo=None)
    if result < datetime.now(UTC).replace(tzinfo=None):
        raise ValidationError("Дата мероприятия должна быть в будущем.")
    return result


def telegram_link(username: str | None) -> str | None:
    if not username:
        return None
    return f"https://t.me/{username.lstrip('@')}"


def esc(value: object | None) -> str:
    return html.escape(str(value or ""), quote=False)


def short_caption(text: str, limit: int = 1024) -> str:
    if len(text) <= limit:
        return text
    cut = text[: limit - 1].rsplit("\n", 1)[0].rstrip()
    return f"{cut}…"
