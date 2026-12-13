"""Event management: catalogue, creation wizard, registrations."""

from __future__ import annotations

import logging
from pathlib import Path

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from admin.common import cancel_kb, skip_kb
from admin.states import EventStates
from content import EVENT_CATEGORIES
from database import ClubEvent, Database
from keyboards.admin import (
    event_admin_detail_kb,
    event_admin_back_kb,
    event_delete_confirm_kb,
    events_admin_kb,
)
from services.media import (
    delete_uploaded_file,
    exceeds_upload_limit,
    media_relative_path,
    new_upload_path,
    resolve_photo,
)
from services.ui import answer_callback, replace_with_photo, replace_with_text
from services.validation import (
    ValidationError,
    clean_content_text,
    esc,
    format_datetime,
    normalize_spaces,
    parse_event_datetime,
)

logger = logging.getLogger(__name__)
router = Router(name="admin_events")

PAGE_SIZE = 6


def _category_kb() -> InlineKeyboardMarkup:
    rows = [
        [
            InlineKeyboardButton(
                text=category, callback_data=f"admin:event:newcat:{index}"
            )
        ]
        for index, category in enumerate(EVENT_CATEGORIES)
    ]
    rows.append([InlineKeyboardButton(text="❌ Отмена", callback_data="admin:cancel")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _validate_short(value: str, label: str, min_len: int = 3, max_len: int = 120) -> str:
    value = normalize_spaces(value)
    if len(value) < min_len:
        raise ValidationError(f"{label}: слишком короткое значение (минимум {min_len} символа).")
    if len(value) > max_len:
        raise ValidationError(f"{label}: максимум {max_len} символов.")
    return value


def _event_text(event: ClubEvent, registrations: int, timezone: str) -> str:
    status = "🟢 в анонсах" if event.is_active else "⚪️ скрыто"
    return (
        f"<b>🎉 {esc(event.title)}</b>\n\n"
        f"<b>Статус:</b> {status}\n"
        f"<b>Формат:</b> {esc(event.category)}\n"
        f"<b>Когда:</b> {format_datetime(event.event_date, timezone)}\n"
        f"<b>Где:</b> {esc(event.location)}\n"
        f"<b>Регистраций:</b> {registrations}\n\n"
        f"{event.description}"
    )


async def _show_list(callback: CallbackQuery, db: Database, page: int) -> None:
    rows = list(await db.all_events_admin())
    pages = max(1, (len(rows) + PAGE_SIZE - 1) // PAGE_SIZE)
    page = max(0, min(page, pages - 1))
    chunk = rows[page * PAGE_SIZE : page * PAGE_SIZE + PAGE_SIZE]
    total_regs = sum(count for _, count in rows)
    text = (
        "<b>🎉 Мероприятия клуба</b>\n\n"
        f"Всего событий: <b>{len(rows)}</b> · регистраций: {total_regs}\n"
        f"Страница: {page + 1} из {pages}\n\n"
        "Выберите мероприятие, чтобы посмотреть регистрации, скрыть его "
        "из анонсов или удалить."
    )
    if not rows:
        text += (
            "\n\n<i>Мероприятий пока нет. Нажмите «Создать мероприятие», "
            "чтобы добавить первое событие.</i>"
        )
    await replace_with_text(callback, text, events_admin_kb(chunk, page, pages))


@router.callback_query(F.data.startswith("admin:events:list:"))
async def events_list(callback: CallbackQuery, state: FSMContext, db: Database) -> None:
    await answer_callback(callback)
    await state.clear()
    try:
        page = int((callback.data or "").split(":")[3])
    except (IndexError, ValueError):
        page = 0
    await _show_list(callback, db, page)


@router.callback_query(F.data.startswith("admin:event:view:"))
async def event_view(callback: CallbackQuery, state: FSMContext, db: Database, settings) -> None:
    await answer_callback(callback)
    await state.clear()
    try:
        event_id = int((callback.data or "").split(":")[3])
    except (IndexError, ValueError):
        await callback.answer("Мероприятие не найдено", show_alert=True)
        return
    event = await db.get_event(event_id)
    if event is None:
        await callback.answer("Мероприятие не найдено", show_alert=True)
        return
    count = await db.count_registrations(event.id)
    await replace_with_photo(
        callback,
        resolve_photo(settings, event.photo_path or "media/community-1.jpg"),
        _event_text(event, count, settings.timezone),
        event_admin_detail_kb(event),
    )


@router.callback_query(F.data.startswith("admin:event:toggle:"))
async def event_toggle(callback: CallbackQuery, state: FSMContext, db: Database, settings) -> None:
    try:
        event_id = int((callback.data or "").split(":")[3])
    except (IndexError, ValueError):
        await callback.answer("Мероприятие не найдено", show_alert=True)
        return
    event = await db.get_event(event_id)
    if event is None:
        await callback.answer("Мероприятие не найдено", show_alert=True)
        return
    active = not event.is_active
    await db.set_event_active(event_id, active)
    await answer_callback(callback, "Мероприятие в анонсах" if active else "Мероприятие скрыто")
    event = await db.get_event(event_id)
    if event is None:
        return
    count = await db.count_registrations(event.id)
    await replace_with_photo(
        callback,
        resolve_photo(settings, event.photo_path or "media/community-1.jpg"),
        _event_text(event, count, settings.timezone),
        event_admin_detail_kb(event),
    )


@router.callback_query(F.data.startswith("admin:event:regs:"))
async def event_registrations(
    callback: CallbackQuery, state: FSMContext, db: Database, settings
) -> None:
    await answer_callback(callback)
    await state.clear()
    try:
        event_id = int((callback.data or "").split(":")[3])
    except (IndexError, ValueError):
        await callback.answer("Мероприятие не найдено", show_alert=True)
        return
    event = await db.get_event(event_id)
    if event is None:
        await callback.answer("Мероприятие не найдено", show_alert=True)
        return
    registrations = list(await db.list_registrations(event.id))
    lines = [
        f"<b>🎟 {esc(event.title)}</b>\n",
        f"<b>Когда:</b> {format_datetime(event.event_date, settings.timezone)}",
        f"<b>Всего регистраций:</b> {len(registrations)}\n",
    ]
    if not registrations:
        lines.append("<i>Регистраций пока нет.</i>")
    else:
        for index, registration in enumerate(registrations[:40], start=1):
            username = f" · @{esc(registration.username)}" if registration.username else ""
            lines.append(
                f"{index}. <b>{esc(registration.name)}</b> — {esc(registration.contact)}"
                f"{username}\n"
                f"   <i>{format_datetime(registration.created_at, settings.timezone)}</i>"
            )
        if len(registrations) > 40:
            lines.append(
                f"\n<i>…и ещё {len(registrations) - 40}. Полный список доступен в CSV-выгрузке заявок.</i>"
            )
    await replace_with_text(
        callback,
        "\n".join(lines),
        InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="◀️ К мероприятию",
                        callback_data=f"admin:event:view:{event.id}",
                    ),
                    InlineKeyboardButton(
                        text="🎉 Все мероприятия", callback_data="admin:events:list:0"
                    ),
                ]
            ]
        ),
    )


