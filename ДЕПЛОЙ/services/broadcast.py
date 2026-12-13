"""Channel publishing and compliant subscriber broadcasts."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from typing import Awaitable, Callable

from aiogram import Bot
from aiogram.enums import ParseMode
from aiogram.exceptions import (
    TelegramBadRequest,
    TelegramForbiddenError,
    TelegramRetryAfter,
)

from database import Database

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class Post:
    kind: str
    text: str = ""
    file_id: str | None = None
    parse_mode: ParseMode | None = ParseMode.HTML


@dataclass(slots=True)
class BroadcastResult:
    sent: int = 0
    failed: int = 0
    blocked: int = 0


async def send_post(
    bot: Bot,
    chat_id: int | str,
    post: Post,
    *,
    reply_markup=None,  # type: ignore[no-untyped-def]
) -> None:
    if post.kind == "photo" and post.file_id:
        await bot.send_photo(
            chat_id=chat_id,
            photo=post.file_id,
            caption=post.text[:1024] if post.text else None,
            parse_mode=post.parse_mode,
            reply_markup=reply_markup,
        )
    elif post.kind == "video" and post.file_id:
        await bot.send_video(
            chat_id=chat_id,
            video=post.file_id,
            caption=post.text[:1024] if post.text else None,
            parse_mode=post.parse_mode,
            reply_markup=reply_markup,
        )
    else:
        await bot.send_message(
            chat_id=chat_id,
            text=post.text,
            parse_mode=post.parse_mode,
            reply_markup=reply_markup,
            disable_web_page_preview=False,
        )


async def publish_to_channel(bot: Bot, channel_id: str, post: Post) -> bool:
    if not channel_id:
        return False
    try:
        await send_post(bot, channel_id, post)
        return True
    except Exception:
        logger.exception("Could not publish to channel %s", channel_id)
        return False


async def broadcast_post(
    bot: Bot,
    db: Database,
    user_ids: list[int],
    post: Post,
    delay: float = 0.06,
    progress: Callable[[int, int, BroadcastResult], Awaitable[None]] | None = None,
) -> BroadcastResult:
    """Send a post only to users who have started the bot.

    Telegram does not allow arbitrary spam: the recipient list is strictly
    limited to users stored by UserSyncMiddleware.  Rate limiting, 429 retries
    and blocked-bot tracking are handled here.
    """
    result = BroadcastResult()
    total = len(user_ids)
    for index, user_id in enumerate(user_ids, start=1):
        try:
            await send_post(bot, user_id, post)
            result.sent += 1
        except TelegramForbiddenError:
            result.blocked += 1
            result.failed += 1
            try:
                await db.mark_user_blocked(user_id, True)
            except Exception:
                logger.exception("Could not mark user %s as blocked", user_id)
        except TelegramRetryAfter as exc:
            await asyncio.sleep(exc.retry_after + 0.5)
            try:
                await send_post(bot, user_id, post)
                result.sent += 1
            except Exception:
                result.failed += 1
                logger.exception("Retry failed for user %s", user_id)
        except TelegramBadRequest:
            result.failed += 1
            logger.warning("Bad request while broadcasting to user %s", user_id)
        except Exception:
            result.failed += 1
            logger.exception("Broadcast to user %s failed", user_id)
        if progress and (index == total or index % 25 == 0):
            try:
                await progress(index, total, result)
            except Exception:
                logger.exception("Progress callback failed")
        await asyncio.sleep(delay)
    return result
