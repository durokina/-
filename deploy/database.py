"""Async database layer.

SQLAlchemy 2 is used on purpose: the initial installation runs on SQLite
(aiosqlite), while switching DATABASE_URL to PostgreSQL (asyncpg) only requires
changing the connection string and installing the optional driver dependency.
All table access lives in this module, so handlers stay storage-agnostic.
"""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime, time, timedelta
from typing import Any, Sequence

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    event,
    func,
    select,
)
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncAttrs, AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from config import Settings
from content import APPLICATION_STATUS_LABELS, DEFAULT_EVENTS, DEFAULT_SETTINGS
from timeutils import resolve_timezone


def utc_now() -> datetime:
    """Naive UTC timestamp used consistently inside the database."""
    return datetime.now(UTC).replace(tzinfo=None)


def as_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def make_fingerprint(*values: str | None) -> str:
    normalized = "|".join((value or "").strip().casefold() for value in values)
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


class Base(AsyncAttrs, DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    telegram_id: Mapped[int] = mapped_column(BigInteger, unique=True, index=True)
    username: Mapped[str | None] = mapped_column(String(64), nullable=True)
    first_name: Mapped[str] = mapped_column(String(128), default="")
    last_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    language_code: Mapped[str | None] = mapped_column(String(16), nullable=True)
    is_blocked: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)


class Application(Base):
    __tablename__ = "applications"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(BigInteger, index=True)
    username: Mapped[str | None] = mapped_column(String(64), nullable=True)
    name: Mapped[str] = mapped_column(String(120))
    contact: Mapped[str] = mapped_column(String(150))
    phone: Mapped[str | None] = mapped_column(String(40), nullable=True)
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    kind: Mapped[str] = mapped_column(String(32), default="founder", index=True)
    subject: Mapped[str | None] = mapped_column(String(180), nullable=True)
    status: Mapped[str] = mapped_column(String(24), default="new", index=True)
    fingerprint: Mapped[str] = mapped_column(String(64), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now, index=True)


class ClubEvent(Base):
    __tablename__ = "events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(180))
    category: Mapped[str] = mapped_column(String(60), default="Деловая встреча")
    description: Mapped[str] = mapped_column(Text)
    event_date: Mapped[datetime] = mapped_column(DateTime, index=True)
    location: Mapped[str] = mapped_column(String(180), default="Москва")
    photo_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)


