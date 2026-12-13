"""Administrator inline keyboards."""

from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from content import APPLICATION_STATUS_LABELS, CONTENT_EDIT_FIELDS
from database import Application, ClubEvent, MediaAsset, User


def admin_menu_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text="📥 Заявки", callback_data="admin:apps:list:all:0"),
        InlineKeyboardButton(text="👥 Пользователи", callback_data="admin:users:list:0"),
    )
    builder.row(
        InlineKeyboardButton(text="📊 Статистика", callback_data="admin:stats"),
        InlineKeyboardButton(text="📝 Контент", callback_data="admin:content"),
    )
    builder.row(
        InlineKeyboardButton(text="🖼 Медиа", callback_data="admin:media"),
        InlineKeyboardButton(text="🎉 Мероприятия", callback_data="admin:events:list:0"),
    )
    builder.row(
        InlineKeyboardButton(text="📣 Канал", callback_data="admin:channel"),
        InlineKeyboardButton(text="📢 Новость / рассылка", callback_data="admin:news"),
    )
    builder.row(
        InlineKeyboardButton(text="⬇️ Выгрузить заявки CSV", callback_data="admin:csv"),
    )
    builder.row(
        InlineKeyboardButton(text="🏠 Главное меню", callback_data="nav:main"),
    )
    return builder.as_markup()


def admin_back_kb(section: str = "panel") -> InlineKeyboardMarkup:
    label = "◀️ В админ-панель"
    callback = "admin:panel"
    builder = InlineKeyboardBuilder()
    builder.row(InlineKeyboardButton(text=label, callback_data=callback))
    if section == "media":
        builder.row(
            InlineKeyboardButton(text="🖼 К медиа", callback_data="admin:media")
        )
    elif section == "content":
        builder.row(
            InlineKeyboardButton(text="📝 К контенту", callback_data="admin:content")
        )
    elif section == "events":
        builder.row(
            InlineKeyboardButton(text="🎉 К мероприятиям", callback_data="admin:events:list:0")
        )
    elif section == "apps":
        builder.row(
            InlineKeyboardButton(text="📥 К заявкам", callback_data="admin:apps:list:all:0")
        )
    builder.row(InlineKeyboardButton(text="🏠 Главное меню", callback_data="nav:main"))
    return builder.as_markup()


def apps_list_kb(
    applications: list[Application],
    filter_name: str,
    page: int,
    pages: int,
) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    filters = [
        ("📥 Все", "all"),
        ("🆕 Новые", "new"),
        ("⏳ В работе", "in_progress"),
        ("✅ Обработаны", "processed"),
    ]
    builder.row(
        *[
            InlineKeyboardButton(
                text=label,
                callback_data=f"admin:apps:list:{value}:0",
            )
            for label, value in filters
        ]
    )
    for app in applications:
        status = APPLICATION_STATUS_LABELS.get(app.status, app.status).split(" ", 1)[0]
        name = app.name[:28]
        builder.row(
            InlineKeyboardButton(
                text=f"№{app.id} · {status} {name}",
                callback_data=f"admin:app:view:{app.id}",
            )
        )
    if pages > 1:
        nav = []
        if page > 0:
            nav.append(
                InlineKeyboardButton(
                    text="◀️", callback_data=f"admin:apps:list:{filter_name}:{page - 1}"
                )
            )
        nav.append(
            InlineKeyboardButton(
                text=f"{page + 1} / {pages}", callback_data="noop"
            )
        )
        if page + 1 < pages:
            nav.append(
                InlineKeyboardButton(
                    text="▶️", callback_data=f"admin:apps:list:{filter_name}:{page + 1}"
                )
            )
        builder.row(*nav)
    builder.row(
        InlineKeyboardButton(text="⬇️ CSV", callback_data="admin:csv"),
        InlineKeyboardButton(text="🔄 Обновить", callback_data=f"admin:apps:list:{filter_name}:{page}"),
    )
    builder.row(InlineKeyboardButton(text="◀️ В админ-панель", callback_data="admin:panel"))
    return builder.as_markup()