@router.callback_query(F.data.startswith("admin:event:del:"))
async def event_delete_request(
    callback: CallbackQuery, state: FSMContext, db: Database, settings
) -> None:
    await answer_callback(callback)
    await state.clear()
    try:
        event_id = int((callback.data or "").split(":")[3])
    except (IndexError, ValueError):
        await callback.answer("Мероприятие не найдено", show_alert=True)
        return
    event = await db.get_event(event_id)
    if event is None:
        await callback.answer("Мероприятие не найдено", show_alert=True)
        return
    count = await db.count_registrations(event.id)
    await replace_with_text(
        callback,
        "<b>🗑 Удалить мероприятие?</b>\n\n"
        f"<b>{esc(event.title)}</b>\n"
        f"<b>Дата:</b> {format_datetime(event.event_date, settings.timezone)}\n"
        f"<b>Регистраций:</b> {count}\n\n"
        "<i>Вместе с мероприятием удалятся все регистрации. Действие нельзя отменить.</i>",
        event_delete_confirm_kb(event_id),
    )


@router.callback_query(F.data.startswith("admin:event:delok:"))
async def event_delete_confirm(
    callback: CallbackQuery, state: FSMContext, db: Database, settings
) -> None:
    await answer_callback(callback)
    await state.clear()
    try:
        event_id = int((callback.data or "").split(":")[3])
    except (IndexError, ValueError):
        await callback.answer("Мероприятие не найдено", show_alert=True)
        return
    event = await db.delete_event(event_id)
    if event is None:
        await callback.answer("Мероприятие уже удалено", show_alert=True)
        return
    if event.photo_path:
        delete_uploaded_file(settings, event.photo_path)
    await _show_list(callback, db, 0)