class EventRegistration(Base):
    __tablename__ = "event_registrations"
    __table_args__ = (UniqueConstraint("event_id", "user_id", name="uq_event_user"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    event_id: Mapped[int] = mapped_column(
        ForeignKey("events.id", ondelete="CASCADE"), index=True
    )
    user_id: Mapped[int] = mapped_column(BigInteger, index=True)
    username: Mapped[str | None] = mapped_column(String(64), nullable=True)
    name: Mapped[str] = mapped_column(String(120))
    contact: Mapped[str] = mapped_column(String(150))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now, index=True)


class MediaAsset(Base):
    __tablename__ = "media_assets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    section: Mapped[str] = mapped_column(String(32), default="gallery", index=True)
    file_path: Mapped[str] = mapped_column(String(500))
    caption: Mapped[str | None] = mapped_column(String(300), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)


class Setting(Base):
    __tablename__ = "settings"

    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    value: Mapped[str] = mapped_column(Text, default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now, onupdate=utc_now)


class Database:
    """Small repository facade used by all handlers."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.engine: Any = None
        self.session_factory: async_sessionmaker[AsyncSession] | None = None

    # ------------------------------------------------------------------ setup
    async def init(self) -> None:
        self.settings.ensure_directories()
        connect_args: dict[str, Any] = {}
        kwargs: dict[str, Any] = {"echo": False, "pool_pre_ping": True}
        if self.settings.is_sqlite:
            connect_args["check_same_thread"] = False
        self.engine = create_async_engine(
            self.settings.database_url, connect_args=connect_args, **kwargs
        )

        if self.settings.is_sqlite:
            @event.listens_for(self.engine.sync_engine, "connect")
            def _set_sqlite_pragma(dbapi_connection: Any, _: Any) -> None:
                cursor = dbapi_connection.cursor()
                cursor.execute("PRAGMA foreign_keys=ON")
                cursor.execute("PRAGMA journal_mode=WAL")
                cursor.close()

        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        self.session_factory = async_sessionmaker(
            self.engine, class_=AsyncSession, expire_on_commit=False
        )
        await self._seed()

    async def close(self) -> None:
        if self.engine is not None:
            await self.engine.dispose()

    @property
    def session(self) -> async_sessionmaker[AsyncSession]:
        if self.session_factory is None:
            raise RuntimeError("Database.init() has not been called")
        return self.session_factory

    async def _seed(self) -> None:
        async with self.session() as session:
            existing = set(
                (
                    await session.execute(select(Setting.key))
                ).scalars().all()
            )
            env_defaults = {
                "channel_id": self.settings.channel_id,
                "channel_url": self.settings.channel_url,
                "support_telegram": self.settings.support_telegram,
                "contact_phone": self.settings.contact_phone,
                "contact_email": self.settings.contact_email,
                "contact_address": self.settings.contact_address,
                "contact_website": self.settings.contact_website,
            }
            for key, value in {**DEFAULT_SETTINGS, **env_defaults}.items():
                if key not in existing:
                    session.add(Setting(key=key, value=value or ""))
            await session.commit()

            seeded = await session.get(Setting, "seeded_default_events")
            if seeded is None:
                session.add(Setting(key="seeded_default_events", value="1"))
                await session.commit()
                result = await session.execute(select(func.count()).select_from(ClubEvent))
                if (result.scalar_one() or 0) == 0:
                    await self._create_default_events(session)

    async def _create_default_events(self, session: AsyncSession) -> None:
        tz = resolve_timezone(self.settings.timezone)
        now_local = datetime.now(tz)
        for item in DEFAULT_EVENTS:
            local_dt = datetime.combine(
                (now_local + timedelta(days=int(item["days"]))).date(),
                time(int(item["hour"]), int(item["minute"])),
                tzinfo=tz,
            )
            session.add(
                ClubEvent(
                    title=str(item["title"]),
                    category=str(item["category"]),
                    description=str(item["description"]),
                    event_date=local_dt.astimezone(UTC).replace(tzinfo=None),
                    location=str(item["location"]),
                    photo_path=f"media/{item['image']}",
                    is_active=True,
                )
            )
        await session.commit()

    # ------------------------------------------------------------------ users
    async def upsert_user(
        self,
        telegram_id: int,
        username: str | None,
        first_name: str | None,
        last_name: str | None,
        language_code: str | None,
    ) -> User:
        async with self.session() as session:
            user = (
                await session.execute(select(User).where(User.telegram_id == telegram_id))
            ).scalar_one_or_none()
            now = utc_now()
            if user is None:
                user = User(
                    telegram_id=telegram_id,
                    username=username,
                    first_name=first_name or "",
                    last_name=last_name,
                    language_code=language_code,
                    created_at=now,
                    last_seen_at=now,
                )
                session.add(user)
            else:
                user.username = username
                user.first_name = first_name or user.first_name
                user.last_name = last_name
                user.language_code = language_code
                user.last_seen_at = now
            await session.commit()
            await session.refresh(user)
            return user

    async def get_user(self, telegram_id: int) -> User | None:
        async with self.session() as session:
            return (
                await session.execute(select(User).where(User.telegram_id == telegram_id))
            ).scalar_one_or_none()

    async def count_users(self) -> int:
        async with self.session() as session:
            return int(
                (await session.execute(select(func.count()).select_from(User))).scalar_one()
            )

    async def count_active_users(self, days: int = 7) -> int:
        since = utc_now() - timedelta(days=days)
        async with self.session() as session:
            return int(
                (
                    await session.execute(
                        select(func.count()).select_from(User).where(User.last_seen_at >= since)
                    )
                ).scalar_one()
            )

    async def list_users(self, offset: int, limit: int) -> Sequence[tuple[User, int]]:
        async with self.session() as session:
            rows = (
                await session.execute(
                    select(User, func.count(Application.id))
                    .outerjoin(Application, Application.user_id == User.telegram_id)
                    .group_by(User.id)
                    .order_by(User.created_at.desc())
                    .offset(offset)
                    .limit(limit)
                )
            ).all()
            return [(row[0], int(row[1])) for row in rows]

    async def get_user_details(self, telegram_id: int) -> tuple[User, int, int] | None:
        async with self.session() as session:
            user = (
                await session.execute(select(User).where(User.telegram_id == telegram_id))
            ).scalar_one_or_none()
            if user is None:
                return None
            apps = int(
                (
                    await session.execute(
                        select(func.count())
                        .select_from(Application)
                        .where(Application.user_id == telegram_id)
                    )
                ).scalar_one()
            )
            regs = int(
                (
                    await session.execute(
                        select(func.count())
                        .select_from(EventRegistration)
                        .where(EventRegistration.user_id == telegram_id)
                    )
                ).scalar_one()
            )
            return user, apps, regs

    async def all_user_ids(self) -> list[int]:
        async with self.session() as session:
            return list(
                (await session.execute(select(User.telegram_id))).scalars().all()
            )

    async def mark_user_blocked(self, telegram_id: int, blocked: bool = True) -> None:
        async with self.session() as session:
            user = (
                await session.execute(select(User).where(User.telegram_id == telegram_id))
            ).scalar_one_or_none()
            if user is not None:
                user.is_blocked = blocked
                await session.commit()

    # ----------------------------------------------------------- applications
    async def create_application(
        self,
        *,
        user_id: int,
        username: str | None,
        name: str,
        contact: str,
        phone: str | None,
        comment: str | None,
        kind: str,
        subject: str | None,
        fingerprint: str,
    ) -> Application:
        async with self.session() as session:
            application = Application(
                user_id=user_id,
                username=username,
                name=name,
                contact=contact,
                phone=phone,
                comment=comment,
                kind=kind,
                subject=subject,
                status="new",
                fingerprint=fingerprint,
                created_at=utc_now(),
            )
            session.add(application)
            await session.commit()
            await session.refresh(application)
            return application

    async def find_recent_duplicate(
        self, user_id: int, kind: str, fingerprint: str, minutes: int
    ) -> Application | None:
        since = utc_now() - timedelta(minutes=minutes)
        async with self.session() as session:
            return (
                await session.execute(
                    select(Application)
                    .where(
                        Application.user_id == user_id,
                        Application.kind == kind,
                        Application.fingerprint == fingerprint,
                        Application.created_at >= since,
                    )
                    .order_by(Application.created_at.desc())
                    .limit(1)
                )
            ).scalar_one_or_none()

    async def get_application(self, application_id: int) -> Application | None:
        async with self.session() as session:
            return await session.get(Application, application_id)

    async def list_applications(
        self, offset: int, limit: int, status: str | None = None
    ) -> Sequence[Application]:
        async with self.session() as session:
            stmt = select(Application).order_by(Application.created_at.desc())
            if status:
                stmt = stmt.where(Application.status == status)
            return (
                await session.execute(stmt.offset(offset).limit(limit))
            ).scalars().all()

    async def count_applications(self, status: str | None = None) -> int:
        async with self.session() as session:
            stmt = select(func.count()).select_from(Application)
            if status:
                stmt = stmt.where(Application.status == status)
            return int((await session.execute(stmt)).scalar_one())

    async def all_applications(self) -> Sequence[Application]:
        async with self.session() as session:
            return (
                await session.execute(
                    select(Application).order_by(Application.created_at.desc())
                )
            ).scalars().all()

    async def update_application_status(self, application_id: int, status: str) -> bool:
        if status not in APPLICATION_STATUS_LABELS:
            return False
        async with self.session() as session:
            application = await session.get(Application, application_id)
            if application is None:
                return False
            application.status = status
            await session.commit()
            return True

    # ----------------------------------------------------------------- events
    async def create_event(
        self,
        *,
        title: str,
        category: str,
        description: str,
        event_date: datetime,
        location: str,
        photo_path: str | None,
    ) -> ClubEvent:
        async with self.session() as session:
            club_event = ClubEvent(
                title=title,
                category=category,
                description=description,
                event_date=event_date,
                location=location,
                photo_path=photo_path,
                is_active=True,
                created_at=utc_now(),
            )
            session.add(club_event)
            await session.commit()
            await session.refresh(club_event)
            return club_event

    async def get_event(self, event_id: int) -> ClubEvent | None:
        async with self.session() as session:
            return await session.get(ClubEvent, event_id)

    async def list_events(
        self,
        *,
        offset: int = 0,
        limit: int = 10,
        upcoming: bool = True,
        active_only: bool = True,
    ) -> Sequence[ClubEvent]:
        async with self.session() as session:
            stmt = select(ClubEvent)
            if active_only:
                stmt = stmt.where(ClubEvent.is_active.is_(True))
            if upcoming:
                stmt = stmt.where(ClubEvent.event_date >= utc_now())
                stmt = stmt.order_by(ClubEvent.event_date.asc())
            else:
                stmt = stmt.order_by(ClubEvent.event_date.desc())
            return (
                await session.execute(stmt.offset(offset).limit(limit))
            ).scalars().all()

    async def all_events_admin(self) -> Sequence[tuple[ClubEvent, int]]:
        async with self.session() as session:
            rows = (
                await session.execute(
                    select(ClubEvent, func.count(EventRegistration.id))
                    .outerjoin(EventRegistration, EventRegistration.event_id == ClubEvent.id)
                    .group_by(ClubEvent.id)
                    .order_by(ClubEvent.event_date.desc())
                )
            ).all()
            return [(row[0], int(row[1])) for row in rows]

    async def count_upcoming_events(self) -> int:
        async with self.session() as session:
            return int(
                (
                    await session.execute(
                        select(func.count())
                        .select_from(ClubEvent)
                        .where(
                            ClubEvent.is_active.is_(True),
                            ClubEvent.event_date >= utc_now(),
                        )
                    )
                ).scalar_one()
            )

    async def set_event_active(self, event_id: int, active: bool) -> bool:
        async with self.session() as session:
            club_event = await session.get(ClubEvent, event_id)
            if club_event is None:
                return False
            club_event.is_active = active
            await session.commit()
            return True

    async def delete_event(self, event_id: int) -> ClubEvent | None:
        async with self.session() as session:
            club_event = await session.get(ClubEvent, event_id)
            if club_event is None:
                return None
            await session.delete(club_event)
            await session.commit()
            return club_event

    async def has_registration(self, event_id: int, user_id: int) -> bool:
        async with self.session() as session:
            count = (
                await session.execute(
                    select(func.count())
                    .select_from(EventRegistration)
                    .where(
                        EventRegistration.event_id == event_id,
                        EventRegistration.user_id == user_id,
                    )
                )
            ).scalar_one()
            return int(count) > 0

    async def create_registration(
        self,
        *,
        event_id: int,
        user_id: int,
        username: str | None,
        name: str,
        contact: str,
    ) -> EventRegistration | None:
        async with self.session() as session:
            registration = EventRegistration(
                event_id=event_id,
                user_id=user_id,
                username=username,
                name=name,
                contact=contact,
                created_at=utc_now(),
            )
            session.add(registration)
            try:
                await session.commit()
            except IntegrityError:
                await session.rollback()
                return None
            await session.refresh(registration)
            return registration

    async def list_registrations(self, event_id: int) -> Sequence[EventRegistration]:
        async with self.session() as session:
            return (
                await session.execute(
                    select(EventRegistration)
                    .where(EventRegistration.event_id == event_id)
                    .order_by(EventRegistration.created_at.asc())
                )
            ).scalars().all()

    async def count_registrations(self, event_id: int | None = None) -> int:
        async with self.session() as session:
            stmt = select(func.count()).select_from(EventRegistration)
            if event_id is not None:
                stmt = stmt.where(EventRegistration.event_id == event_id)
            return int((await session.execute(stmt)).scalar_one())

    # ---------------------------------------------------------------- settings
    async def get_setting(self, key: str, default: str = "") -> str:
        async with self.session() as session:
            setting = await session.get(Setting, key)
            return setting.value if setting is not None else default

    async def get_settings(self, keys: Sequence[str]) -> dict[str, str]:
        async with self.session() as session:
            rows = (
                await session.execute(select(Setting).where(Setting.key.in_(list(keys))))
            ).scalars().all()
            return {row.key: row.value for row in rows}

    async def set_setting(self, key: str, value: str) -> None:
        async with self.session() as session:
            setting = await session.get(Setting, key)
            if setting is None:
                session.add(Setting(key=key, value=value, updated_at=utc_now()))
            else:
                setting.value = value
                setting.updated_at = utc_now()
            await session.commit()

    # ------------------------------------------------------------------- media
    async def add_media(self, section: str, file_path: str, caption: str | None = None) -> MediaAsset:
        async with self.session() as session:
            asset = MediaAsset(
                section=section,
                file_path=file_path,
                caption=caption,
                created_at=utc_now(),
            )
            session.add(asset)
            await session.commit()
            await session.refresh(asset)
            return asset

    async def list_media(
        self, section: str | None = None, offset: int = 0, limit: int = 50
    ) -> Sequence[MediaAsset]:
        async with self.session() as session:
            stmt = select(MediaAsset).order_by(MediaAsset.created_at.desc())
            if section:
                stmt = stmt.where(MediaAsset.section == section)
            return (
                await session.execute(stmt.offset(offset).limit(limit))
            ).scalars().all()

    async def count_media(self, section: str | None = None) -> int:
        async with self.session() as session:
            stmt = select(func.count()).select_from(MediaAsset)
            if section:
                stmt = stmt.where(MediaAsset.section == section)
            return int((await session.execute(stmt)).scalar_one())

    async def get_media(self, media_id: int) -> MediaAsset | None:
        async with self.session() as session:
            return await session.get(MediaAsset, media_id)

    async def delete_media(self, media_id: int) -> MediaAsset | None:
        async with self.session() as session:
            asset = await session.get(MediaAsset, media_id)
            if asset is None:
                return None
            await session.delete(asset)
            await session.commit()
            return asset

    # ------------------------------------------------------------------- stats
    async def get_stats(self) -> dict[str, int]:
        tz = resolve_timezone(self.settings.timezone)
        now_local = datetime.now(tz)
        start_today_local = now_local.replace(hour=0, minute=0, second=0, microsecond=0)
        start_today = start_today_local.astimezone(UTC).replace(tzinfo=None)
        week_ago = utc_now() - timedelta(days=7)
        async with self.session() as session:
            async def count(model: Any, *conditions: Any) -> int:
                stmt = select(func.count()).select_from(model)
                if conditions:
                    stmt = stmt.where(*conditions)
                return int((await session.execute(stmt)).scalar_one())

            return {
                "users": await count(User),
                "users_today": await count(User, User.created_at >= start_today),
                "users_week": await count(User, User.last_seen_at >= week_ago),
                "applications": await count(Application),
                "applications_new": await count(Application, Application.status == "new"),
                "applications_today": await count(Application, Application.created_at >= start_today),
                "events": await count(ClubEvent),
                "events_upcoming": await count(
                    ClubEvent,
                    ClubEvent.is_active.is_(True),
                    ClubEvent.event_date >= utc_now(),
                ),
                "registrations": await count(EventRegistration),
                "registrations_today": await count(
                    EventRegistration, EventRegistration.created_at >= start_today
                ),
                "media": await count(MediaAsset),
            }
