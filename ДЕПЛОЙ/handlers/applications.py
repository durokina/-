"""Application form FSM shared by founder, charity and infrastructure requests."""

from __future__ import annotations

import logging

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message

from config import Settings
from content import APPLICATION_KIND_LABELS, INFRASTRUCTURE, OPPORTUNITIES
from database import Database, make_fingerprint
from keyboards.user import (
    apply_cancel_kb,
    apply_comment_kb,
    apply_confirm_kb,
    apply_phone_kb,
    main_menu_kb,
)
from services.notifications import notify_new_application
from services.ui import answer_callback, replace_with_text
from services.validation import (
    clean_comment,
    clean_contact,
    clean_name,
    clean_phone,
    esc,
)

logger = logging.getLogger(__name__)
router = Router(name="applications")


class ApplicationStates(StatesGroup):
    name = State()
    contact = State()
    phone = State()
    comment = State()
    confirm = State()


async def _start_application(
    callback: CallbackQuery,
    state: FSMContext,
    kind: str,
    subject: str | None = None,
) -> None:
    await state.clear()
    await state.set_state(ApplicationStates.name)
    await state.update_data(kind=kind, subject=subject)
    label = APPLICATION_KIND_LABELS.get(kind, kind)
    subject_line = f"\n<b>Тема:</b> {esc(subject)}" if subject else ""
    await replace_with_text(
        callback,
        f"<b>📩 Заявка · {label}</b>{subject_line}\n\n"
        "Как вас зовут? Укажите имя и фамилию.\n\n"
        "<i>Данные увидит только команда клуба. Заявка не является оплатой "
        "или подтверждением участия.</i>",
        apply_cancel_kb(),
    )


@router.callback_query(F.data == "apply:founder")
async def apply_founder(callback: CallbackQuery, state: FSMContext) -> None:
    await answer_callback(callback)
    await _start_application(callback, state, "founder", "Учредительное участие")


@router.callback_query(F.data == "apply:charity")
async def apply_charity(callback: CallbackQuery, state: FSMContext) -> None:
    await answer_callback(callback)
    await _start_application(callback, state, "charity", "Благотворительность")


@router.callback_query(F.data == "apply:contact")
async def apply_contact(callback: CallbackQuery, state: FSMContext) -> None:
    await answer_callback(callback)
    await _start_application(callback, state, "contact", "Общий вопрос")


@router.callback_query(F.data.startswith("apply:infrastructure:"))
async def apply_infrastructure(callback: CallbackQuery, state: FSMContext) -> None:
    await answer_callback(callback)
    key = (callback.data or "").split(":", 2)[2]
    opportunity = OPPORTUNITIES.get(key)
    infrastructure = INFRASTRUCTURE.get(key)
    title = opportunity.title if opportunity else (infrastructure.title if infrastructure else key)
    await _start_application(callback, state, "infrastructure", title)


@router.message(ApplicationStates.name)
async def application_name(message: Message, state: FSMContext) -> None:
    try:
        name = clean_name(message.text or "")
    except ValueError as exc:
        await message.answer(f"⚠️ {exc}", reply_markup=apply_cancel_kb())
        return
    await state.update_data(name=name)
    await state.set_state(ApplicationStates.contact)
    await message.answer(
        "Укажите контакт для связи: Telegram (@username), телефон или e-mail.",
        reply_markup=apply_cancel_kb(),
    )


@router.message(ApplicationStates.contact)
async def application_contact(message: Message, state: FSMContext) -> None:
    try:
        contact = clean_contact(message.text or "")
    except ValueError as exc:
        await message.answer(f"⚠️ {exc}", reply_markup=apply_cancel_kb())
        return
    await state.update_data(contact=contact)
    await state.set_state(ApplicationStates.phone)
    await message.answer(
        "Укажите номер телефона или нажмите «Пропустить».\n"
        "<i>Поле необязательное.</i>",
        reply_markup=apply_phone_kb(),
    )


@router.callback_query(F.data == "apply:skip_phone")
async def application_skip_phone(callback: CallbackQuery, state: FSMContext) -> None:
    if await state.get_state() != ApplicationStates.phone.state:
        await callback.answer("Шаг формы уже неактуален.", show_alert=True)
        return
    await answer_callback(callback)
    await state.update_data(phone=None)
    await state.set_state(ApplicationStates.comment)
    await replace_with_text(
        callback,
        "Добавьте комментарий или вопрос — или нажмите «Пропустить».\n"
        "<i>Поле необязательное.</i>",
        apply_comment_kb(),
    )


@router.message(ApplicationStates.phone)
async def application_phone(message: Message, state: FSMContext) -> None:
    raw = (message.text or "").strip()
    if raw.lower() in {"нет", "пропустить", "-", "—"}:
        await state.update_data(phone=None)
        await state.set_state(ApplicationStates.comment)
        await message.answer(
            "Добавьте комментарий или вопрос — или нажмите «Пропустить».",
            reply_markup=apply_comment_kb(),
        )
        return
    try:
        phone = clean_phone(raw)
    except ValueError as exc:
        await message.answer(f"⚠️ {exc}", reply_markup=apply_phone_kb())
        return
    await state.update_data(phone=phone)
    await state.set_state(ApplicationStates.comment)
    await message.answer(
        "Добавьте комментарий или вопрос — или нажмите «Пропустить».\n"
        "<i>Поле необязательное.</i>",
        reply_markup=apply_comment_kb(),
    )


