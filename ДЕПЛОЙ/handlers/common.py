"""Main menu, informational sections and navigation."""

from __future__ import annotations

import logging

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from config import Settings
from content import (
    ABOUT_TEXT,
    CHANNEL_TEXT,
    CHARITY_TEXT,
    CONTACTS_INTRO,
    FOUNDER_TEXT,
    HELP_TEXT,
    INFRASTRUCTURE,
    OPPORTUNITIES,
    WELCOME_TEXT,
)
from database import Database
from keyboards.admin import admin_menu_kb
from keyboards.user import (
    about_kb,
    channel_kb,
    charity_kb,
    contacts_kb,
    founder_kb,
    gallery_kb,
    infrastructure_detail_kb,
    infrastructure_kb,
    main_menu_kb,
    opportunity_kb,
    opportunities_kb,
)
from services.media import gallery_items, resolve_photo
from services.ui import (
    answer_callback,
    replace_with_photo,
    replace_with_text,
    send_photo_screen,
    send_text_screen,
)
from services.validation import esc

logger = logging.getLogger(__name__)
router = Router(name="common")


def _is_admin(settings: Settings, user_id: int) -> bool:
    return user_id in settings.admin_ids


def _hero(settings: Settings):
    return resolve_photo(settings, "media/hero-moscow.jpg")


async def show_main_message(message: Message, settings: Settings) -> Message:
    return await send_photo_screen(
        message,
        _hero(settings),
        WELCOME_TEXT,
        main_menu_kb(_is_admin(settings, message.from_user.id if message.from_user else 0)),
    )


async def show_main_callback(callback: CallbackQuery, settings: Settings) -> Message:
    return await replace_with_photo(
        callback,
        _hero(settings),
        WELCOME_TEXT,
        main_menu_kb(_is_admin(settings, callback.from_user.id)),
    )


async def _contacts_text(db: Database) -> tuple[str, str, str]:
    keys = (
        "contacts_intro",
        "support_telegram",
        "contact_phone",
        "contact_email",
        "contact_address",
        "contact_website",
    )
    values = await db.get_settings(keys)
    intro = values.get("contacts_intro") or CONTACTS_INTRO
    support = values.get("support_telegram", "")
    phone = values.get("contact_phone", "")
    email = values.get("contact_email", "")
    address = values.get("contact_address", "")
    website = values.get("contact_website", "")

    lines = [intro]
    contacts: list[str] = []
    if support:
        contacts.append(f"💬 Telegram: {esc(support if support.startswith('@') else '@' + support)}")
    if phone:
        contacts.append(f"📱 Телефон: {esc(phone)}")
    if email:
        contacts.append(f"✉️ E-mail: {esc(email)}")
    if address:
        contacts.append(f"📍 Адрес: {esc(address)}")
    if website:
        contacts.append(f"🌐 Сайт: {esc(website)}")
    if contacts:
        lines.append("\n".join(contacts))
    else:
        lines.append(
            "Контакты уточняются. Оставьте заявку в боте — администратор свяжется с вами "
            "и ответит на вопросы."
        )
    lines.append(
        "<i>Для персональной консультации также можно оставить заявку — мы получим её "
        "в административной панели.</i>"
    )
    return "\n\n".join(lines), support, website


async def _send_contacts_message(message: Message, db: Database) -> Message:
    text, support, website = await _contacts_text(db)
    return await send_text_screen(message, text, contacts_kb(support, website))


@router.message(Command("start"))
async def cmd_start(message: Message, state: FSMContext, settings: Settings) -> None:
    await state.clear()
    await show_main_message(message, settings)


@router.message(Command("help"))
async def cmd_help(message: Message, settings: Settings) -> None:
    await send_text_screen(message, HELP_TEXT, main_menu_kb(_is_admin(settings, message.from_user.id)))


@router.message(Command("admin"))
async def cmd_admin(
    message: Message,
    state: FSMContext,
    db: Database,
    settings: Settings,
) -> None:
    user_id = message.from_user.id if message.from_user else 0
    if user_id not in settings.admin_ids:
        await send_text_screen(
            message,
            "🔒 <b>Админ-панель недоступна</b>\n\n"
            "Этот раздел доступен только администраторам клуба.\n\n"
            f"Ваш Telegram ID: <code>{user_id}</code>\n"
            "Добавьте его в переменную <code>ADMIN_IDS</code> и перезапустите бота.",
            main_menu_kb(False),
        )
        return
    await state.clear()
    from admin.common import panel_text

    await send_text_screen(message, await panel_text(db), admin_menu_kb())


