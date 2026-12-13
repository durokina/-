"""Input validation and formatting tests."""

from __future__ import annotations

import pytest

from services.validation import (
    ValidationError,
    clean_comment,
    clean_contact,
    clean_content_text,
    clean_name,
    clean_phone,
    format_date_short,
    format_datetime,
    parse_event_datetime,
    telegram_link,
    validate_channel_id,
    validate_channel_url,
)


def test_name_validation() -> None:
    assert clean_name("  Иван   Петров ") == "Иван Петров"
    with pytest.raises(ValidationError):
        clean_name("Я")
    with pytest.raises(ValidationError):
        clean_name("/start")


def test_contact_and_phone_validation() -> None:
    assert clean_contact("@ivan") == "@ivan"
    with pytest.raises(ValidationError):
        clean_contact("x")
    assert clean_phone("+7 999 123-45-67") == "+7 999 123-45-67"
    with pytest.raises(ValidationError):
        clean_phone("телефон")
    with pytest.raises(ValidationError):
        clean_phone("+7 999")


def test_comment_and_content_validation() -> None:
    assert clean_comment("хочу участвовать") == "хочу участвовать"
    with pytest.raises(ValidationError):
        clean_comment("")
    assert clean_content_text("Новый текст клуба", max_len=100) == "Новый текст клуба"
    with pytest.raises(ValidationError):
        clean_content_text("коротко", max_len=100)


def test_channel_validation() -> None:
    assert validate_channel_url("https://t.me/mcity") == "https://t.me/mcity"
    with pytest.raises(ValidationError):
        validate_channel_url("mcity")
    assert validate_channel_id("-1001234567890") == "-1001234567890"
    assert validate_channel_id("mcity_channel") == "@mcity_channel"
    assert validate_channel_id("@mcity_channel") == "@mcity_channel"
    with pytest.raises(ValidationError):
        validate_channel_id("!")


def test_datetime_helpers() -> None:
    parsed = parse_event_datetime("31.12.2030 18:30")
    assert parsed.tzinfo is None
    assert format_datetime(parsed).endswith("18:30")
    assert format_date_short(parsed).startswith("31 декабря")
    with pytest.raises(ValidationError):
        parse_event_datetime("01.01.2020 10:00")
    with pytest.raises(ValidationError):
        parse_event_datetime("не дата")


def test_telegram_link() -> None:
    assert telegram_link("@ivan") == "https://t.me/ivan"
    assert telegram_link("ivan") == "https://t.me/ivan"
    assert telegram_link(None) is None
