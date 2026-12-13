"""Shared pytest fixtures."""

from __future__ import annotations

from pathlib import Path

import pytest_asyncio

from config import Settings
from database import Database

TEST_TOKEN = "123456789:AAHtest_token_for_pytest_only_12345"


def make_settings(tmp_path: Path) -> Settings:
    return Settings(
        bot_token=TEST_TOKEN,
        admin_ids=(111, 222),
        database_url=f"sqlite+aiosqlite:///{(tmp_path / 'test.db').as_posix()}",
        media_dir=tmp_path / "media",
        data_dir=tmp_path / "data",
        uploads_dir=tmp_path / "uploads",
        logs_dir=tmp_path / "logs",
    )


@pytest_asyncio.fixture
async def settings(tmp_path: Path) -> Settings:
    settings = make_settings(tmp_path)
    settings.ensure_directories()
    return settings


@pytest_asyncio.fixture
async def db(settings: Settings):
    database = Database(settings)
    await database.init()
    try:
        yield database
    finally:
        await database.close()
