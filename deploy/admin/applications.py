"""Application review, filtering and CSV export."""

from __future__ import annotations

import logging

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, FSInputFile

from content import (
    APPLICATION_KIND_LABELS,
    APPLICATION_STATUS_LABELS,
)
from database import Application, Database
from keyboards.admin import app_detail_kb, apps_list_kb
from services.csv_export import export_applications_csv
from services.ui import answer_callback, replace_with_text
from services.validation import esc, format_datetime

logger = logging.getLogger(__name__)
router = Router(name="admin_applications")

PAGE_SIZE = 8
FILTERS = {
    "all": "Все",
    "new": "Новые",
    "in_progress": "В работе",
    "processed": "Обработаны",
    "declined": "Отклонены",
}


def _contact_html(application: Application) -> str:
    value = esc(application.contact)
    contact = (application.contact or "").strip()
    if contact.startswith("@") and len(contact) > 1:
        return f'<a href="https://t.me/{esc(contact[1:])}">{value}</a>'
    return value


def _application_text(application: Application, timezone: str) -> str:
    subject = (
        f"<b>Тема:</b> {esc(application.subject)}\n" if application.subject else ""
    )
    username = (
        f" · @{esc(application.username)}" if application.username else ""
    )
    return (
        f"<b>📥 Заявка №{application.id}</b>\n\n"
        f"<b>Статус:</b> {APPLICATION_STATUS_LABELS.get(application.status, application.status)}\n"
        f"<b>Тип:</b> {esc(APPLICATION_KIND_LABELS.get(application.kind, application.kind))}\n"
        f"{subject}"
        f"<b>Имя:</b> {esc(application.name)}\n"
        f"<b>Контакт:</b> {_contact_html(application)}\n"
        f"<b>Телефон:</b> {esc(application.phone or 'не указан')}\n"
        f"<b>Комментарий:</b> {esc(application.comment or '—')}\n\n"
        f"<b>Пользователь:</b> <code>{application.user_id}</code>{username}\n"
        f"<b>Дата:</b> {format_datetime(application.created_at, timezone)}"
    )


async def _show_list(
    callback: CallbackQuery,
    db: Database,
    filter_name: str,
    page: int,
    *,
    notice: str | None = None,
) -> None:
    if filter_name not in FILTERS:
        filter_name = "all"
    status = None if filter_name == "all" else filter_name
    total = await db.count_applications(status)
    pages = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)
    page = max(0, min(page, pages - 1))
    applications = list(
        await db.list_applications(page * PAGE_SIZE, PAGE_SIZE, status)
    )
    counts = {
        "new": await db.count_applications("new"),
        "in_progress": await db.count_applications("in_progress"),
        "processed": await db.count_applications("processed"),
    }
    header = notice + "\n\n" if notice else ""
    text = (
        f"{header}<b>📥 Заявки клуба</b>\n\n"
        f"Фильтр: <b>{FILTERS[filter_name]}</b>\n"
        f"Всего: {await db.count_applications()} · "
        f"новых: {counts['new']} · в работе: {counts['in_progress']} · "
        f"обработано: {counts['processed']}\n\n"
        "Выберите заявку, чтобы открыть карточку и изменить статус."
    )
    if not applications:
        text += "\n\n<i>По этому фильтру заявок пока нет.</i>"
    await replace_with_text(
        callback,
        text,
        apps_list_kb(applications, filter_name, page, pages),
    )


@router.callback_query(F.data.startswith("admin:apps:list:"))
async def apps_list(callback: CallbackQuery, state: FSMContext, db: Database) -> None:
    await answer_callback(callback)
    await state.clear()
    parts = (callback.data or "").split(":")
    filter_name = parts[3] if len(parts) > 3 else "all"
    try:
        page = int(parts[4])
    except (IndexError, ValueError):
        page = 0
    await _show_list(callback, db, filter_name, page)


@router.callback_query(F.data.startswith("admin:app:view:"))
async def app_view(callback: CallbackQuery, state: FSMContext, db: Database, settings) -> None:
    await answer_callback(callback)
    await state.clear()
    try:
        application_id = int((callback.data or "").split(":")[3])
    except (IndexError, ValueError):
        await callback.answer("Заявка не найдена", show_alert=True)
        return
    application = await db.get_application(application_id)
    if application is None:
        await callback.answer("Заявка не найдена или удалена", show_alert=True)
        return
    await replace_with_text(
        callback,
        _application_text(application, settings.timezone),
        app_detail_kb(application),
    )


@router.callback_query(F.data.startswith("admin:app:status:"))
async def app_set_status(
    callback: CallbackQuery, state: FSMContext, db: Database, settings
) -> None:
    parts = (callback.data or "").split(":")
    try:
        application_id = int(parts[3])
        status = parts[4]
    except (IndexError, ValueError):
        await callback.answer("Некорректное действие", show_alert=True)
        return
    if status not in APPLICATION_STATUS_LABELS:
        await callback.answer("Неизвестный статус", show_alert=True)
        return
    updated = await db.update_application_status(application_id, status)
    if not updated:
        await callback.answer("Заявка не найдена", show_alert=True)
        return
    await answer_callback(
        callback, f"Статус: {APPLICATION_STATUS_LABELS[status]}", show_alert=False
    )
    application = await db.get_application(application_id)
    if application is None:
        return
    await replace_with_text(
        callback,
        _application_text(application, settings.timezone),
        app_detail_kb(application),
    )


@router.callback_query(F.data == "admin:csv")
async def export_csv(callback: CallbackQuery, state: FSMContext, db: Database, settings) -> None:
    await state.clear()
    applications = list(await db.all_applications())
    if not applications:
        await answer_callback(callback, "Заявок пока нет", show_alert=True)
        return
    try:
        path = export_applications_csv(settings, applications)
        await callback.bot.send_document(
            chat_id=callback.from_user.id,
            document=FSInputFile(path, filename=path.name),
            caption=(
                f"⬇️ <b>Выгрузка заявок</b>\n\n"
                f"Записей: {len(applications)}\n"
                f"Файл: <code>{esc(path.name)}</code>"
            ),
        )
        await answer_callback(callback, "CSV-файл отправлен")
    except Exception:
        logger.exception("CSV export failed")
        await answer_callback(callback, "Не удалось выгрузить заявки", show_alert=True)
