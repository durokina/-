"""User-facing inline keyboards."""

from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from content import INFRASTRUCTURE, INFRASTRUCTURE_ORDER, OPPORTUNITIES, OPPORTUNITY_ORDER
from database import ClubEvent


def _main_row() -> list[InlineKeyboardButton]:
    return [InlineKeyboardButton(text="🏠 Главное меню", callback_data="nav:main")]


def main_menu_kb(is_admin: bool = False) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text="🏙 О клубе", callback_data="menu:about"),
        InlineKeyboardButton(text="💼 Возможности клуба", callback_data="menu:opportunities"),
    )
    builder.row(
        InlineKeyboardButton(text="👑 Стать учредителем", callback_data="menu:founder"),
    )
    builder.row(
        InlineKeyboardButton(text="🏢 Инфраструктура", callback_data="menu:infrastructure"),
        InlineKeyboardButton(text="🎉 Мероприятия", callback_data="menu:events"),
    )
    builder.row(
        InlineKeyboardButton(text="❤️ Благотворительность", callback_data="menu:charity"),
        InlineKeyboardButton(text="📸 Галерея", callback_data="menu:gallery"),
    )
    builder.row(
        InlineKeyboardButton(text="📞 Связаться с нами", callback_data="menu:contacts"),
    )
    builder.row(
        InlineKeyboardButton(text="📢 Наш Telegram-канал", callback_data="menu:channel"),
    )
    if is_admin:
        builder.row(InlineKeyboardButton(text="🛠 Админ-панель", callback_data="admin:panel"))
    return builder.as_markup()


def about_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text="💼 Возможности клуба", callback_data="menu:opportunities"),
        InlineKeyboardButton(text="📸 Галерея", callback_data="menu:gallery"),
    )
    builder.row(
        InlineKeyboardButton(text="👑 Стать учредителем", callback_data="menu:founder"),
    )
    builder.row(*_main_row())
    return builder.as_markup()


def opportunities_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for key in OPPORTUNITY_ORDER:
        item = OPPORTUNITIES[key]
        builder.row(
            InlineKeyboardButton(
                text=f"{item.emoji} {item.title}",
                callback_data=f"opp:view:{key}",
            )
        )
    builder.row(InlineKeyboardButton(text="🏠 Главное меню", callback_data="nav:main"))
    return builder.as_markup()


def opportunity_kb(key: str) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(
            text="📩 Обсудить направление",
            callback_data=f"apply:infrastructure:{key}",
        )
    )
    builder.row(
        InlineKeyboardButton(text="◀️ К возможностям", callback_data="opp:list"),
        InlineKeyboardButton(text="🏠 Главное меню", callback_data="nav:main"),
    )
    return builder.as_markup()


def founder_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text="📩 Оставить заявку", callback_data="apply:founder")
    )
    builder.row(
        InlineKeyboardButton(text="💼 Возможности клуба", callback_data="menu:opportunities"),
        InlineKeyboardButton(text="📞 Контакты", callback_data="menu:contacts"),
    )
    builder.row(*_main_row())
    return builder.as_markup()


def infrastructure_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for key in INFRASTRUCTURE_ORDER:
        item = INFRASTRUCTURE[key]
        builder.button(text=f"{item.emoji} {item.title}", callback_data=f"infra:view:{key}")
    builder.adjust(2, 2, 2, 1)
    builder.row(InlineKeyboardButton(text="🏠 Главное меню", callback_data="nav:main"))
    return builder.as_markup()


def infrastructure_detail_kb(key: str) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(
            text="📩 Обсудить инфраструктуру",
            callback_data=f"apply:infrastructure:{key}",
        )
    )
    builder.row(
        InlineKeyboardButton(text="◀️ К инфраструктуре", callback_data="infra:list"),
        InlineKeyboardButton(text="🏠 Главное меню", callback_data="nav:main"),
    )
    return builder.as_markup()


