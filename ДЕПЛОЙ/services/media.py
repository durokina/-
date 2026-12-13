"""Media helpers for premium photo cards and safe uploads."""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from pathlib import Path

from aiogram.types import FSInputFile

from config import BASE_DIR, Settings
from database import Database, MediaAsset

logger = logging.getLogger(__name__)

ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}


@dataclass(frozen=True)
class GalleryItem:
    source: str
    caption: str
    media_id: int | None = None
    uploaded: bool = False


def resolve_photo(settings: Settings, value: str | None) -> FSInputFile | str | None:
    if not value:
        return None
    if value.startswith(("http://", "https://")):
        return value
    path = Path(value)
    if not path.is_absolute():
        path = BASE_DIR / path
    if not path.exists() or not path.is_file():
        logger.warning("Photo file is missing: %s", path)
        return None
    return FSInputFile(path, filename=path.name)


def media_relative_path(path: Path) -> str:
    try:
        return path.resolve().relative_to(BASE_DIR.resolve()).as_posix()
    except ValueError:
        return path.as_posix()


def new_upload_path(settings: Settings, extension: str = ".jpg") -> Path:
    extension = extension.lower()
    if extension not in ALLOWED_EXTENSIONS:
        extension = ".jpg"
    directory = settings.uploads_dir
    directory.mkdir(parents=True, exist_ok=True)
    return directory / f"{uuid.uuid4().hex}{extension}"


def exceeds_upload_limit(settings: Settings, file_size: int | None) -> bool:
    """Check the Telegram-reported file size before downloading."""
    return bool(file_size and file_size > settings.max_upload_mb * 1024 * 1024)


def delete_uploaded_file(settings: Settings, relative_path: str) -> bool:
    """Delete a file only if it is inside our uploads directory."""
    path = Path(relative_path)
    if not path.is_absolute():
        path = BASE_DIR / path
    try:
        resolved = path.resolve()
        uploads = settings.uploads_dir.resolve()
        resolved.relative_to(uploads)
    except (ValueError, OSError):
        logger.warning("Refusing to delete file outside uploads: %s", relative_path)
        return False
    if resolved.is_file():
        try:
            resolved.unlink()
            return True
        except OSError:
            logger.exception("Could not delete media file %s", resolved)
    return False


async def gallery_items(db: Database, settings: Settings) -> list[GalleryItem]:
    from content import GALLERY_DEFAULTS

    items = [
        GalleryItem(source=f"media/{filename}", caption=caption, uploaded=False)
        for filename, caption in GALLERY_DEFAULTS
    ]
    uploaded: list[MediaAsset] = list(
        await db.list_media(section="gallery", limit=100)
    )
    for asset in uploaded:
        items.append(
            GalleryItem(
                source=asset.file_path,
                caption=asset.caption or "МСити | Business Club",
                media_id=asset.id,
                uploaded=True,
            )
        )
    return items
