"""Reusable aiogram filters."""

from __future__ import annotations

from aiogram.filters import BaseFilter
from aiogram.types import CallbackQuery, Message, TelegramObject


class IsAdmin(BaseFilter):
    async def __call__(self, event: TelegramObject, **_: object) -> bool:
        user = None
        if isinstance(event, (Message, CallbackQuery)):
            user = event.from_user
        else:
            user = getattr(event, "from_user", None)
        return bool(user and user.id in self.admin_ids)

    def __init__(self, admin_ids: tuple[int, ...]) -> None:
        self.admin_ids = admin_ids
