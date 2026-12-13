"""User directory and profile cards."""

from __future__ import annotations

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery

from database import Database
from keyboards.admin import user_detail_kb, users_list_kb
from services.ui import answer_callback, replace_with_text
from services.validation import esc, format_datetime

router = Router(name="admin_users")

PAGE_SIZE = 8


@router.callback_query(F.data.startswith("admin:users:list:"))
async def users_list(callback: CallbackQuery, state: FSMContext, db: Database) -> None:
    await answer_callback(callback)
    await state.clear()
    try:
        page = int((callback.data or "").split(":")[3])
    except (IndexError, ValueError):
        page = 0
    total = await db.count_users()
    pages = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)
    page = max(0, min(page, pages - 1))
    users = list(await db.list_users(page * PAGE_SIZE, PAGE_SIZE))
    text = (
        "<b>👥 Пользователи бота</b>\n\n"
        f"Всего в базе: <b>{total}</b>\n"
        f"Страница: {page + 1} из {pages}\n\n"
        "Выберите пользователя, чтобы увидеть контакты и активность."
    )
    if not users:
        text += "\n\n<i>Пользователей пока нет.</i>"
    await replace_with_text(callback, text, users_list_kb(users, page, pages))


@router.callback_query(F.data.startswith("admin:user:view:"))
async def user_view(callback: CallbackQuery, state: FSMContext, db: Database, settings) -> None:
    await answer_callback(callback)
    await state.clear()
    try:
        user_id = int((callback.data or "").split(":")[3])
    except (IndexError, ValueError):
        await callback.answer("Пользователь не найден", show_alert=True)
        return
    details = await db.get_user_details(user_id)
    if details is None:
        await callback.answer("Пользователь не найден в базе", show_alert=True)
        return
    user, applications, registrations = details
    username_line = (
        f'<a href="https://t.me/{esc(user.username)}">@{esc(user.username)}</a>'
        if user.username
        else "не указан"
    )
    full_name = " ".join(part for part in (user.first_name, user.last_name) if part)
    text = (
        f"<b>👤 Профиль пользователя</b>\n\n"
        f"<b>Имя:</b> {esc(full_name or 'без имени')}\n"
        f"<b>Telegram:</b> {username_line}\n"
        f"<b>Telegram ID:</b> <code>{user.telegram_id}</code>\n"
        f"<b>Язык:</b> {esc(user.language_code or '—')}\n"
        f"<b>Заблокировал бота:</b> {'да' if user.is_blocked else 'нет'}\n\n"
        f"<b>Заявок:</b> {applications}\n"
        f"<b>Регистраций на мероприятия:</b> {registrations}\n\n"
        f"<b>В базе с:</b> {format_datetime(user.created_at, settings.timezone)}\n"
        f"<b>Последняя активность:</b> {format_datetime(user.last_seen_at, settings.timezone)}"
    )
    await replace_with_text(callback, text, user_detail_kb(user.telegram_id))
