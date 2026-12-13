"""Outer middlewares: user synchronisation and friendly error handling."""

from __future__ import annotations

import logging

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Message, TelegramObject, Update

from database import Database

logger = logging.getLogger(__name__)


def _extract_user(update: Update):  # type: ignore[no-untyped-def]
    for attr in ("message", "edited_message", "callback_query", "inline_query"):
        value = getattr(update, attr, None)
        if value and getattr(value, "from_user", None):
            return value.from_user
    return None


class UserSyncMiddleware(BaseMiddleware):
    """Persist every user who interacts with the bot."""

    def __init__(self, db: Database) -> None:
        self.db = db

    async def __call__(self, handler, event: TelegramObject, data: dict):  # type: ignore[no-untyped-def]
        if isinstance(event, Update):
            user = _extract_user(event)
            if user is not None and not user.is_bot:
                try:
                    await self.db.upsert_user(
                        telegram_id=user.id,
                        username=user.username,
                        first_name=user.first_name,
                        last_name=user.last_name,
                        language_code=user.language_code,
                    )
                except Exception:  # pragma: no cover - never block navigation
                    logger.exception("Failed to save user %s", user.id)
        return await handler(event, data)


class ErrorLoggingMiddleware(BaseMiddleware):
    """Log any unhandled exception and keep the bot alive."""

    async def __call__(self, handler, event: TelegramObject, data: dict):  # type: ignore[no-untyped-def]
        try:
            return await handler(event, data)
        except Exception as exc:  # pragma: no cover - depends on external API
            logger.exception("Unhandled error while processing update: %s", exc)
            bot = data.get("bot")
            reply_target = None
            if isinstance(event, Update):
                if event.callback_query:
                    reply_target = event.callback_query
                elif event.message:
                    reply_target = event.message
            if reply_target is not None and bot is not None:
                try:
                    if isinstance(reply_target, CallbackQuery):
                        await reply_target.answer(
                            "Не удалось выполнить действие. Попробуйте ещё раз.", show_alert=True
                        )
                    elif isinstance(reply_target, Message):
                        await reply_target.answer(
                            "😔 Что-то пошло не так. Попробуйте ещё раз или введите /start."
                        )
                except Exception:
                    pass
            return None
