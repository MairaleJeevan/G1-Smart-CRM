"""Async SQLAlchemy engine, session factory and connection pool.

One ``Database`` object exists per API process. It is created in the application
lifespan and disposed at shutdown, which closes every pooled connection.

Creating the engine does not connect: the first connection is opened on first use,
so the API starts even when PostgreSQL is down (``/health/db`` then reports it).

Not in this step (pending LLD Section 2 approval): the separate database identities
(``crm_app``, ``crm_auth``, ``crm_platform``, ...), the tenant context
(``app.org_id``) and row-level security.
"""

import asyncio
from typing import Self

from sqlalchemy import URL, text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from g1crm.shared.errors import ExternalServiceError
from g1crm.shared.settings import Settings

APPLICATION_NAME = "g1crm-api"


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


def create_engine(settings: Settings) -> AsyncEngine:
    return create_async_engine(
        build_database_url(settings),
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        pool_timeout=settings.db_pool_timeout_seconds,
        pool_recycle=settings.db_pool_recycle_seconds,
        pool_pre_ping=True,  # replace connections dropped by the server or a network device
        hide_parameters=True,  # never put bound values in error messages or logs
        connect_args={
            "timeout": settings.db_connect_timeout_seconds,
            "server_settings": {"application_name": APPLICATION_NAME},
        },
    )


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
