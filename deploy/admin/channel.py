"""Telegram channel configuration and access check."""

from __future__ import annotations

import logging

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from admin.common import cancel_kb
from admin.states import ChannelStates
from database import Database
from keyboards.admin import channel_edit_back_kb, channel_menu_kb
from services.ui import answer_callback, replace_with_text
from services.validation import (
    ValidationError,
    esc,
    validate_channel_id,
    validate_channel_url,
)

logger = logging.getLogger(__name__)
router = Router(name="admin_channel")


async def _channel_text(db: Database) -> str:
    values = await db.get_settings(
        ("channel_url", "channel_id", "channel_text")
    )
    url = values.get("channel_url", "")
    channel_id = values.get("channel_id", "")
    return (
        "<b>📣 Telegram-канал клуба</b>\n\n"
        f"<b>Ссылка:</b> {esc(url) if url else 'не задана'}\n"
        f"<b>ID для публикаций:</b> <code>{esc(channel_id) if channel_id else 'не задан'}</code>\n\n"
        "Чтобы бот мог публиковать новости, добавьте его администратором канала "
        "и укажите ID вида <code>-1001234567890</code> или @username.\n\n"
        "<i>Ссылка показывается пользователям в разделе «Наш Telegram-канал».</i>"
    )


async def _show_channel(callback: CallbackQuery, db: Database) -> None:
    await replace_with_text(callback, await _channel_text(db), channel_menu_kb())


@router.callback_query(F.data == "admin:channel")
async def channel_menu(callback: CallbackQuery, state: FSMContext, db: Database) -> None:
    await answer_callback(callback)
    await state.clear()
    await _show_channel(callback, db)


@router.callback_query(F.data == "admin:channel:url")
async def channel_url_start(
    callback: CallbackQuery, state: FSMContext, db: Database
) -> None:
    await answer_callback(callback)
    await state.clear()
    current = await db.get_setting("channel_url")
    await state.set_state(ChannelStates.value)
    await state.update_data(field="channel_url")
    await replace_with_text(
        callback,
        "<b>🔗 Ссылка на Telegram-канал</b>\n\n"
        f"Сейчас: {esc(current) if current else 'не задана'}\n\n"
        "Отправьте ссылку вида <code>https://t.me/mcity_club</code>.",
        cancel_kb(),
    )


@router.callback_query(F.data == "admin:channel:id")
async def channel_id_start(
    callback: CallbackQuery, state: FSMContext, db: Database
) -> None:
    await answer_callback(callback)
    await state.clear()
    current = await db.get_setting("channel_id")
    await state.set_state(ChannelStates.value)
    await state.update_data(field="channel_id")
    await replace_with_text(
        callback,
        "<b>🆔 ID канала для публикаций</b>\n\n"
        f"Сейчас: <code>{esc(current) if current else 'не задан'}</code>\n\n"
        "Отправьте @username канала или числовой ID вида "
        "<code>-1001234567890</code>.\n\n"
        "<i>Для числового ID добавьте бота администратором канала.</i>",
        cancel_kb(),
    )


@router.message(ChannelStates.value)
async def channel_value_save(
    message: Message, state: FSMContext, db: Database
) -> None:
    data = await state.get_data()
    field = str(data.get("field") or "")
    raw = (message.text or "").strip()
    try:
        if field == "channel_url":
            value = validate_channel_url(raw)
            label = "Ссылка на канал"
        elif field == "channel_id":
            value = validate_channel_id(raw)
            label = "ID канала"
        else:
            await state.clear()
            await message.answer("Не удалось определить настройку. Откройте раздел заново.")
            return
    except ValidationError as exc:
        await message.answer(f"⚠️ {exc}", reply_markup=cancel_kb())
        return
    await db.set_setting(field, value)
    await state.clear()
    await message.answer(
        f"✅ <b>{label} сохранён:</b> <code>{esc(value)}</code>",
        reply_markup=channel_edit_back_kb(),
    )


@router.callback_query(F.data == "admin:channel:test")
async def channel_test(callback: CallbackQuery, state: FSMContext, db: Database) -> None:
    await answer_callback(callback)
    await state.clear()
    channel_id = await db.get_setting("channel_id")
    if not channel_id:
        await callback.answer(
            "Сначала укажите ID канала", show_alert=True
        )
        return
    try:
        chat = await callback.bot.get_chat(channel_id)
        title = chat.title or chat.username or str(chat.id)
        username = f" · @{chat.username}" if chat.username else ""
        result = (
            "<b>✅ Доступ к каналу подтверждён</b>\n\n"
            f"<b>Название:</b> {esc(title)}{esc(username)}\n"
            f"<b>ID:</b> <code>{chat.id}</code>\n"
            f"<b>Тип:</b> {esc(str(chat.type))}\n\n"
            "Бот может публиковать новости в этот канал."
        )
    except Exception as exc:
        logger.warning("Channel access check failed for %s: %s", channel_id, exc)
        result = (
            "<b>❌ Не удалось получить доступ к каналу</b>\n\n"
            f"Проверьте ID <code>{esc(channel_id)}</code> и добавьте бота "
            "администратором канала с правом публикации сообщений."
        )
    await replace_with_text(callback, result, channel_menu_kb())
