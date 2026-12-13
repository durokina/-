"""Fallback handlers: never leave a user or a button without a response."""

from __future__ import annotations

import logging

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from config import Settings
from keyboards.user import main_menu_kb
from services.ui import answer_callback, send_text_screen

logger = logging.getLogger(__name__)
router = Router(name="fallback")


def _is_admin(settings: Settings, user_id: int | None) -> bool:
    return bool(user_id and user_id in settings.admin_ids)


@router.message(F.text.startswith("/"))
async def unknown_command(
    message: Message, state: FSMContext, settings: Settings
) -> None:
    await state.clear()
    await send_text_screen(
        message,
        "🤖 <b>Неизвестная команда</b>\n\n"
        "Доступные команды: /start, /help, /contacts.\n"
        "Откройте главное меню кнопкой ниже.",
        main_menu_kb(_is_admin(settings, message.from_user.id if message.from_user else None)),
    )


@router.message()
async def unknown_message(
    message: Message, state: FSMContext, settings: Settings
) -> None:
    current = await state.get_state()
    if current:
        text = (
            "⚠️ <b>Не удалось распознать ответ</b>\n\n"
            "Проверьте формат данных или нажмите кнопку «Отмена» в сообщении с формой.\n"
            "Также можно отменить заполнение командой /cancel."
        )
    else:
        text = (
            "🤖 <b>Я рядом</b>\n\n"
            "Выберите раздел клуба в главном меню ниже — там вся информация "
            "о МСити, мероприятиях и условиях участия.\n\n"
            "Подсказка: /help открывает справку по боту."
        )
    await send_text_screen(
        message,
        text,
        main_menu_kb(
            _is_admin(settings, message.from_user.id if message.from_user else None)
        ),
    )


@router.callback_query()
async def unknown_callback(callback: CallbackQuery, settings: Settings) -> None:
    logger.info("Unhandled callback data: %s", callback.data)
    await answer_callback(
        callback,
        "Раздел уже обновлён. Откройте главное меню командой /start.",
    )