@router.callback_query(F.data == "apply:skip_comment")
async def application_skip_comment(callback: CallbackQuery, state: FSMContext) -> None:
    if await state.get_state() != ApplicationStates.comment.state:
        await callback.answer("Шаг формы уже неактуален.", show_alert=True)
        return
    await answer_callback(callback)
    await state.update_data(comment=None)
    await _show_confirmation(callback, state)


@router.message(ApplicationStates.comment)
async def application_comment(message: Message, state: FSMContext) -> None:
    try:
        comment = clean_comment(message.text or "")
    except ValueError as exc:
        await message.answer(f"⚠️ {exc}", reply_markup=apply_comment_kb())
        return
    await state.update_data(comment=comment)
    await _show_confirmation(message, state)


async def _show_confirmation(source: CallbackQuery | Message, state: FSMContext) -> None:
    data = await state.get_data()
    await state.set_state(ApplicationStates.confirm)
    text = (
        "<b>Проверьте заявку</b>\n\n"
        f"<b>Тип:</b> {esc(APPLICATION_KIND_LABELS.get(str(data.get('kind')), data.get('kind')))}\n"
        + (f"<b>Тема:</b> {esc(data.get('subject'))}\n" if data.get("subject") else "")
        + f"<b>Имя:</b> {esc(data.get('name'))}\n"
        f"<b>Контакт:</b> {esc(data.get('contact'))}\n"
        f"<b>Телефон:</b> {esc(data.get('phone') or 'не указан')}\n"
        f"<b>Комментарий:</b> {esc(data.get('comment') or '—')}\n\n"
        "Всё верно? После отправки заявка поступит администраторам клуба."
    )
    if isinstance(source, CallbackQuery):
        await replace_with_text(source, text, apply_confirm_kb())
    else:
        await source.answer(text, reply_markup=apply_confirm_kb())


@router.callback_query(F.data == "apply:restart")
async def application_restart(callback: CallbackQuery, state: FSMContext) -> None:
    await answer_callback(callback)
    data = await state.get_data()
    if not data.get("kind"):
        await callback.answer("Сессия заявки истекла.", show_alert=True)
        return
    await state.set_state(ApplicationStates.name)
    await replace_with_text(
        callback,
        "<b>📩 Заполнение заново</b>\n\nКак вас зовут? Укажите имя и фамилию.",
        apply_cancel_kb(),
    )


@router.callback_query(F.data == "apply:submit")
async def application_submit(
    callback: CallbackQuery,
    state: FSMContext,
    db: Database,
    settings: Settings,
) -> None:
    await answer_callback(callback)
    data = await state.get_data()
    name = data.get("name")
    contact = data.get("contact")
    kind = str(data.get("kind") or "founder")
    if not name or not contact:
        await state.clear()
        await replace_with_text(
            callback,
            "Сессия заявки истекла. Пожалуйста, начните заново из главного меню.",
            main_menu_kb(callback.from_user.id in settings.admin_ids),
        )
        return
    phone = data.get("phone")
    comment = data.get("comment")
    fingerprint = make_fingerprint(str(name), str(contact), str(phone or ""), str(comment or ""))
    duplicate = await db.find_recent_duplicate(
        callback.from_user.id, kind, fingerprint, settings.duplicate_window_minutes
    )
    if duplicate is not None:
        await state.clear()
        await replace_with_text(
            callback,
            f"✅ Заявка №{duplicate.id} уже принята.\n\n"
            "Повторно отправлять её не нужно — администратор свяжется с вами.",
            main_menu_kb(callback.from_user.id in settings.admin_ids),
        )
        return
    application = await db.create_application(
        user_id=callback.from_user.id,
        username=callback.from_user.username,
        name=str(name),
        contact=str(contact),
        phone=str(phone) if phone else None,
        comment=str(comment) if comment else None,
        kind=kind,
        subject=str(data.get("subject") or "") or None,
        fingerprint=fingerprint,
    )
    await state.clear()
    await replace_with_text(
        callback,
        "<b>✅ Заявка принята</b>\n\n"
        f"Номер вашей заявки: <b>№{application.id}</b>\n\n"
        "Администратор клуба свяжется с вами по указанному контакту. "
        "Спасибо за интерес к МСити!",
        main_menu_kb(callback.from_user.id in settings.admin_ids),
    )
    try:
        await notify_new_application(
            callback.bot, settings.admin_ids, application, settings.timezone
        )
    except Exception:
        logger.exception("Could not notify admins about application %s", application.id)


@router.callback_query(F.data == "apply:cancel")
async def application_cancel(
    callback: CallbackQuery, state: FSMContext, settings: Settings
) -> None:
    await answer_callback(callback)
    await state.clear()
    await replace_with_text(
        callback,
        "Заявка отменена. Вы можете вернуться к разделам клуба или начать заново.",
        main_menu_kb(callback.from_user.id in settings.admin_ids),
    )
