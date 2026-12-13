"""News publishing to the channel and subscriber broadcasts."""

from __future__ import annotations

import asyncio
import logging

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from admin.common import cancel_kb
from admin.states import NewsStates
from database import Database
from keyboards.admin import admin_menu_kb, news_audience_kb, news_preview_kb
from services.broadcast import Post, broadcast_post, publish_to_channel
from services.ui import (
    answer_callback,
    edit_text_if_possible,
    replace_with_text,
)
from services.validation import esc

logger = logging.getLogger(__name__)
router = Router(name="admin_news")

AUDIENCE_LABELS = {
    "channel": "только в канал",
    "users": "только пользователям",
    "both": "в канал и пользователям",
}
_broadcast_running = False


@router.callback_query(F.data == "admin:news")
async def news_menu(callback: CallbackQuery, state: FSMContext, db: Database) -> None:
    await answer_callback(callback)
    await state.clear()
    channel_id = await db.get_setting("channel_id")
    channel_status = (
        f"<code>{esc(channel_id)}</code>" if channel_id else "не настроен"
    )
    text = (
        "<b>📢 Новость и рассылка</b>\n\n"
        f"<b>Канал:</b> {channel_status}\n\n"
        "Выберите аудиторию публикации.\n\n"
        "<i>Рассылка возможна только пользователям, которые запускали бота. "
        "Это требование Telegram.</i>"
    )
    await replace_with_text(callback, text, news_audience_kb())


@router.callback_query(
    F.data.in_({"admin:news:channel", "admin:news:users", "admin:news:both"})
)
async def news_audience(callback: CallbackQuery, state: FSMContext) -> None:
    audience = (callback.data or "").split(":")[2]
    await answer_callback(callback)
    await state.clear()
    await state.set_state(NewsStates.content)
    await state.update_data(audience=audience)
    await replace_with_text(
        callback,
        f"<b>📢 Новость · {AUDIENCE_LABELS[audience]}</b>\n\n"
        "Отправьте текст новости или фотографию/видео с подписью.\n\n"
        "• текст — до 3900 символов;\n"
        "• подпись к медиа — до 1000 символов.\n\n"
        "<i>Можно использовать форматирование Telegram.</i>",
        cancel_kb(),
    )


@router.message(NewsStates.content)
async def news_content(message: Message, state: FSMContext) -> None:
    text = (message.html_text or "").strip()
    kind = "text"
    file_id: str | None = None
    if message.photo:
        kind = "photo"
        file_id = message.photo[-1].file_id
        limit = 1000
    elif message.video:
        kind = "video"
        file_id = message.video.file_id
        limit = 1000
    else:
        limit = 3900
    if kind == "text" and not text:
        await message.answer(
            "⚠️ Отправьте текст новости или медиа с подписью.",
            reply_markup=cancel_kb(),
        )
        return
    if len(text) > limit:
        await message.answer(
            f"⚠️ Слишком длинное сообщение. Максимум {limit} символов для этого формата.",
            reply_markup=cancel_kb(),
        )
        return
    await state.update_data(kind=kind, file_id=file_id, text=text)
    post = Post(kind=kind, text=text, file_id=file_id)
    try:
        # The preview is exactly what recipients will see, with the controls attached.
        await _send_preview(message, post)
    except Exception:
        logger.exception("Could not send news preview")
        await message.answer(
            "⚠️ Не удалось показать предпросмотр. Попробуйте отправить новость ещё раз.",
            reply_markup=cancel_kb(),
        )


async def _send_preview(message: Message, post: Post) -> None:
    from services.broadcast import send_post

    await send_post(
        message.bot,
        message.chat.id,
        post,
        reply_markup=news_preview_kb(),
    )


@router.callback_query(F.data == "admin:news:cancel")
async def news_cancel(callback: CallbackQuery, state: FSMContext, db: Database) -> None:
    await answer_callback(callback, "Публикация отменена")
    await state.clear()
    await replace_with_text(
        callback,
        "<b>📢 Публикация отменена</b>\n\nЧерновик удалён, сообщение не отправлено.",
        admin_menu_kb(),
    )


