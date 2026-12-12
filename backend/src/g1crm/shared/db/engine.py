"""Async SQLAlchemy engines, session factory and connection pool (LLD 1.2; R-10).

One ``Database`` object exists per API process. It is created in the application
lifespan and disposed at shutdown, which closes every pooled connection.

Creating an engine does not connect: the first connection is opened on first use,
so the API starts even when PostgreSQL is down (``/health/db`` then reports it).

Database identities (R-10): this module builds the API's ``crm_app`` engine. The
``crm_auth`` and ``crm_platform`` engines are built in ``auth_engine.py`` and
``platform_engine.py``, which only the identity and platform modules may import (C8).
Every engine is built by ``create_identity_engine``: ``hide_parameters=True`` and
``echo=False`` always (roadmap 4.1.7.1), and an ``application_name`` per identity.

The settings that hold each identity's credentials are not defined yet (RB-02). The
``crm_auth`` and ``crm_platform`` builders therefore take ``DatabaseCredentials`` from
their caller; the composition root supplies them once RB-02 names the settings.
"""

import asyncio
from dataclasses import dataclass
from enum import StrEnum
from typing import Final, Self

from pydantic import SecretStr
from sqlalchemy import URL, text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from g1crm.shared.errors import ExternalServiceError
from g1crm.shared.settings import Settings, is_administrative_db_user


class DbIdentity(StrEnum):
    """Login roles of the API process (LLD 2.5.1; R-10)."""

    APP = "crm_app"
    AUTH = "crm_auth"
    PLATFORM = "crm_platform"


APPLICATION_NAMES: Final = {
    DbIdentity.APP: "g1crm-api",
    DbIdentity.AUTH: "g1crm-api-auth",
    DbIdentity.PLATFORM: "g1crm-api-platform",
}
APPLICATION_NAME = APPLICATION_NAMES[DbIdentity.APP]


class DatabaseNotConfiguredError(ExternalServiceError):
    """Raised when database access is requested but no database is configured."""

    code = "external_service"


def build_database_url(settings: Settings) -> URL:
    """Build the connection URL from the separate settings.

    ``URL.create`` escapes every part, so special characters in the password are safe.
    The URL's string form hides the password (``***``).
    """
    if (
        settings.db_host is None
        or settings.db_name is None
        or settings.db_user is None
        or settings.db_password is None
    ):
        raise DatabaseNotConfiguredError("Database is not configured")
    return URL.create(
        drivername="postgresql+asyncpg",
        username=settings.db_user,
        password=settings.db_password.get_secret_value(),
        host=settings.db_host,
        port=settings.db_port,
        database=settings.db_name,
    )


@dataclass(frozen=True, slots=True)
class DatabaseCredentials:
    """One login identity's user name and password. The password never appears in repr."""

    user: str
    password: SecretStr

    def __post_init__(self) -> None:
        if not isinstance(self.user, str) or not self.user:
            raise ValueError("Database user must not be empty")
        if not isinstance(self.password, SecretStr) or not self.password.get_secret_value():
            raise ValueError("Database password must not be empty")
        if is_administrative_db_user(self.user):
            raise ValueError("Database user must be a dedicated application account")


def build_identity_url(settings: Settings, credentials: DatabaseCredentials) -> URL:
    """Connection URL for one identity: server and database from settings, login given."""
    if settings.db_host is None or settings.db_name is None:
        raise DatabaseNotConfiguredError("Database is not configured")
    return URL.create(
        drivername="postgresql+asyncpg",
        username=credentials.user,
        password=credentials.password.get_secret_value(),
        host=settings.db_host,
        port=settings.db_port,
        database=settings.db_name,
    )


def create_identity_engine(url: URL, identity: DbIdentity, settings: Settings) -> AsyncEngine:
    """The one place engines are created. Pool settings are the process's ``db_pool_*``."""
    return create_async_engine(
        url,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        pool_timeout=settings.db_pool_timeout_seconds,
        pool_recycle=settings.db_pool_recycle_seconds,
        pool_pre_ping=True,  # replace connections dropped by the server or a network device
        hide_parameters=True,  # never put bound values in error messages or logs
        echo=False,  # never log statements
        connect_args={
            "timeout": settings.db_connect_timeout_seconds,
            "server_settings": {"application_name": APPLICATION_NAMES[DbIdentity(identity)]},
        },
    )


def create_engine(settings: Settings) -> AsyncEngine:
    """The API's ``crm_app`` engine, from the existing ``G1CRM_DB_*`` settings."""
    return create_identity_engine(build_database_url(settings), DbIdentity.APP, settings)


def create_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, expire_on_commit=False, autoflush=False)


class Database:
    """The engine and session factory of one process."""

    def __init__(self, engine: AsyncEngine, *, health_timeout_seconds: float) -> None:
        self.engine = engine
        self.session_factory = create_session_factory(engine)
        self._health_timeout_seconds = health_timeout_seconds

    @classmethod
    def from_settings(cls, settings: Settings) -> Self:
        return cls(
            create_engine(settings),
            health_timeout_seconds=settings.db_health_timeout_seconds,
        )

    async def ping(self) -> None:
        """Run ``SELECT 1``. Raises on failure or when the time limit is exceeded."""
        async with asyncio.timeout(self._health_timeout_seconds):
            async with self.engine.connect() as connection:
                result = await connection.execute(text("SELECT 1"))
                if result.scalar_one() != 1:
                    raise RuntimeError("Unexpected result from SELECT 1")

    async def dispose(self) -> None:
        """Close every pooled connection. Called once, at application shutdown."""
        await self.engine.dispose()
