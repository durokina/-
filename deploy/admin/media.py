"""Gallery media management: upload, list and delete photos."""

from __future__ import annotations

import logging
from pathlib import Path

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from admin.common import cancel_kb, skip_kb
from admin.states import MediaStates
from database import Database
from keyboards.admin import (
    media_delete_confirm_kb,
    media_list_kb,
    media_menu_kb,
)
from services.media import (
    ALLOWED_EXTENSIONS,
    delete_uploaded_file,
    exceeds_upload_limit,
    media_relative_path,
    new_upload_path,
)
from services.ui import answer_callback, replace_with_text
from services.validation import esc

logger = logging.getLogger(__name__)
router = Router(name="admin_media")

PAGE_SIZE = 8


async def _show_media_menu(callback: CallbackQuery, db: Database, notice: str = "") -> None:
    total = await db.count_media("gallery")
    header = f"{notice}\n\n" if notice else ""
    text = (
        f"{header}<b>🖼 Медиа и галерея</b>\n\n"
        f"Загружено фотографий: <b>{total}</b>\n\n"
        "Добавьте новое фото в галерею клуба или удалите устаревшие снимки.\n"
        "<i>Базовые имиджевые фотографии остаются в галерее всегда.</i>"
    )
    await replace_with_text(callback, text, media_menu_kb())


@router.callback_query(F.data == "admin:media")
async def media_menu(callback: CallbackQuery, state: FSMContext, db: Database) -> None:
    await answer_callback(callback)
    await state.clear()
    await _show_media_menu(callback, db)


@router.callback_query(F.data == "admin:media:add")
async def media_add_start(callback: CallbackQuery, state: FSMContext) -> None:
    await answer_callback(callback)
    await state.clear()
    await state.set_state(MediaStates.photo)
    await replace_with_text(
        callback,
        "<b>➕ Новое фото в галерею</b>\n\n"
        "Отправьте фотографию одним сообщением (JPG, PNG или WEBP).\n"
        "<i>Рекомендуемый размер — не более 20 МБ.</i>",
        cancel_kb(),
    )


@router.message(MediaStates.photo)
async def media_photo_received(
    message: Message, state: FSMContext, db: Database, settings
) -> None:
    file_id: str | None = None
    extension = ".jpg"
    file_size: int | None = None
    if message.photo:
        file_id = message.photo[-1].file_id
        file_size = message.photo[-1].file_size
    elif message.document and (message.document.mime_type or "").startswith("image/"):
        file_id = message.document.file_id
        file_size = message.document.file_size
        suffix = Path(message.document.file_name or "").suffix.lower()
        if suffix in ALLOWED_EXTENSIONS:
            extension = suffix
    if not file_id:
        await message.answer(
            "⚠️ Отправьте фотографию файлом или снимком, либо отмените действие.",
            reply_markup=cancel_kb(),
        )
        return
    if exceeds_upload_limit(settings, file_size):
        await message.answer(
            f"⚠️ Файл больше {settings.max_upload_mb} МБ. "
            "Отправьте фотографию меньшего размера.",
            reply_markup=cancel_kb(),
        )
        return

    destination = new_upload_path(settings, extension)
    try:
        await message.bot.download(file_id, destination=destination)
    except Exception:
        logger.exception("Could not download uploaded media")
        delete_uploaded_file(settings, str(destination))
        await message.answer(
            "⚠️ Не удалось загрузить файл. Попробуйте отправить фотографию ещё раз.",
            reply_markup=cancel_kb(),
        )
        return

    await state.update_data(upload_path=media_relative_path(destination))
    await state.set_state(MediaStates.caption)
    await message.answer(
        "Фото получено. Отправьте подпись к нему (до 200 символов) "
        "или нажмите «Пропустить».",
        reply_markup=skip_kb("admin:media:skipcap"),
    )


