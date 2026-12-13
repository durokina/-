"""Administrator panel entry point and global cancel handler."""

from __future__ import annotations

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery

from admin.common import panel_text, show_panel
from database import Database
from keyboards.admin import admin_menu_kb
from services.ui import answer_callback, replace_with_text

router = Router(name="admin_panel")


@router.callback_query(F.data == "admin:panel")
async def admin_panel(callback: CallbackQuery, state: FSMContext, db: Database) -> None:
    await answer_callback(callback)
    await state.clear()
    await replace_with_text(callback, await panel_text(db), admin_menu_kb())


@router.callback_query(F.data == "admin:cancel")
async def admin_cancel(callback: CallbackQuery, state: FSMContext, db: Database) -> None:
    await answer_callback(callback, "Действие отменено")
    await state.clear()
    await show_panel(callback, db)
