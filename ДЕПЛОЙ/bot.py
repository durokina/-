"""Entry point for the MCity | Business Club Telegram bot.

Usage:
    python bot.py            start polling
    python bot.py --check    validate configuration, database and routers
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from logging.handlers import RotatingFileHandler

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramAPIError
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import BotCommand, BotCommandScopeChat

from admin import build_admin_router
from config import Settings
from database import Database
from handlers import build_user_router
from handlers.fallback import router as fallback_router
from middlewares import ErrorLoggingMiddleware, UserSyncMiddleware

LOGGER = logging.getLogger("mcity")


def setup_logging(settings: Settings) -> None:
    settings.ensure_directories()
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, OSError):
        pass

    level = getattr(logging, settings.log_level, logging.INFO)
    formatter = logging.Formatter(
        "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%d.%m.%Y %H:%M:%S",
    )
    root = logging.getLogger()
    root.setLevel(level)
    root.handlers.clear()

    console = logging.StreamHandler()
    console.setFormatter(formatter)
    root.addHandler(console)

    file_handler = RotatingFileHandler(
        settings.logs_dir / "bot.log",
        maxBytes=5 * 1024 * 1024,
        backupCount=5,
        encoding="utf-8",
    )
    file_handler.setFormatter(formatter)
    root.addHandler(file_handler)

    logging.getLogger("aiogram").setLevel(max(level, logging.INFO))


def build_dispatcher(settings: Settings, db: Database) -> Dispatcher:
    dispatcher = Dispatcher(storage=MemoryStorage())
    dispatcher["settings"] = settings
    dispatcher["db"] = db
    dispatcher.update.outer_middleware(UserSyncMiddleware(db))
    dispatcher.update.outer_middleware(ErrorLoggingMiddleware())
    dispatcher.include_router(build_user_router())
    dispatcher.include_router(build_admin_router(settings.admin_ids))
    dispatcher.include_router(fallback_router)
    return dispatcher


async def set_commands(bot: Bot, settings: Settings) -> None:
    public_commands = [
        BotCommand(command="start", description="🏠 Главное меню"),
        BotCommand(command="help", description="🧭 Помощь по боту"),
        BotCommand(command="contacts", description="📞 Контакты клуба"),
    ]
    try:
        await bot.set_my_commands(public_commands)
    except TelegramAPIError:
        LOGGER.exception("Could not set default bot commands")

    admin_commands = public_commands + [
        BotCommand(command="admin", description="🛠 Админ-панель")
    ]
    for admin_id in settings.admin_ids:
        try:
            await bot.set_my_commands(
                admin_commands,
                scope=BotCommandScopeChat(chat_id=admin_id),
            )
        except TelegramAPIError:
            LOGGER.warning("Could not set admin commands for %s", admin_id)


async def run_checks(settings: Settings) -> int:
    errors = settings.validate_runtime()
    for error in errors:
        LOGGER.warning("Конфигурация: %s", error)
    if not settings.bot_token:
        LOGGER.error("BOT_TOKEN не задан — проверка невозможна.")
        return 2
    if not settings.admin_ids:
        LOGGER.error("ADMIN_IDS не задан — админ-панель будет недоступна.")
        return 2

    db = Database(settings)
    await db.init()
    try:
        dispatcher = build_dispatcher(settings, db)
        stats = await db.get_stats()
        update_types = dispatcher.resolve_used_update_types()
        print("MCity bot — проверка конфигурации")
        print(f"  база данных: {settings.database_url}")
        print(f"  администраторы: {', '.join(str(i) for i in settings.admin_ids)}")
        print(f"  медиа: {settings.media_dir}")
        print(f"  типы обновлений: {', '.join(update_types)}")
        print(
            "  данные: "
            f"пользователей={stats['users']}, "
            f"заявок={stats['applications']}, "
            f"событий={stats['events']}, "
            f"регистраций={stats['registrations']}"
        )
        print("OK: конфигурация, база и роутеры загружены.")
    finally:
        await db.close()
    return 0


async def main() -> int:
    parser = argparse.ArgumentParser(description="MCity | Business Club bot")
    parser.add_argument(
        "--check",
        action="store_true",
        help="проверить конфигурацию, базу данных и роутеры без запуска polling",
    )
    args = parser.parse_args()

    settings = Settings.from_env()
    setup_logging(settings)

    if args.check:
        return await run_checks(settings)

    errors = settings.validate_runtime()
    token_errors = [error for error in errors if "BOT_TOKEN" in error]
    for error in errors:
        LOGGER.warning("Конфигурация: %s", error)
    if token_errors:
        LOGGER.critical("Запуск остановлен: проверьте BOT_TOKEN в .env")
        return 2
    if not settings.admin_ids:
        LOGGER.warning(
            "ADMIN_IDS пуст: админ-панель и уведомления о заявках будут недоступны."
        )

    db = Database(settings)
    await db.init()
    bot = Bot(
        token=settings.bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dispatcher = build_dispatcher(settings, db)

    try:
        await set_commands(bot, settings)
        await bot.delete_webhook(drop_pending_updates=False)
        me = await bot.get_me()
        LOGGER.info("Бот @%s запущен. Администраторов: %s", me.username, len(settings.admin_ids))
        await dispatcher.start_polling(
            bot,
            allowed_updates=dispatcher.resolve_used_update_types(),
        )
    except TelegramAPIError:
        LOGGER.exception("Telegram API завершил работу с ошибкой")
        return 1
    finally:
        LOGGER.info("Остановка бота…")
        await db.close()
        await bot.session.close()
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(asyncio.run(main()))
    except KeyboardInterrupt:
        print("Остановлено пользователем.")