@router.message(MediaStates.caption)
async def media_caption_received(
    message: Message, state: FSMContext, db: Database
) -> None:
    caption = (message.text or message.caption or "").strip()
    if len(caption) > 200:
        await message.answer(
            "⚠️ Подпись слишком длинная. Максимум 200 символов.",
            reply_markup=skip_kb("admin:media:skipcap"),
        )
        return
    await _save_media(message, state, db, caption or None)


@router.callback_query(F.data == "admin:media:skipcap")
async def media_caption_skip(
    callback: CallbackQuery, state: FSMContext, db: Database
) -> None:
    if await state.get_state() != MediaStates.caption.state:
        await callback.answer("Шаг уже неактуален", show_alert=True)
        return
    await answer_callback(callback)
    await _save_media(callback, state, db, None)


async def _save_media(
    source: CallbackQuery | Message, state: FSMContext, db: Database, caption: str | None
) -> None:
    data = await state.get_data()
    path = str(data.get("upload_path") or "")
    if not path:
        await state.clear()
        if isinstance(source, CallbackQuery):
            await answer_callback(source, "Сессия загрузки истекла", show_alert=True)
        else:
            await source.answer("Сессия загрузки истекла. Начните заново.")
        return
    await db.add_media("gallery", path, caption)
    await state.clear()
    if isinstance(source, CallbackQuery):
        await _show_media_menu(source, db, "✅ Фото добавлено в галерею.")
    else:
        from keyboards.admin import admin_menu_kb

        await source.answer(
            "✅ Фото добавлено в галерею.",
            reply_markup=admin_menu_kb(),
        )


@router.callback_query(F.data.startswith("admin:media:list:"))
async def media_list(callback: CallbackQuery, state: FSMContext, db: Database, settings) -> None:
    await answer_callback(callback)
    await state.clear()
    try:
        page = int((callback.data or "").split(":")[3])
    except (IndexError, ValueError):
        page = 0
    total = await db.count_media("gallery")
    pages = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)
    page = max(0, min(page, pages - 1))
    assets = list(await db.list_media("gallery", page * PAGE_SIZE, PAGE_SIZE))
    text = (
        "<b>🖼 Управление фотографиями</b>\n\n"
        f"Всего загружено: <b>{total}</b>\n"
        f"Страница: {page + 1} из {pages}\n\n"
        "Нажмите на фото, чтобы удалить его из галереи."
    )
    if not assets:
        text += "\n\n<i>Загруженных фотографий пока нет.</i>"
    await replace_with_text(callback, text, media_list_kb(assets, page, pages))


@router.callback_query(F.data.startswith("admin:media:del:"))
async def media_delete_request(
    callback: CallbackQuery, state: FSMContext, db: Database
) -> None:
    await answer_callback(callback)
    await state.clear()
    try:
        media_id = int((callback.data or "").split(":")[3])
    except (IndexError, ValueError):
        await callback.answer("Фото не найдено", show_alert=True)
        return
    asset = await db.get_media(media_id)
    if asset is None:
        await callback.answer("Фото уже удалено", show_alert=True)
        return
    await replace_with_text(
        callback,
        "<b>🗑 Удалить фотографию?</b>\n\n"
        f"<b>Подпись:</b> {esc(asset.caption or 'без подписи')}\n"
        f"<b>Файл:</b> <code>{esc(Path(asset.file_path).name)}</code>",
        media_delete_confirm_kb(media_id),
    )


@router.callback_query(F.data.startswith("admin:media:delok:"))
async def media_delete_confirm(
    callback: CallbackQuery, state: FSMContext, db: Database, settings
) -> None:
    await answer_callback(callback)
    await state.clear()
    try:
        media_id = int((callback.data or "").split(":")[3])
    except (IndexError, ValueError):
        await callback.answer("Фото не найдено", show_alert=True)
        return
    asset = await db.get_media(media_id)
    if asset is None:
        await callback.answer("Фото уже удалено", show_alert=True)
        return
    await db.delete_media(media_id)
    delete_uploaded_file(settings, asset.file_path)
    await _show_media_menu(callback, db, "✅ Фотография удалена из галереи.")