def app_detail_kb(application: Application) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    statuses = [
        ("⏳ В работу", "in_progress"),
        ("✅ Обработана", "processed"),
        ("✖️ Отклонить", "declined"),
    ]
    for label, status in statuses:
        if application.status != status:
            builder.row(
                InlineKeyboardButton(
                    text=label,
                    callback_data=f"admin:app:status:{application.id}:{status}",
                )
            )
    builder.row(
        InlineKeyboardButton(
            text="👤 Профиль пользователя",
            callback_data=f"admin:user:view:{application.user_id}",
        )
    )
    builder.row(
        InlineKeyboardButton(
            text="🔄 Обновить", callback_data=f"admin:app:view:{application.id}"
        )
    )
    builder.row(
        InlineKeyboardButton(text="◀️ К заявкам", callback_data="admin:apps:list:all:0")
    )
    return builder.as_markup()


def users_list_kb(users: list[tuple[User, int]], page: int, pages: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for user, app_count in users:
        label = user.first_name or "Без имени"
        if user.username:
            label += f" · @{user.username}"
        if app_count:
            label += f" · {app_count} заяв."
        builder.row(
            InlineKeyboardButton(
                text=label[:62],
                callback_data=f"admin:user:view:{user.telegram_id}",
            )
        )
    if pages > 1:
        nav = []
        if page > 0:
            nav.append(
                InlineKeyboardButton(text="◀️", callback_data=f"admin:users:list:{page - 1}")
            )
        nav.append(InlineKeyboardButton(text=f"{page + 1} / {pages}", callback_data="noop"))
        if page + 1 < pages:
            nav.append(
                InlineKeyboardButton(text="▶️", callback_data=f"admin:users:list:{page + 1}")
            )
        builder.row(*nav)
    builder.row(InlineKeyboardButton(text="◀️ В админ-панель", callback_data="admin:panel"))
    return builder.as_markup()


def user_detail_kb(user_id: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text="◀️ К пользователям", callback_data="admin:users:list:0"),
        InlineKeyboardButton(text="◀️ В админ-панель", callback_data="admin:panel"),
    )
    return builder.as_markup()


def content_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for key, label in CONTENT_EDIT_FIELDS.items():
        builder.row(
            InlineKeyboardButton(
                text=label, callback_data=f"admin:content:edit:{key}"
            )
        )
    builder.row(
        InlineKeyboardButton(
            text="📣 Ссылка на Telegram-канал",
            callback_data="admin:channel:url",
        )
    )
    builder.row(InlineKeyboardButton(text="◀️ В админ-панель", callback_data="admin:panel"))
    return builder.as_markup()


def media_menu_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text="➕ Добавить фото в галерею", callback_data="admin:media:add")
    )
    builder.row(
        InlineKeyboardButton(text="🖼 Управление фото", callback_data="admin:media:list:0")
    )
    builder.row(InlineKeyboardButton(text="◀️ В админ-панель", callback_data="admin:panel"))
    return builder.as_markup()


def media_list_kb(assets: list[MediaAsset], page: int, pages: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for asset in assets:
        caption = (asset.caption or "Без подписи")[:36]
        builder.row(
            InlineKeyboardButton(
                text=f"🗑 #{asset.id} · {caption}",
                callback_data=f"admin:media:del:{asset.id}",
            )
        )
    if pages > 1:
        nav = []
        if page > 0:
            nav.append(
                InlineKeyboardButton(text="◀️", callback_data=f"admin:media:list:{page - 1}")
            )
        nav.append(InlineKeyboardButton(text=f"{page + 1} / {pages}", callback_data="noop"))
        if page + 1 < pages:
            nav.append(
                InlineKeyboardButton(text="▶️", callback_data=f"admin:media:list:{page + 1}")
            )
        builder.row(*nav)
    builder.row(
        InlineKeyboardButton(text="🖼 К медиа", callback_data="admin:media"),
        InlineKeyboardButton(text="◀️ В админ-панель", callback_data="admin:panel"),
    )
    return builder.as_markup()


def media_delete_confirm_kb(media_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🗑 Удалить", callback_data=f"admin:media:delok:{media_id}"
                ),
                InlineKeyboardButton(text="❌ Отмена", callback_data="admin:media:list:0"),
            ]
        ]
    )


