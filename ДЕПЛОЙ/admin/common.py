"""Shared helpers for the administrator panel."""

from __future__ import annotations

from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup

from database import Database
from keyboards.admin import admin_menu_kb
from services.ui import replace_with_text


def cancel_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="❌ Отмена", callback_data="admin:cancel")]
        ]
    )


def skip_kb(callback_data: str, text: str = "⏭ Пропустить") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=text, callback_data=callback_data)],
            [InlineKeyboardButton(text="❌ Отмена", callback_data="admin:cancel")],
        ]
    )


def cancel_row() -> list[InlineKeyboardButton]:
    return [InlineKeyboardButton(text="❌ Отмена", callback_data="admin:cancel")]


async def panel_text(db: Database) -> str:
    stats = await db.get_stats()
    return (
        "<b>🛠 Админ-панель МСити</b>\n\n"
        f"👥 Пользователей: <b>{stats['users']}</b> · активных за 7 дней: {stats['users_week']}\n"
        f"📥 Заявок: <b>{stats['applications']}</b> · новых: {stats['applications_new']}\n"
        f"🎟 Мероприятий впереди: <b>{stats['events_upcoming']}</b> · "
        f"регистраций: {stats['registrations']}\n"
        f"🖼 Медиа в галерее: {stats['media']}\n\n"
        "Выберите раздел управления."
    )


async def show_panel(callback: CallbackQuery, db: Database) -> None:
    await replace_with_text(callback, await panel_text(db), admin_menu_kb())
