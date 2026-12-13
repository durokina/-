"""Create a consistent SQLite backup without stopping the bot.

Run from the project root:
    python deploy/backup_db.py

Keeps the last 14 backups in data/backups/.
"""

from __future__ import annotations

import sqlite3
import sys
from datetime import datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from config import Settings  # noqa: E402

BACKUPS_TO_KEEP = 14


def sqlite_path_from_url(database_url: str) -> Path | None:
    prefix = "sqlite+aiosqlite:///"
    if not database_url.startswith(prefix):
        return None
    raw = database_url[len(prefix) :]
    path = Path(raw)
    if not path.is_absolute():
        path = BASE_DIR / path
    return path


def main() -> int:
    settings = Settings.from_env()
    source = sqlite_path_from_url(settings.database_url)
    if source is None:
        print("DATABASE_URL указывает не на SQLite. Используйте pg_dump для PostgreSQL.")
        return 1
    if not source.exists():
        print(f"Файл базы не найден: {source}")
        return 1

    settings.data_dir.mkdir(parents=True, exist_ok=True)
    backups_dir = settings.data_dir / "backups"
    backups_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    target = backups_dir / f"mcity-{stamp}.db"

    with sqlite3.connect(source) as source_connection:
        with sqlite3.connect(target) as target_connection:
            source_connection.backup(target_connection)

    backups = sorted(backups_dir.glob("mcity-*.db"), key=lambda p: p.stat().st_mtime)
    for old in backups[:-BACKUPS_TO_KEEP]:
        old.unlink(missing_ok=True)

    size_kb = target.stat().st_size / 1024
    print(f"Бэкап создан: {target} ({size_kb:.0f} КБ)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
