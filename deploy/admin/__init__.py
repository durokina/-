"""Administrator package: one guarded router for every admin section."""

from __future__ import annotations

from aiogram import Router

from admin import (
    applications,
    channel,
    content,
    events,
    media,
    news,
    panel,
    stats,
    users,
)
from filters import IsAdmin


def build_admin_router(admin_ids: tuple[int, ...]) -> Router:
    """Create an admin router protected by the configured Telegram IDs.

    The filter is applied to the root router observers, so updates from other
    users are not even propagated to the admin handlers.
    """
    root = Router(name="admin")
    root.callback_query.filter(IsAdmin(admin_ids))
    root.message.filter(IsAdmin(admin_ids))
    for module in (
        panel,
        content,
        channel,
        applications,
        users,
        media,
        events,
        news,
        stats,
    ):
        root.include_router(module.router)
    return root


__all__ = ["build_admin_router"]