@router.message(Command("contacts"))
async def cmd_contacts(message: Message, db: Database) -> None:
    await _send_contacts_message(message, db)


@router.message(Command("cancel"))
async def cmd_cancel(message: Message, state: FSMContext, settings: Settings) -> None:
    await state.clear()
    await message.answer("Действие отменено.")
    await show_main_message(message, settings)


@router.callback_query(F.data == "noop")
async def callback_noop(callback: CallbackQuery) -> None:
    await answer_callback(callback)


@router.callback_query(F.data == "nav:main")
async def callback_main(
    callback: CallbackQuery, state: FSMContext, settings: Settings
) -> None:
    await answer_callback(callback)
    await state.clear()
    await show_main_callback(callback, settings)


@router.callback_query(F.data == "menu:about")
async def menu_about(
    callback: CallbackQuery, state: FSMContext, db: Database, settings: Settings
) -> None:
    await answer_callback(callback)
    await state.clear()
    text = await db.get_setting("about_text", ABOUT_TEXT)
    await replace_with_photo(
        callback,
        resolve_photo(settings, "media/hero-moscow.jpg"),
        text,
        about_kb(),
    )


@router.callback_query(F.data == "menu:opportunities")
async def menu_opportunities(
    callback: CallbackQuery, state: FSMContext, settings: Settings
) -> None:
    await answer_callback(callback)
    await state.clear()
    text = (
        "<b>💼 Возможности клуба</b>\n\n"
        "МСити развивает направления, которые формируют полноценную деловую "
        "и социальную инфраструктуру: от премиальных пространств на Тверской "
        "до благотворительного фонда.\n\n"
        "Выберите направление, чтобы узнать подробнее."
    )
    await replace_with_photo(
        callback,
        resolve_photo(settings, "media/moscow-1.jpg"),
        text,
        opportunities_kb(),
    )


@router.callback_query(F.data == "opp:list")
async def opportunities_list(
    callback: CallbackQuery, state: FSMContext, settings: Settings
) -> None:
    await answer_callback(callback)
    await state.clear()
    text = (
        "<b>💼 Возможности клуба</b>\n\n"
        "Восемь направлений, которые создают экосистему МСити. "
        "Выберите интересующее направление."
    )
    await replace_with_photo(
        callback,
        resolve_photo(settings, "media/space-1.jpg"),
        text,
        opportunities_kb(),
    )


@router.callback_query(F.data.startswith("opp:view:"))
async def opportunity_detail(
    callback: CallbackQuery, state: FSMContext, settings: Settings
) -> None:
    await answer_callback(callback)
    await state.clear()
    key = (callback.data or "").split(":", 2)[2]
    item = OPPORTUNITIES.get(key)
    if item is None:
        await callback.answer("Направление не найдено", show_alert=True)
        return
    tags = " · ".join(item.tags)
    text = f"{item.description}\n\n<i>{esc(tags)}</i>"
    await replace_with_photo(
        callback,
        resolve_photo(settings, f"media/{item.image}"),
        text,
        opportunity_kb(item.key),
    )


@router.callback_query(F.data == "menu:founder")
async def menu_founder(
    callback: CallbackQuery, state: FSMContext, db: Database, settings: Settings
) -> None:
    await answer_callback(callback)
    await state.clear()
    text = await db.get_setting("founder_text", FOUNDER_TEXT)
    await replace_with_photo(
        callback,
        resolve_photo(settings, "media/lobby.jpg"),
        text,
        founder_kb(),
    )


@router.callback_query(F.data == "menu:infrastructure")
async def menu_infrastructure(
    callback: CallbackQuery, state: FSMContext, settings: Settings
) -> None:
    await answer_callback(callback)
    await state.clear()
    text = (
        "<b>🏢 Инфраструктура МСити</b>\n\n"
        "Пространство клуба объединяет деловую, гастрономическую, wellness- "
        "и event-инфраструктуру. Каждый формат создан для комфорта участников "
        "и гостей клуба.\n\n"
        "Выберите карточку, чтобы узнать подробнее."
    )
    await replace_with_photo(
        callback,
        resolve_photo(settings, "media/space-2.jpg"),
        text,
        infrastructure_kb(),
    )


