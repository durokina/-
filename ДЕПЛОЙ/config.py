"""Application configuration loaded from environment variables."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


def _env(name: str, default: str = "") -> str:
    value = os.getenv(name)
    return default if value is None else value.strip()


def _env_nonempty(name: str, default: str) -> str:
    """Like _env, but an empty value in .env falls back to the default."""
    return _env(name) or default


def _env_int(name: str, default: int) -> int:
    raw = _env(name)
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _env_float(name: str, default: float) -> float:
    raw = _env(name)
    if not raw:
        return default
    try:
        return float(raw)
    except ValueError:
        return default


def _parse_admin_ids(raw: str) -> tuple[int, ...]:
    ids: list[int] = []
    for part in re.split(r"[,\s;]+", raw):
        part = part.strip()
        if not part:
            continue
        try:
            value = int(part)
        except ValueError:
            continue
        if value > 0 and value not in ids:
            ids.append(value)
    return tuple(ids)


def _default_database_url() -> str:
    path = (BASE_DIR / "data" / "mcity.db").as_posix()
    return f"sqlite+aiosqlite:///{path}"


@dataclass(frozen=True, slots=True)
class Settings:
    bot_token: str = ""
    admin_ids: tuple[int, ...] = field(default_factory=tuple)
    channel_id: str = ""
    channel_url: str = ""
    support_telegram: str = ""
    contact_phone: str = ""
    contact_email: str = ""
    contact_address: str = "Москва, Тверская улица"
    contact_website: str = ""
    database_url: str = field(default_factory=_default_database_url)
    media_dir: Path = BASE_DIR / "media"
    data_dir: Path = BASE_DIR / "data"
    uploads_dir: Path = field(default_factory=lambda: BASE_DIR / "data" / "uploads")
    logs_dir: Path = BASE_DIR / "logs"
    log_level: str = "INFO"
    timezone: str = "Europe/Moscow"
    broadcast_delay: float = 0.06
    duplicate_window_minutes: int = 10
    max_upload_mb: int = 20

    @classmethod
    def from_env(cls) -> "Settings":
        media_dir = Path(_env_nonempty("MEDIA_DIR", str(BASE_DIR / "media"))).expanduser()
        data_dir = Path(_env_nonempty("DATA_DIR", str(BASE_DIR / "data"))).expanduser()
        return cls(
            bot_token=_env("BOT_TOKEN"),
            admin_ids=_parse_admin_ids(_env("ADMIN_IDS")),
            channel_id=_env("CHANNEL_ID"),
            channel_url=_env("CHANNEL_URL"),
            support_telegram=_env("SUPPORT_TELEGRAM"),
            contact_phone=_env("CONTACT_PHONE"),
            contact_email=_env("CONTACT_EMAIL"),
            contact_address=_env("CONTACT_ADDRESS", "Москва, Тверская улица"),
            contact_website=_env("CONTACT_WEBSITE"),
            database_url=_env_nonempty("DATABASE_URL", _default_database_url()),
            media_dir=media_dir,
            data_dir=data_dir,
            uploads_dir=Path(
                _env_nonempty("UPLOAD_DIR", str(data_dir / "uploads"))
            ).expanduser(),
            logs_dir=Path(_env_nonempty("LOGS_DIR", str(BASE_DIR / "logs"))).expanduser(),
            log_level=_env_nonempty("LOG_LEVEL", "INFO").upper(),
            timezone=_env_nonempty("TIMEZONE", "Europe/Moscow"),
            broadcast_delay=max(0.05, _env_float("BROADCAST_DELAY", 0.06)),
            duplicate_window_minutes=max(1, _env_int("DUPLICATE_WINDOW_MINUTES", 10)),
            max_upload_mb=max(1, _env_int("MAX_UPLOAD_MB", 20)),
        )

    def ensure_directories(self) -> None:
        for path in (
            self.media_dir,
            self.uploads_dir,
            self.data_dir,
            self.data_dir / "exports",
            self.logs_dir,
        ):
            path.mkdir(parents=True, exist_ok=True)

    def validate_runtime(self) -> list[str]:
        """Return a list of human-readable configuration errors."""
        errors: list[str] = []
        if not self.bot_token:
            errors.append("BOT_TOKEN не задан в .env")
        elif not re.fullmatch(r"\d+:[A-Za-z0-9_-]{20,}", self.bot_token):
            errors.append("BOT_TOKEN имеет неверный формат")
        if not self.admin_ids:
            errors.append("ADMIN_IDS не задан — административная панель будет недоступна")
        if self.channel_url and not re.match(r"^https?://", self.channel_url):
            errors.append("CHANNEL_URL должен начинаться с https://")
        return errors

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")