@router.callback_query(F.data == "admin:news:publish")
async def news_publish(
    callback: CallbackQuery, state: FSMContext, db: Database, settings
) -> None:
    global _broadcast_running
    if _broadcast_running:
        await callback.answer("Рассылка уже выполняется", show_alert=True)
        return
    data = await state.get_data()
    audience = str(data.get("audience") or "users")
    text = str(data.get("text") or "")
    kind = str(data.get("kind") or "text")
    file_id = data.get("file_id")
    if not text and not file_id:
        await callback.answer("Черновик пуст", show_alert=True)
        return

    channel_id = await db.get_setting("channel_id")
    if audience in {"channel", "both"} and not channel_id:
        await callback.answer(
            "Сначала настройте ID канала в разделе «Канал»", show_alert=True
        )
        return

    post = Post(kind=kind, text=text, file_id=file_id)
    await state.clear()
    await answer_callback(callback, "Публикация запущена")

    channel_result = "—"
    if audience in {"channel", "both"}:
        ok = await publish_to_channel(callback.bot, channel_id, post)
        if not ok:
            await replace_with_text(
                callback,
                "<b>❌ Не удалось опубликовать в канал</b>\n\n"
                "Проверьте, что бот добавлен администратором канала и ID указан верно. "
                "Пользователям сообщение не отправлялось.",
                admin_menu_kb(),
            )
            return
        channel_result = "опубликовано ✅"

    if audience == "channel":
        await replace_with_text(
            callback,
            "<b>✅ Новость опубликована в канал</b>\n\n"
            "Пользователям рассылка не отправлялась.",
            admin_menu_kb(),
        )
        return

    user_ids = await db.all_user_ids()
    if not user_ids:
        await replace_with_text(
            callback,
            "<b>⚠️ Нет получателей</b>\n\n"
            "Пока ни один пользователь не запускал бота, рассылать сообщение некому.",
            admin_menu_kb(),
        )
        return

    _broadcast_running = True
    asyncio.create_task(
        _run_broadcast(
            bot=callback.bot,
            db=db,
            chat_id=callback.from_user.id,
            user_ids=user_ids,
            post=post,
            delay=settings.broadcast_delay,
            channel_result=channel_result,
        )
    )
    await replace_with_text(
        callback,
        "<b>📤 Рассылка запущена</b>\n\n"
        f"Получателей: <b>{len(user_ids)}</b>.\n"
        "Прогресс будет обновляться в отдельном сообщении.",
        admin_menu_kb(),
    )


async def _run_broadcast(
    *,
    bot,
    db: Database,
    chat_id: int,
    user_ids: list[int],
    post: Post,
    delay: float,
    channel_result: str,
) -> None:
    global _broadcast_running
    total = len(user_ids)
    progress_message = None
    try:
        progress_message = await bot.send_message(
            chat_id,
            f"📤 <b>Рассылка выполняется</b>\n\n0 / {total} получателей…",
        )

        async def progress(done: int, count: int, result) -> None:
            await edit_text_if_possible(
                progress_message,
                f"📤 <b>Рассылка выполняется</b>\n\n"
                f"Обработано: {done} / {count}\n"
                f"Доставлено: {result.sent} · ошибок: {result.failed}",
            )

        result = await broadcast_post(
            bot, db, user_ids, post, delay=delay, progress=progress
        )
        await edit_text_if_possible(
            progress_message,
            "<b>✅ Рассылка завершена</b>\n\n"
            f"<b>Канал:</b> {channel_result}\n"
            f"<b>Получателей:</b> {total}\n"
            f"<b>Доставлено:</b> {result.sent}\n"
            f"<b>Ошибок:</b> {result.failed}\n"
            f"<b>Заблокировали бота:</b> {result.blocked}",
            admin_menu_kb(),
        )
    except Exception:
        logger.exception("Broadcast task failed")
        if progress_message is not None:
            await edit_text_if_possible(
                progress_message,
                "❌ <b>Рассылка прервана ошибкой.</b> Подробности в логах.",
                admin_menu_kb(),
            )
    finally:
        _broadcast_running = False