def events_list_kb(events: list[ClubEvent], page: int, total: int, page_size: int = 5) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for event in events:
        from services.validation import format_date_short

        builder.row(
            InlineKeyboardButton(
                text=f"🎟 {format_date_short(event.event_date)} · {event.title}"[:62],
                callback_data=f"event:view:{event.id}",
            )
        )
    pages = max(1, (total + page_size - 1) // page_size)
    nav: list[InlineKeyboardButton] = []
    if pages > 1:
        nav.append(
            InlineKeyboardButton(
                text="◀️",
                callback_data=f"event:page:{max(0, page - 1)}",
            )
        )
        nav.append(InlineKeyboardButton(text=f"{page + 1} / {pages}", callback_data="noop"))
        nav.append(
            InlineKeyboardButton(
                text="▶️",
                callback_data=f"event:page:{min(pages - 1, page + 1)}",
            )
        )
        builder.row(*nav)
    builder.row(InlineKeyboardButton(text="🏠 Главное меню", callback_data="nav:main"))
    return builder.as_markup()


def event_detail_kb(event_id: int, registered: bool = False) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    if registered:
        builder.row(
            InlineKeyboardButton(
                text="✅ Вы уже зарегистрированы", callback_data=f"event:registered:{event_id}"
            )
        )
    else:
        builder.row(
            InlineKeyboardButton(
                text="🎟 Зарегистрироваться", callback_data=f"event:register:{event_id}"
            )
        )
    builder.row(
        InlineKeyboardButton(text="◀️ К мероприятиям", callback_data="event:list"),
        InlineKeyboardButton(text="🏠 Главное меню", callback_data="nav:main"),
    )
    return builder.as_markup()


def charity_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text="📩 Обсудить участие", callback_data="apply:charity")
    )
    builder.row(
        InlineKeyboardButton(text="📞 Связаться с нами", callback_data="menu:contacts"),
        InlineKeyboardButton(text="🏠 Главное меню", callback_data="nav:main"),
    )
    return builder.as_markup()


def gallery_kb(index: int, total: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    if total > 0:
        builder.row(
            InlineKeyboardButton(
                text="◀️",
                callback_data=f"gallery:show:{(index - 1) % total}",
            ),
            InlineKeyboardButton(
                text=f"📸 {index + 1} / {total}",
                callback_data="noop",
            ),
            InlineKeyboardButton(
                text="▶️",
                callback_data=f"gallery:show:{(index + 1) % total}",
            ),
        )
    builder.row(
        InlineKeyboardButton(text="📞 Связаться", callback_data="menu:contacts"),
        InlineKeyboardButton(text="🏠 Главное меню", callback_data="nav:main"),
    )
    return builder.as_markup()


def contacts_kb(
    support_telegram: str,
    website: str,
) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    if support_telegram:
        username = support_telegram.strip().lstrip("@")
        if username:
            builder.row(
                InlineKeyboardButton(
                    text="💬 Написать в Telegram",
                    url=f"https://t.me/{username}",
                )
            )
    if website and website.startswith(("http://", "https://")):
        builder.row(InlineKeyboardButton(text="🌐 Сайт клуба", url=website))
    builder.row(
        InlineKeyboardButton(text="📩 Оставить заявку", callback_data="apply:contact")
    )
    builder.row(*_main_row())
    return builder.as_markup()


def channel_kb(channel_url: str) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    if channel_url and channel_url.startswith(("http://", "https://")):
        builder.row(
            InlineKeyboardButton(text="📢 Перейти в Telegram-канал", url=channel_url)
        )
    builder.row(
        InlineKeyboardButton(text="📞 Связаться с нами", callback_data="menu:contacts"),
        InlineKeyboardButton(text="🏠 Главное меню", callback_data="nav:main"),
    )
    return builder.as_markup()


def apply_cancel_kb(step: str = "name") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="❌ Отмена", callback_data="apply:cancel")],
        ]
    )


def apply_phone_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="⏭ Пропустить", callback_data="apply:skip_phone")],
            [InlineKeyboardButton(text="❌ Отмена", callback_data="apply:cancel")],
        ]
    )


def apply_comment_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="⏭ Пропустить", callback_data="apply:skip_comment")],
            [InlineKeyboardButton(text="❌ Отмена", callback_data="apply:cancel")],
        ]
    )


def apply_confirm_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="✅ Отправить заявку", callback_data="apply:submit")],
            [InlineKeyboardButton(text="✏️ Заполнить заново", callback_data="apply:restart")],
            [InlineKeyboardButton(text="❌ Отмена", callback_data="apply:cancel")],
        ]
    )


def registration_kb(event_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="✅ Подтвердить", callback_data="reg:submit")],
            [InlineKeyboardButton(text="❌ Отмена", callback_data="reg:cancel")],
        ]
    )
