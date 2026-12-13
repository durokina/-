"""Event catalogue, event cards and registration FSM."""

from __future__ import annotations

import logging

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message

from config import Settings
from database import Database, utc_now
from keyboards.user import event_detail_kb, events_list_kb, main_menu_kb
from services.media import resolve_photo
from services.notifications import notify_new_registration
from services.ui import (
    answer_callback,
    replace_with_photo,
    replace_with_text,
)
from services.validation import esc, format_datetime, clean_contact, clean_name

logger = logging.getLogger(__name__)
router = Router(name="events")


class RegistrationStates(StatesGroup):
    name = State()
    contact = State()
    confirm = State()


async def show_events_page(
    callback: CallbackQuery, db: Database, settings: Settings, page: int = 0
) -> None:
    page_size = 5
    total = await db.count_upcoming_events()
    pages = max(1, (total + page_size - 1) // page_size)
    page = max(0, min(page, pages - 1))
    events = list(
        await db.list_events(offset=page * page_size, limit=page_size, upcoming=True)
    )
    if total == 0:
        await replace_with_photo(
            callback,
            resolve_photo(settings, "media/community-1.jpg"),
            "<b>🎉 Мероприятия МСити</b>\n\n"
            "Новые анонсы готовятся. Следите за Telegram-каналом клуба и "
            "оставьте заявку, чтобы команда связалась с вами.",
            main_menu_kb(callback.from_user.id in settings.admin_ids),
        )
        return
    text = (
        "<b>🎉 Мероприятия МСити</b>\n\n"
        "Деловые встречи, нетворкинг, презентации проектов и закрытые события. "
        "Выберите мероприятие, чтобы узнать детали и зарегистрироваться.\n\n"
        f"<i>Доступно событий: {total}</i>"
    )
    first_event = events[0] if events else None
    photo = "media/community-1.jpg"
    if first_event is not None and first_event.photo_path:
        photo = first_event.photo_path
    await replace_with_photo(
        callback,
        resolve_photo(settings, photo),
        text,
        events_list_kb(events, page, total, page_size),
    )


@router.callback_query(F.data.startswith("event:page:"))
async def event_page(
    callback: CallbackQuery, state: FSMContext, db: Database, settings: Settings
) -> None:
    await answer_callback(callback)
    await state.clear()
    try:
        page = int((callback.data or "").split(":")[2])
    except (IndexError, ValueError):
        page = 0
    await show_events_page(callback, db, settings, page)


@router.callback_query(F.data.startswith("event:view:"))
async def event_view(
    callback: CallbackQuery, state: FSMContext, db: Database, settings: Settings
) -> None:
    await answer_callback(callback)
    await state.clear()
    try:
        event_id = int((callback.data or "").split(":")[2])
    except (IndexError, ValueError):
        await callback.answer("Мероприятие не найдено", show_alert=True)
        return
    event = await db.get_event(event_id)
    if event is None or not event.is_active or event.event_date < utc_now():
        await callback.answer("Мероприятие недоступно", show_alert=True)
        await show_events_page(callback, db, settings, 0)
        return
    registered = await db.has_registration(event.id, callback.from_user.id)
    text = (
        f"<b>🎟 {esc(event.title)}</b>\n\n"
        f"<b>Формат:</b> {esc(event.category)}\n"
        f"<b>Когда:</b> {format_datetime(event.event_date, settings.timezone)}\n"
        f"<b>Где:</b> {esc(event.location)}\n\n"
        f"{event.description}\n\n"
        + ("<i>Вы уже зарегистрированы на это мероприятие.</i>"
           if registered else
           "<i>Количество мест ограничено. Регистрация через бота.</i>")
    )
    await replace_with_photo(
        callback,
        resolve_photo(settings, event.photo_path or "media/community-1.jpg"),
        text,
        event_detail_kb(event.id, registered),
    )


@router.callback_query(F.data.startswith("event:registered:"))
async def event_registered(callback: CallbackQuery) -> None:
    await answer_callback(callback, "Вы уже зарегистрированы на это мероприятие.", show_alert=True)


@router.callback_query(F.data.startswith("event:register:"))
async def event_register_start(
    callback: CallbackQuery, state: FSMContext, db: Database, settings: Settings
) -> None:
    await answer_callback(callback)
    try:
        event_id = int((callback.data or "").split(":")[2])
    except (IndexError, ValueError):
        await callback.answer("Мероприятие не найдено", show_alert=True)
        return
    event = await db.get_event(event_id)
    if event is None or not event.is_active or event.event_date < utc_now():
        await callback.answer("Мероприятие недоступно", show_alert=True)
        return
    if await db.has_registration(event.id, callback.from_user.id):
        await callback.answer("Вы уже зарегистрированы.", show_alert=True)
        return
    await state.clear()
    await state.set_state(RegistrationStates.name)
    await state.update_data(event_id=event.id, event_title=event.title)
    await replace_with_text(
        callback,
        f"<b>🎟 Регистрация на «{esc(event.title)}»</b>\n\n"
        "Как вас зовут? Укажите имя и фамилию.",
        _registration_cancel_kb(),
    )


def _registration_cancel_kb():
    from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="❌ Отмена", callback_data="reg:cancel"
                )
            ]
        ]
    )


