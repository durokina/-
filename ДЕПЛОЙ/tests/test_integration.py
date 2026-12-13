"""Router assembly, CSV export and channel/plugin sanity checks."""

from __future__ import annotations

import csv
from datetime import UTC, datetime

import pytest
from aiogram import Dispatcher
from aiogram.types import CallbackQuery, Chat, Message, Update, User

from bot import build_dispatcher
from config import Settings
from database import Database, make_fingerprint
from middlewares import _extract_user
from services.csv_export import export_applications_csv


@pytest.mark.asyncio
async def test_dispatcher_builds_with_expected_updates(db: Database, settings) -> None:
    dispatcher = build_dispatcher(settings, db)
    assert isinstance(dispatcher, Dispatcher)
    update_types = set(dispatcher.resolve_used_update_types())
    assert {"message", "callback_query"} <= update_types


@pytest.mark.asyncio
async def test_csv_export(db: Database, settings) -> None:
    await db.create_application(
        user_id=1,
        username="tester",
        name="Иван; Петров",
        contact="@ivan",
        phone="+7 999 111-22-33",
        comment="Строка\nс переносом",
        kind="founder",
        subject="Учредитель",
        fingerprint=make_fingerprint("Иван", "@ivan"),
    )
    applications = list(await db.all_applications())
    path = export_applications_csv(settings, applications)
    assert path.exists()
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.reader(handle, delimiter=";"))
    assert rows[0][0] == "ID"
    assert len(rows) == 2
    assert rows[1][2] == "Учредитель"
    assert rows[1][3] == "🆕 Новая"
    assert "\n" not in rows[1][8]


def test_settings_empty_overrides_use_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in (
        "DATABASE_URL",
        "MEDIA_DIR",
        "DATA_DIR",
        "UPLOAD_DIR",
        "LOGS_DIR",
        "LOG_LEVEL",
        "TIMEZONE",
    ):
        monkeypatch.setenv(name, "")
    settings = Settings.from_env()
    assert settings.database_url.startswith("sqlite+aiosqlite:///")
    assert settings.media_dir.name == "media"
    assert settings.data_dir.name == "data"
    assert settings.uploads_dir == settings.data_dir / "uploads"
    assert settings.logs_dir.name == "logs"
    assert settings.log_level == "INFO"
    assert settings.timezone == "Europe/Moscow"


def test_extract_user_from_message_and_callback() -> None:
    sender = User(id=42, is_bot=False, first_name="Иван")
    chat = Chat(id=42, type="private")
    message_update = Update(
        update_id=1,
        message=Message(
            message_id=1,
            date=datetime.now(UTC),
            chat=chat,
            from_user=sender,
            text="/start",
        ),
    )
    assert _extract_user(message_update) is sender

    callback_update = Update(
        update_id=2,
        callback_query=CallbackQuery(
            id="2",
            from_user=sender,
            chat_instance="test",
            message=Message(
                message_id=2,
                date=datetime.now(UTC),
                chat=chat,
                from_user=User(id=7, is_bot=True, first_name="Bot"),
                text="screen",
            ),
            data="menu:about",
        ),
    )
    assert _extract_user(callback_update) is sender