@router.callback_query(F.data == "admin:events:add")
async def event_create_start(callback: CallbackQuery, state: FSMContext) -> None:
    await answer_callback(callback)
    await state.clear()
    await state.set_state(EventStates.title)
    await replace_with_text(
        callback,
        "<b>➕ Новое мероприятие · шаг 1 из 6</b>\n\n"
        "Введите название мероприятия.\n"
        "<i>Например: «Деловой завтрак МСити».</i>",
        cancel_kb(),
    )


@router.message(EventStates.title)
async def event_title(message: Message, state: FSMContext) -> None:
    try:
        title = _validate_short(message.text or "", "Название", 3, 120)
    except ValidationError as exc:
        await message.answer(f"⚠️ {exc}", reply_markup=cancel_kb())
        return
    await state.update_data(title=title)
    await state.set_state(EventStates.category)
    await message.answer(
        "<b>Шаг 2 из 6</b>\n\nВыберите формат мероприятия:",
        reply_markup=_category_kb(),
    )


@router.callback_query(F.data.startswith("admin:event:newcat:"))
async def event_category(callback: CallbackQuery, state: FSMContext) -> None:
    if await state.get_state() != EventStates.category.state:
        await callback.answer("Шаг уже неактуален", show_alert=True)
        return
    try:
        index = int((callback.data or "").split(":")[3])
        category = EVENT_CATEGORIES[index]
    except (IndexError, ValueError):
        await callback.answer("Формат не найден", show_alert=True)
        return
    await answer_callback(callback)
    await state.update_data(category=category)
    await state.set_state(EventStates.date)
    await replace_with_text(
        callback,
        "<b>Шаг 3 из 6</b>\n\n"
        "Укажите дату и время мероприятия в формате "
        "<code>ДД.ММ.ГГГГ ЧЧ:ММ</code>.\n"
        "<i>Например: 25.12.2026 19:00</i>",
        cancel_kb(),
    )


@router.message(EventStates.date)
async def event_date(message: Message, state: FSMContext, settings) -> None:
    try:
        event_date = parse_event_datetime(message.text or "", settings.timezone)
    except ValidationError as exc:
        await message.answer(f"⚠️ {exc}", reply_markup=cancel_kb())
        return
    await state.update_data(event_date=event_date)
    await state.set_state(EventStates.location)
    await message.answer(
        "<b>Шаг 4 из 6</b>\n\nГде пройдёт мероприятие?",
        reply_markup=cancel_kb(),
    )


@router.message(EventStates.location)
async def event_location(message: Message, state: FSMContext) -> None:
    try:
        location = _validate_short(message.text or "", "Место", 3, 160)
    except ValidationError as exc:
        await message.answer(f"⚠️ {exc}", reply_markup=cancel_kb())
        return
    await state.update_data(location=location)
    await state.set_state(EventStates.description)
    await message.answer(
        "<b>Шаг 5 из 6</b>\n\n"
        "Отправьте описание мероприятия. Можно использовать форматирование Telegram.",
        reply_markup=cancel_kb(),
    )