def events_admin_kb(events: list[tuple[ClubEvent, int]], page: int, pages: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text="➕ Создать мероприятие", callback_data="admin:events:add")
    )
    for event, count in events:
        state = "🟢" if event.is_active else "⚪️"
        from services.validation import format_date_short

        label = f"{state} {format_date_short(event.event_date)} · {event.title} · {count} рег."
        builder.row(
            InlineKeyboardButton(
                text=label[:62], callback_data=f"admin:event:view:{event.id}"
            )
        )
    if pages > 1:
        nav = []
        if page > 0:
            nav.append(
                InlineKeyboardButton(text="◀️", callback_data=f"admin:events:list:{page - 1}")
            )
        nav.append(InlineKeyboardButton(text=f"{page + 1} / {pages}", callback_data="noop"))
        if page + 1 < pages:
            nav.append(
                InlineKeyboardButton(text="▶️", callback_data=f"admin:events:list:{page + 1}")
            )
        builder.row(*nav)
    builder.row(InlineKeyboardButton(text="◀️ В админ-панель", callback_data="admin:panel"))
    return builder.as_markup()


def event_admin_detail_kb(event: ClubEvent) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(
            text="⏸ Снять с анонсов" if event.is_active else "▶️ Вернуть в анонсы",
            callback_data=f"admin:event:toggle:{event.id}",
        )
    )
    builder.row(
        InlineKeyboardButton(
            text="👥 Регистрации", callback_data=f"admin:event:regs:{event.id}"
        ),
        InlineKeyboardButton(
            text="🗑 Удалить", callback_data=f"admin:event:del:{event.id}"
        ),
    )
    builder.row(
        InlineKeyboardButton(text="◀️ К мероприятиям", callback_data="admin:events:list:0")
    )
    return builder.as_markup()


def event_delete_confirm_kb(event_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🗑 Удалить навсегда",
                    callback_data=f"admin:event:delok:{event_id}",
                ),
                InlineKeyboardButton(
                    text="❌ Отмена", callback_data=f"admin:event:view:{event_id}"
                ),
            ]
        ]
    )


def event_admin_back_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="◀️ К мероприятиям", callback_data="admin:events:list:0"
                ),
                InlineKeyboardButton(text="❌ Отмена", callback_data="admin:panel"),
            ]
        ]
    )


def news_audience_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text="📣 Только в канал", callback_data="admin:news:channel"),
        InlineKeyboardButton(text="👥 Только пользователям", callback_data="admin:news:users"),
    )
    builder.row(
        InlineKeyboardButton(text="🚀 В канал и пользователям", callback_data="admin:news:both")
    )
    builder.row(InlineKeyboardButton(text="◀️ В админ-панель", callback_data="admin:panel"))
    return builder.as_markup()


def news_preview_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🚀 Опубликовать", callback_data="admin:news:publish")],
            [InlineKeyboardButton(text="❌ Отмена", callback_data="admin:news:cancel")],
        ]
    )


def channel_menu_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text="🔗 Изменить ссылку", callback_data="admin:channel:url"),
        InlineKeyboardButton(text="🆔 Изменить ID", callback_data="admin:channel:id"),
    )
    builder.row(
        InlineKeyboardButton(text="🔍 Проверить доступ", callback_data="admin:channel:test"),
        InlineKeyboardButton(text="📢 Новость", callback_data="admin:news"),
    )
    builder.row(InlineKeyboardButton(text="◀️ В админ-панель", callback_data="admin:panel"))
    return builder.as_markup()


def channel_edit_back_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="◀️ К каналу", callback_data="admin:channel"),
                InlineKeyboardButton(text="❌ Отмена", callback_data="admin:panel"),
            ]
        ]
    )
