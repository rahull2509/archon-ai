"""Async SQLAlchemy 2 engine, session factory, and database health/role verification."""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from archon_api.core.config import Settings


@dataclass(frozen=True, slots=True)
class DatabaseRoleInfo:
    """PostgreSQL role privilege attributes for the active connection."""

    role_name: str
    is_superuser: bool
    bypass_rls: bool


def create_db_engine(
    database_url: str,
    *,
    pool_size: int = 10,
    max_overflow: int = 20,
    pool_timeout_s: float = 10.0,
    connect_timeout_s: float = 5.0,
    command_timeout_s: float = 30.0,
    echo: bool = False,
) -> AsyncEngine:
    """Create a configured SQLAlchemy 2 AsyncEngine backed by asyncpg."""
    return create_async_engine(
        database_url,
        pool_size=pool_size,
        max_overflow=max_overflow,
        pool_timeout=pool_timeout_s,
        pool_pre_ping=True,
        echo=echo,
        connect_args={
            "timeout": connect_timeout_s,
            "command_timeout": command_timeout_s,
        },
    )


def create_runtime_engine(settings: Settings) -> AsyncEngine:
    """Create the runtime engine (MUST connect as least-privilege ``archon_app``)."""
    return create_db_engine(
        settings.database_url.get_secret_value(),
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        pool_timeout_s=settings.db_pool_timeout_s,
        connect_timeout_s=settings.db_connect_timeout_s,
        command_timeout_s=settings.db_command_timeout_s,
        echo=settings.db_echo,
    )


def create_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    """Build an async_sessionmaker with expire_on_commit=False for clean async access."""
    return async_sessionmaker(
        bind=engine,
        class_=AsyncSession,
        autoflush=False,
        expire_on_commit=False,
    )


async def check_db_ready(engine: AsyncEngine, *, timeout_s: float) -> tuple[bool, float, str | None]:
    """Execute ``SELECT 1`` with an explicit timeout. Returns (ok, latency_ms, error_summary)."""
    started = time.perf_counter()
    try:

        async def _probe() -> int | None:
            async with engine.connect() as conn:
                return int(await conn.scalar(text("SELECT 1")) or 0)

        value = await asyncio.wait_for(_probe(), timeout=timeout_s)
        latency_ms = round((time.perf_counter() - started) * 1000.0, 2)
        if value == 1:
            return True, latency_ms, None
        return False, latency_ms, "unexpected_probe_result"
    except TimeoutError:
        latency_ms = round((time.perf_counter() - started) * 1000.0, 2)
        return False, latency_ms, "timeout"
    except (SQLAlchemyError, OSError):
        latency_ms = round((time.perf_counter() - started) * 1000.0, 2)
        return False, latency_ms, "connection_error"


async def inspect_connection_role(engine: AsyncEngine) -> DatabaseRoleInfo:
    """Query PostgreSQL role flags for the current database user."""
    query = text("SELECT current_user, rolsuper, rolbypassrls FROM pg_roles WHERE rolname = current_user")
    async with engine.connect() as conn:
        row = (await conn.execute(query)).one()
    return DatabaseRoleInfo(
        role_name=str(row[0]),
        is_superuser=bool(row[1]),
        bypass_rls=bool(row[2]),
    )
