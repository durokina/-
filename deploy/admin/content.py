"""Editing of club texts and informational blocks."""

from __future__ import annotations

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from admin.common import cancel_kb
from admin.states import ContentStates
from content import CONTENT_EDIT_FIELDS
from database import Database
from keyboards.admin import content_kb
from services.ui import answer_callback, replace_with_text
from services.validation import ValidationError, clean_content_text, esc

router = Router(name="admin_content")


@router.callback_query(F.data == "admin:content")
async def content_menu(
    callback: CallbackQuery, state: FSMContext, *, notice: str = ""
) -> None:
    await answer_callback(callback)
    await state.clear()
    header = f"{notice}\n\n" if notice else ""
    text = (
        f"{header}<b>📝 Управление контентом</b>\n\n"
        "Здесь можно обновить тексты разделов клуба. Изменения сразу видны "
        "пользователям бота.\n\n"
        "Выберите поле для редактирования."
    )
    await replace_with_text(callback, text, content_kb())


@router.callback_query(F.data.startswith("admin:content:edit:"))
async def content_edit_start(
    callback: CallbackQuery, state: FSMContext, db: Database
) -> None:
    key = (callback.data or "").split(":", 3)[3]
    if key not in CONTENT_EDIT_FIELDS:
        await callback.answer("Поле не найдено", show_alert=True)
        return
    await answer_callback(callback)
    await state.clear()
    await state.set_state(ContentStates.value)
    await state.update_data(field=key)
    current = await db.get_setting(key)
    preview = current[:900] + ("…" if len(current) > 900 else "")
    await replace_with_text(
        callback,
        f"<b>✏️ {CONTENT_EDIT_FIELDS[key]}</b>\n\n"
        f"<b>Сейчас:</b>\n<blockquote>{esc(preview or 'текст не задан')}</blockquote>\n\n"
        "Отправьте новый текст одним сообщением.\n"
        "<i>Можно использовать форматирование Telegram: жирный, курсив, ссылки.</i>",
        cancel_kb(),
    )


@router.message(ContentStates.value)
async def content_edit_save(message: Message, state: FSMContext, db: Database) -> None:
    data = await state.get_data()
    key = str(data.get("field") or "")
    if key not in CONTENT_EDIT_FIELDS:
        await state.clear()
        await message.answer("Не удалось определить поле. Откройте раздел заново.")
        return
    text = message.html_text or message.text or ""
    try:
        value = clean_content_text(text, max_len=3000)
    except ValidationError as exc:
        await message.answer(f"⚠️ {exc}", reply_markup=cancel_kb())
        return
    await db.set_setting(key, value)
    await state.clear()
    from keyboards.admin import admin_menu_kb

    await message.answer(
        f"✅ <b>Сохранено:</b> {CONTENT_EDIT_FIELDS[key]}\n\n"
        "Новый текст уже отображается в соответствующем разделе.",
        reply_markup=admin_menu_kb(),
    )
