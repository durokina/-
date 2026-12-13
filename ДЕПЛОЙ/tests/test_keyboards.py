"""Every inline keyboard must be valid for Telegram."""

from __future__ import annotations

from aiogram.types import InlineKeyboardMarkup

from keyboards.admin import (
    admin_menu_kb,
    apps_list_kb,
    channel_menu_kb,
    content_kb,
    event_delete_confirm_kb,
    media_menu_kb,
    news_audience_kb,
    news_preview_kb,
)
from keyboards.user import (
    about_kb,
    channel_kb,
    charity_kb,
    contacts_kb,
    event_detail_kb,
    events_list_kb,
    founder_kb,
    gallery_kb,
    infrastructure_detail_kb,
    infrastructure_kb,
    main_menu_kb,
    opportunity_kb,
    opportunities_kb,
)


def _check(markup: InlineKeyboardMarkup) -> None:
    assert markup.inline_keyboard, "keyboard must not be empty"
    for row in markup.inline_keyboard:
        assert row, "row must not be empty"
        for button in row:
            assert button.text.strip(), "button text must not be empty"
            assert len(button.text) <= 64, f"too long button text: {button.text}"
            if button.callback_data is not None:
                assert len(button.callback_data.encode("utf-8")) <= 64, button.callback_data
            else:
                assert button.url is not None, "button needs callback_data or url"


def test_user_keyboards() -> None:
    for markup in (
        main_menu_kb(),
        main_menu_kb(True),
        about_kb(),
        opportunities_kb(),
        opportunity_kb("tverskaya"),
        founder_kb(),
        infrastructure_kb(),
        infrastructure_detail_kb("bar"),
        charity_kb(),
        gallery_kb(0, 15),
        contacts_kb("", ""),
        contacts_kb("@mcity", "https://example.com"),
        channel_kb(""),
        channel_kb("https://t.me/mcity"),
        event_detail_kb(1, False),
        event_detail_kb(1, True),
    ):
        _check(markup)


def test_events_list_keyboard() -> None:
    class Event:
        def __init__(self, event_id: int, title: str):
            from datetime import datetime, timedelta

            self.id = event_id
            self.title = title
            self.event_date = datetime.utcnow() + timedelta(days=event_id)

    events = [Event(1, "Деловой завтрак"), Event(2, "Networking Evening")]
    _check(events_list_kb(events, 0, 2, 2))


def test_admin_keyboards() -> None:
    for markup in (
        admin_menu_kb(),
        content_kb(),
        channel_menu_kb(),
        media_menu_kb(),
        news_audience_kb(),
        news_preview_kb(),
        event_delete_confirm_kb(1),
    ):
        _check(markup)


def test_admin_lists_keyboards() -> None:
    class Application:
        id = 1
        status = "new"
        name = "Иван"

    class Media:
        id = 1
        caption = "Фото клуба"

    _check(apps_list_kb([Application()], "new", 0, 1))
    from keyboards.admin import media_list_kb

    _check(media_list_kb([Media()], 0, 1))
