"""Database behaviour: seeding, applications, events, media, statistics."""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest

from config import Settings
from database import Database, make_fingerprint


@pytest.mark.asyncio
async def test_seed_creates_defaults(db: Database) -> None:
    assert await db.count_upcoming_events() == 5
    assert "МСити" in await db.get_setting("about_text")
    assert await db.get_setting("contact_address")


@pytest.mark.asyncio
async def test_user_upsert_and_counts(db: Database) -> None:
    user = await db.upsert_user(500, "tester", "Иван", None, "ru")
    assert user.telegram_id == 500
    again = await db.upsert_user(500, "tester2", "Иван", "Петров", "ru")
    assert again.id == user.id
    assert again.username == "tester2"
    assert await db.count_users() == 1
    details = await db.get_user_details(500)
    assert details is not None
    assert details[1] == 0 and details[2] == 0


@pytest.mark.asyncio
async def test_application_duplicate_and_status(db: Database) -> None:
    fingerprint = make_fingerprint("Иван", "@ivan", "+79990000000", "вопрос")
    application = await db.create_application(
        user_id=500,
        username="tester",
        name="Иван",
        contact="@ivan",
        phone="+79990000000",
        comment="вопрос",
        kind="founder",
        subject="Учредительное участие",
        fingerprint=fingerprint,
    )
    assert application.id > 0
    duplicate = await db.find_recent_duplicate(500, "founder", fingerprint, 10)
    assert duplicate is not None and duplicate.id == application.id
    assert await db.find_recent_duplicate(500, "charity", fingerprint, 10) is None
    assert await db.update_application_status(application.id, "processed") is True
    assert await db.update_application_status(application.id, "bogus") is False
    assert await db.count_applications("processed") == 1
    exported = await db.all_applications()
    assert exported[0].status == "processed"


@pytest.mark.asyncio
async def test_event_registration_is_unique(db: Database) -> None:
    events = await db.list_events(limit=1)
    event = events[0]
    registration = await db.create_registration(
        event_id=event.id,
        user_id=700,
        username="guest",
        name="Гость",
        contact="@guest",
    )
    assert registration is not None
    assert await db.has_registration(event.id, 700) is True
    duplicate = await db.create_registration(
        event_id=event.id,
        user_id=700,
        username="guest",
        name="Гость",
        contact="@guest",
    )
    assert duplicate is None
    assert await db.count_registrations(event.id) == 1
    assert len(list(await db.list_registrations(event.id))) == 1


@pytest.mark.asyncio
async def test_media_lifecycle(db: Database) -> None:
    asset = await db.add_media("gallery", "media/uploads/test.jpg", "Тест")
    assert await db.count_media("gallery") == 1
    assert (await db.list_media("gallery"))[0].id == asset.id
    assert await db.get_media(asset.id) is not None
    assert await db.delete_media(asset.id) is not None
    assert await db.count_media("gallery") == 0


@pytest.mark.asyncio
async def test_stats_have_expected_keys(db: Database) -> None:
    stats = await db.get_stats()
    for key in (
        "users",
        "applications",
        "applications_new",
        "events",
        "events_upcoming",
        "registrations",
        "media",
    ):
        assert key in stats
    assert stats["events_upcoming"] == 5


@pytest.mark.asyncio
async def test_manual_event_creation_and_toggle(db: Database) -> None:
    event = await db.create_event(
        title="Тестовое событие",
        category="Нетворкинг",
        description="Описание тестового события",
        event_date=datetime.utcnow() + timedelta(days=30),
        location="Москва",
        photo_path=None,
    )
    assert event.id > 0
    assert await db.set_event_active(event.id, False) is True
    assert await db.count_upcoming_events() == 5
    events = await db.all_events_admin()
    assert len(events) == 6
    assert await db.delete_event(event.id) is not None
    assert await db.get_event(event.id) is None


@pytest.mark.asyncio
async def test_settings_roundtrip(db: Database) -> None:
    await db.set_setting("channel_url", "https://t.me/example")
    assert await db.get_setting("channel_url") == "https://t.me/example"
    values = await db.get_settings(("channel_url", "channel_id"))
    assert values["channel_url"] == "https://t.me/example"
    assert values["channel_id"] == ""
