"""User-facing router assembly."""

from __future__ import annotations

from aiogram import Router

from handlers import applications, common, events


def build_user_router() -> Router:
    root = Router(name="user")
    root.include_router(common.router)
    root.include_router(events.router)
    root.include_router(applications.router)
    return root


__all__ = ["build_user_router"]
