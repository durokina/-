"""Statistics screen for administrators."""

from __future__ import annotations

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery

from database import Database
from keyboards.admin import admin_menu_kb
from services.ui import answer_callback, replace_with_text

router = Router(name="admin_stats")


@router.callback_query(F.data == "admin:stats")
async def admin_stats(callback: CallbackQuery, state: FSMContext, db: Database) -> None:
    await answer_callback(callback)
    await state.clear()
    stats = await db.get_stats()
    text = (
        "<b>📊 Статистика клуба</b>\n\n"
        "<b>Пользователи</b>\n"
        f"• всего: <b>{stats['users']}</b>\n"
        f"• новых сегодня: {stats['users_today']}\n"
        f"• активных за 7 дней: {stats['users_week']}\n\n"
        "<b>Заявки</b>\n"
        f"• всего: <b>{stats['applications']}</b>\n"
        f"• новых: {stats['applications_new']}\n"
        f"• за сегодня: {stats['applications_today']}\n\n"
        "<b>Мероприятия</b>\n"
        f"• всего создано: {stats['events']}\n"
        f"• предстоящих: <b>{stats['events_upcoming']}</b>\n"
        f"• регистраций всего: {stats['registrations']}\n"
        f"• регистраций сегодня: {stats['registrations_today']}\n\n"
        "<b>Медиа</b>\n"
        f"• загружено в галерею: {stats['media']}\n\n"
        "<i>Данные обновляются в реальном времени из базы клуба.</i>"
    )
    await replace_with_text(callback, text, admin_menu_kb())