@router.message(RegistrationStates.name)
async def registration_name(message: Message, state: FSMContext) -> None:
    try:
        name = clean_name(message.text or "")
    except ValueError as exc:
        await message.answer(f"⚠️ {exc}", reply_markup=_registration_cancel_kb())
        return
    await state.update_data(name=name)
    await state.set_state(RegistrationStates.contact)
    await message.answer(
        "Укажите контакт для связи: Telegram (@username), телефон или e-mail.",
        reply_markup=_registration_cancel_kb(),
    )


@router.message(RegistrationStates.contact)
async def registration_contact(message: Message, state: FSMContext) -> None:
    try:
        contact = clean_contact(message.text or "")
    except ValueError as exc:
        await message.answer(f"⚠️ {exc}", reply_markup=_registration_cancel_kb())
        return
    data = await state.get_data()
    await state.update_data(contact=contact)
    await state.set_state(RegistrationStates.confirm)
    await message.answer(
        "<b>Проверьте данные регистрации</b>\n\n"
        f"<b>Мероприятие:</b> {esc(data.get('event_title'))}\n"
        f"<b>Имя:</b> {esc(data.get('name'))}\n"
        f"<b>Контакт:</b> {esc(contact)}\n\n"
        "Всё верно?",
        reply_markup=_registration_confirm_kb(),
    )


def _registration_confirm_kb():
    from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="✅ Подтвердить регистрацию", callback_data="reg:submit"
                )
            ],
            [
                InlineKeyboardButton(
                    text="✏️ Заполнить заново", callback_data="reg:restart"
                ),
                InlineKeyboardButton(
                    text="❌ Отмена", callback_data="reg:cancel"
                ),
            ],
        ]
    )


@router.callback_query(F.data == "reg:restart")
async def registration_restart(callback: CallbackQuery, state: FSMContext) -> None:
    await answer_callback(callback)
    data = await state.get_data()
    if not data.get("event_id"):
        await callback.answer("Сессия регистрации истекла.", show_alert=True)
        return
    await state.set_state(RegistrationStates.name)
    await replace_with_text(
        callback,
        "<b>🎟 Регистрация заново</b>\n\nКак вас зовут? Укажите имя и фамилию.",
        _registration_cancel_kb(),
    )


@router.callback_query(F.data == "reg:submit")
async def registration_submit(
    callback: CallbackQuery,
    state: FSMContext,
    db: Database,
    settings: Settings,
) -> None:
    await answer_callback(callback)
    data = await state.get_data()
    event_id = data.get("event_id")
    name = data.get("name")
    contact = data.get("contact")
    if not event_id or not name or not contact:
        await state.clear()
        await replace_with_text(
            callback,
            "Сессия регистрации истекла. Откройте мероприятие заново.",
            main_menu_kb(callback.from_user.id in settings.admin_ids),
        )
        return
    event = await db.get_event(int(event_id))
    if event is None or not event.is_active or event.event_date < utc_now():
        await state.clear()
        await replace_with_text(
            callback,
            "Мероприятие больше недоступно для регистрации.",
            main_menu_kb(callback.from_user.id in settings.admin_ids),
        )
        return
    registration = await db.create_registration(
        event_id=event.id,
        user_id=callback.from_user.id,
        username=callback.from_user.username,
        name=str(name),
        contact=str(contact),
    )
    if registration is None:
        await state.clear()
        await replace_with_text(
            callback,
            "✅ Вы уже зарегистрированы на это мероприятие.",
            _event_after_kb(),
        )
        return
    await state.clear()
    await replace_with_text(
        callback,
        "<b>✅ Регистрация подтверждена</b>\n\n"
        f"Вы записаны на «{esc(event.title)}».\n"
        f"<b>Когда:</b> {format_datetime(event.event_date, settings.timezone)}\n"
        f"<b>Где:</b> {esc(event.location)}\n\n"
        "Мы свяжемся с вами для подтверждения деталей. До встречи в МСити!",
        _event_after_kb(),
    )
    try:
        await notify_new_registration(
            callback.bot, settings.admin_ids, event, registration, settings.timezone
        )
    except Exception:
        logger.exception("Could not notify admins about registration %s", registration.id)


def _event_after_kb():
    from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🎉 К мероприятиям", callback_data="event:list"
                ),
                InlineKeyboardButton(
                    text="🏠 Главное меню", callback_data="nav:main"
                ),
            ]
        ]
    )


@router.callback_query(F.data == "reg:cancel")
async def registration_cancel(
    callback: CallbackQuery, state: FSMContext, settings: Settings
) -> None:
    await answer_callback(callback)
    await state.clear()
    await replace_with_text(
        callback,
        "Регистрация отменена. Вы можете выбрать другое мероприятие.",
        _event_after_kb(),
    )