@router.callback_query(F.data == "infra:list")
async def infrastructure_list(
    callback: CallbackQuery, state: FSMContext, settings: Settings
) -> None:
    await answer_callback(callback)
    await state.clear()
    text = (
        "<b>🏢 Инфраструктура МСити</b>\n\n"
        "Шесть направлений инфраструктуры клуба. Выберите карточку, "
        "чтобы узнать подробнее."
    )
    await replace_with_photo(
        callback,
        resolve_photo(settings, "media/lobby.jpg"),
        text,
        infrastructure_kb(),
    )


@router.callback_query(F.data.startswith("infra:view:"))
async def infrastructure_detail(
    callback: CallbackQuery, state: FSMContext, settings: Settings
) -> None:
    await answer_callback(callback)
    await state.clear()
    key = (callback.data or "").split(":", 2)[2]
    item = INFRASTRUCTURE.get(key)
    if item is None:
        await callback.answer("Карточка не найдена", show_alert=True)
        return
    await replace_with_photo(
        callback,
        resolve_photo(settings, f"media/{item.image}"),
        item.description,
        infrastructure_detail_kb(item.key),
    )


@router.callback_query(F.data == "menu:events")
@router.callback_query(F.data == "event:list")
async def menu_events(
    callback: CallbackQuery, state: FSMContext, db: Database, settings: Settings
) -> None:
    from handlers.events import show_events_page

    await answer_callback(callback)
    await state.clear()
    await show_events_page(callback, db, settings, page=0)


@router.callback_query(F.data == "menu:charity")
async def menu_charity(
    callback: CallbackQuery, state: FSMContext, db: Database, settings: Settings
) -> None:
    await answer_callback(callback)
    await state.clear()
    text = await db.get_setting("charity_text", CHARITY_TEXT)
    await replace_with_photo(
        callback,
        resolve_photo(settings, "media/community-2.jpg"),
        text,
        charity_kb(),
    )


@router.callback_query(F.data == "menu:gallery")
@router.callback_query(F.data.startswith("gallery:show:"))
async def menu_gallery(
    callback: CallbackQuery, state: FSMContext, db: Database, settings: Settings
) -> None:
    if (callback.data or "") != "menu:gallery":
        await answer_callback(callback)
    else:
        await answer_callback(callback)
    await state.clear()
    items = await gallery_items(db, settings)
    if not items:
        await replace_with_text(
            callback,
            "📸 <b>Галерея</b>\n\nФотографии появятся здесь совсем скоро.",
            main_menu_kb(_is_admin(settings, callback.from_user.id)),
        )
        return
    index = 0
    if (callback.data or "").startswith("gallery:show:"):
        try:
            index = int((callback.data or "").split(":")[2])
        except (IndexError, ValueError):
            index = 0
    index = max(0, min(index, len(items) - 1))
    item = items[index]
    caption = (
        f"<b>📸 Галерея МСити</b>\n\n"
        f"{esc(item.caption)}\n\n"
        f"<i>Кадр {index + 1} из {len(items)}</i>"
    )
    await replace_with_photo(
        callback,
        resolve_photo(settings, item.source),
        caption,
        gallery_kb(index, len(items)),
    )


@router.callback_query(F.data == "menu:contacts")
async def menu_contacts(callback: CallbackQuery, state: FSMContext, db: Database) -> None:
    await answer_callback(callback)
    await state.clear()
    text, support, website = await _contacts_text(db)
    await replace_with_text(callback, text, contacts_kb(support, website))


@router.callback_query(F.data == "menu:channel")
async def menu_channel(
    callback: CallbackQuery, state: FSMContext, db: Database
) -> None:
    await answer_callback(callback)
    await state.clear()
    values = await db.get_settings(("channel_text", "channel_url"))
    text = values.get("channel_text") or CHANNEL_TEXT
    url = values.get("channel_url", "")
    if url:
        text += f"\n\n🔗 <b>Ссылка:</b> {esc(url)}"
    else:
        text += (
            "\n\nСсылка на канал настраивается администратором. "
            "Пока вы можете связаться с командой клуба."
        )
    await replace_with_text(callback, text, channel_kb(url))


@router.callback_query(F.data == "menu:admin")
async def admin_shortcut(
    callback: CallbackQuery, state: FSMContext, settings: Settings
) -> None:
    await answer_callback(callback)
    if callback.from_user.id not in settings.admin_ids:
        await callback.answer(
            f"Недостаточно прав. Ваш ID: {callback.from_user.id}. "
            "Добавьте его в ADMIN_IDS.",
            show_alert=True,
        )
        return
    await state.clear()
    await replace_with_text(
        callback,
        "<b>🛠 Админ-панель</b>\n\nВыберите раздел управления.",
        admin_menu_kb(),
    )
