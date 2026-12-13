"""Message-screen helpers with reliable delete-and-send navigation."""

from __future__ import annotations

import logging
from typing import Any

from aiogram.types import CallbackQuery, FSInputFile, InlineKeyboardMarkup, Message

from services.validation import short_caption

logger = logging.getLogger(__name__)


async def safe_delete(message: Message | None) -> None:
    if message is None:
        return
    try:
        await message.delete()
    except Exception:
        pass


async def answer_callback(callback: CallbackQuery, text: str | None = None, show_alert: bool = False) -> None:
    try:
        await callback.answer(text=text, show_alert=show_alert)
    except Exception:
        pass


async def replace_with_text(
    callback: CallbackQuery,
    text: str,
    reply_markup: InlineKeyboardMarkup | None = None,
    *,
    disable_web_page_preview: bool = True,
) -> Message:
    await safe_delete(callback.message)
    chat_id = callback.message.chat.id if callback.message else callback.from_user.id
    return await callback.bot.send_message(
        chat_id=chat_id,
        text=text,
        reply_markup=reply_markup,
        disable_web_page_preview=disable_web_page_preview,
    )


async def replace_with_photo(
    callback: CallbackQuery,
    photo: FSInputFile | str | None,
    caption: str,
    reply_markup: InlineKeyboardMarkup | None = None,
) -> Message:
    await safe_delete(callback.message)
    chat_id = callback.message.chat.id if callback.message else callback.from_user.id
    if photo is not None:
        try:
            return await callback.bot.send_photo(
                chat_id=chat_id,
                photo=photo,
                caption=short_caption(caption, 1024),
                reply_markup=reply_markup,
            )
        except Exception:
            logger.exception("Could not send photo card; falling back to text")
    return await callback.bot.send_message(
        chat_id=chat_id,
        text=short_caption(caption, 4096),
        reply_markup=reply_markup,
        disable_web_page_preview=True,
    )


async def send_text_screen(
    message: Message,
    text: str,
    reply_markup: InlineKeyboardMarkup | None = None,
) -> Message:
    return await message.answer(
        text=text, reply_markup=reply_markup, disable_web_page_preview=True
    )


async def send_photo_screen(
    message: Message,
    photo: FSInputFile | str | None,
    caption: str,
    reply_markup: InlineKeyboardMarkup | None = None,
) -> Message:
    if photo is not None:
        try:
            return await message.answer_photo(
                photo=photo,
                caption=short_caption(caption, 1024),
                reply_markup=reply_markup,
            )
        except Exception:
            logger.exception("Could not send photo screen; falling back to text")
    return await message.answer(
        text=short_caption(caption, 4096),
        reply_markup=reply_markup,
        disable_web_page_preview=True,
    )


async def edit_text_if_possible(message: Message | None, text: str, reply_markup: Any = None) -> Message | None:
    """Optional in-place edit used for progress indicators."""
    if message is None:
        return None
    try:
        await message.edit_text(text=text, reply_markup=reply_markup, disable_web_page_preview=True)
        return message
    except Exception:
        return None