@router.message(EventStates.description)
async def event_description(message: Message, state: FSMContext) -> None:
    try:
        description = clean_content_text(message.html_text or message.text or "", max_len=2000)
    except ValidationError as exc:
        await message.answer(f"⚠️ {exc}", reply_markup=cancel_kb())
        return
    await state.update_data(description=description)
    await state.set_state(EventStates.photo)
    await message.answer(
        "<b>Шаг 6 из 6</b>\n\n"
        "Отправьте обложку мероприятия или нажмите «Пропустить».",
        reply_markup=skip_kb("admin:event:newphoto:skip"),
    )


@router.message(EventStates.photo)
async def event_photo(message: Message, state: FSMContext, db: Database, settings) -> None:
    if not message.photo and not (
        message.document and (message.document.mime_type or "").startswith("image/")
    ):
        await message.answer(
            "⚠️ Отправьте фотографию или нажмите «Пропустить».",
            reply_markup=skip_kb("admin:event:newphoto:skip"),
        )
        return
    extension = ".jpg"
    file_id = ""
    file_size: int | None = None
    if message.photo:
        file_id = message.photo[-1].file_id
        file_size = message.photo[-1].file_size
    elif message.document:
        file_id = message.document.file_id
        file_size = message.document.file_size
        suffix = Path(message.document.file_name or "").suffix.lower()
        if suffix in {".jpg", ".jpeg", ".png", ".webp"}:
            extension = suffix
    if exceeds_upload_limit(settings, file_size):
        await message.answer(
            f"⚠️ Файл больше {settings.max_upload_mb} МБ. "
            "Отправьте обложку меньшего размера.",
            reply_markup=skip_kb("admin:event:newphoto:skip"),
        )
        return
    destination = new_upload_path(settings, extension)
    try:
        await message.bot.download(file_id, destination=destination)
    except Exception:
        logger.exception("Could not download event cover")
        delete_uploaded_file(settings, str(destination))
        await message.answer(
            "⚠️ Не удалось загрузить обложку. Попробуйте ещё раз.",
            reply_markup=skip_kb("admin:event:newphoto:skip"),
        )
        return
    await _finish_event_creation(
        message, state, db, settings, media_relative_path(destination)
    )


@router.callback_query(F.data == "admin:event:newphoto:skip")
async def event_photo_skip(
    callback: CallbackQuery, state: FSMContext, db: Database, settings
) -> None:
    if await state.get_state() != EventStates.photo.state:
        await callback.answer("Шаг уже неактуален", show_alert=True)
        return
    await answer_callback(callback)
    await _finish_event_creation(callback, state, db, settings, None)


async def _finish_event_creation(
    source: CallbackQuery | Message,
    state: FSMContext,
    db: Database,
    settings,
    photo_path: str | None,
) -> None:
    data = await state.get_data()
    required = ("title", "category", "event_date", "location", "description")
    if any(not data.get(key) for key in required):
        await state.clear()
        text = "Сессия создания истекла. Начните заново."
        if isinstance(source, CallbackQuery):
            await replace_with_text(source, text, event_admin_back_kb())
        else:
            await source.answer(text, reply_markup=event_admin_back_kb())
        return
    event = await db.create_event(
        title=str(data["title"]),
        category=str(data["category"]),
        description=str(data["description"]),
        event_date=data["event_date"],
        location=str(data["location"]),
        photo_path=photo_path,
    )
    await state.clear()
    text = (
        "<b>✅ Мероприятие создано</b>\n\n"
        f"<b>{esc(event.title)}</b>\n"
        f"<b>Когда:</b> {format_datetime(event.event_date, settings.timezone)}\n"
        f"<b>Где:</b> {esc(event.location)}\n\n"
        "Событие уже доступно пользователям в разделе «Мероприятия»."
    )
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🎉 Открыть карточку",
                    callback_data=f"admin:event:view:{event.id}",
                )
            ],
            [
                InlineKeyboardButton(
                    text="🛠 В админ-панель", callback_data="admin:panel"
                )
            ],
        ]
    )
    if isinstance(source, CallbackQuery):
        await replace_with_text(source, text, keyboard)
    else:
        await source.answer(text, reply_markup=keyboard)
