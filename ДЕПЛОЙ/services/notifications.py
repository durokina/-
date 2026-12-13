"""Admin notifications and publishing helpers."""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime

from aiogram import Bot
from aiogram.exceptions import TelegramForbiddenError, TelegramRetryAfter
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from content import APPLICATION_KIND_LABELS
from database import Application, ClubEvent, EventRegistration
from services.validation import esc, format_datetime, telegram_link

logger = logging.getLogger(__name__)


async def notify_admins(
    bot: Bot,
    admin_ids: tuple[int, ...],
    text: str,
    reply_markup: InlineKeyboardMarkup | None = None,
) -> int:
    delivered = 0
    for admin_id in admin_ids:
        try:
            await bot.send_message(
                admin_id,
                text,
                reply_markup=reply_markup,
                disable_web_page_preview=True,
            )
            delivered += 1
        except TelegramForbiddenError:
            logger.warning("Admin %s has blocked the bot", admin_id)
        except TelegramRetryAfter as exc:
            await asyncio.sleep(exc.retry_after)
            try:
                await bot.send_message(admin_id, text, reply_markup=reply_markup)
                delivered += 1
            except Exception:
                logger.exception("Retry to admin %s failed", admin_id)
        except Exception:
            logger.exception("Could not notify admin %s", admin_id)
    return delivered


async def notify_new_application(
    bot: Bot,
    admin_ids: tuple[int, ...],
    application: Application,
    timezone: str,
) -> None:
    link = telegram_link(application.username)
    contact_label = esc(application.contact)
    if link:
        contact_label = f'<a href="{link}">{contact_label}</a>'
    text = (
        "<b>📥 Новая заявка</b>\n\n"
        f"<b>№{application.id}</b> · {esc(APPLICATION_KIND_LABELS.get(application.kind, application.kind))}\n"
        f"<b>Имя:</b> {esc(application.name)}\n"
        f"<b>Контакт:</b> {contact_label}\n"
        f"<b>Телефон:</b> {esc(application.phone or 'не указан')}\n"
        f"<b>Комментарий:</b> {esc(application.comment or '—')}\n"
        f"<b>Пользователь:</b> <code>{application.user_id}</code>"
        f"{' · @' + esc(application.username) if application.username else ''}\n"
        f"<b>Дата:</b> {format_datetime(application.created_at, timezone)}"
    )
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Открыть заявку", callback_data=f"admin:app:view:{application.id}"
                )
            ]
        ]
    )
    await notify_admins(bot, admin_ids, text, keyboard)


async def notify_new_registration(
    bot: Bot,
    admin_ids: tuple[int, ...],
    event: ClubEvent,
    registration: EventRegistration,
    timezone: str,
) -> None:
    link = telegram_link(registration.username)
    contact_label = esc(registration.contact)
    if link:
        contact_label = f'<a href="{link}">{contact_label}</a>'
    text = (
        "<b>🎟 Новая регистрация на мероприятие</b>\n\n"
        f"<b>Мероприятие:</b> {esc(event.title)}\n"
        f"<b>Дата:</b> {format_datetime(event.event_date, timezone)}\n\n"
        f"<b>Имя:</b> {esc(registration.name)}\n"
        f"<b>Контакт:</b> {contact_label}\n"
        f"<b>Пользователь:</b> <code>{registration.user_id}</code>"
        f"{' · @' + esc(registration.username) if registration.username else ''}"
    )
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Регистрации мероприятия",
                    callback_data=f"admin:event:view:{event.id}",
                )
            ]
        ]
    )
    await notify_admins(bot, admin_ids, text, keyboard)
