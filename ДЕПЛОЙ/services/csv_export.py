"""CSV export for administrators."""

from __future__ import annotations

import csv
from datetime import datetime
from pathlib import Path

from config import Settings
from content import APPLICATION_KIND_LABELS, APPLICATION_STATUS_LABELS
from database import Application
from services.validation import format_datetime


def export_applications_csv(
    settings: Settings, applications: list[Application] | tuple[Application, ...]
) -> Path:
    settings.ensure_directories()
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = settings.data_dir / "exports" / f"mcity_applications_{stamp}.csv"
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle, delimiter=";")
        writer.writerow(
            [
                "ID",
                "Дата и время (МСК)",
                "Тип",
                "Статус",
                "Имя",
                "Контакт",
                "Телефон",
                "Комментарий",
                "Telegram ID пользователя",
                "Username",
                "Тема",
            ]
        )
        for app in applications:
            writer.writerow(
                [
                    app.id,
                    format_datetime(app.created_at, settings.timezone),
                    APPLICATION_KIND_LABELS.get(app.kind, app.kind),
                    APPLICATION_STATUS_LABELS.get(app.status, app.status),
                    app.name,
                    app.contact,
                    app.phone or "",
                    (app.comment or "").replace("\n", " "),
                    app.user_id,
                    f"@{app.username}" if app.username else "",
                    app.subject or "",
                ]
            )
    return path
