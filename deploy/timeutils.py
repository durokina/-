"""Timezone helpers that also work on systems without the IANA database.

Windows installations of Python do not ship the ``tzdata`` package, so
``ZoneInfo("Europe/Moscow")`` would raise ``ZoneInfoNotFoundError``.  The
bot installs ``tzdata`` from ``requirements.txt``; this module additionally
keeps a safe fallback so the bot never crashes because of a timezone lookup.
"""

from __future__ import annotations

from datetime import timedelta, timezone, tzinfo
from zoneinfo import ZoneInfo

MOSCOW_OFFSET = timedelta(hours=3)


def resolve_timezone(name: str) -> tzinfo:
    try:
        return ZoneInfo(name)
    except Exception:  # ZoneInfoNotFoundError or a broken tzdata package
        return timezone(MOSCOW_OFFSET, name or "MSK")
