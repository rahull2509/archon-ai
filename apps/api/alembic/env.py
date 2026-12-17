"""Async Alembic migration environment for ARCHON AI.

Role separation contract:
* Migrations MUST execute using ``ARCHON_MIGRATOR_DATABASE_URL`` (the ``archon_migrator``
  role, which owns schemas/tables and runs DDL).
* Runtime application code uses ``ARCHON_DATABASE_URL`` (``archon_app``, DML-only,
  ``NOBYPASSRLS``, non-owner).
* Alembic's version table is stored in ``platform.alembic_version`` so the ``public``
  schema remains locked down.
"""

from __future__ import annotations

import asyncio
import os
from logging.config import fileConfig

from alembic import context
from sqlalchemy import pool, text
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config

from archon_api.core.db.models_registry import get_target_metadata

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = get_target_metadata()

MANAGED_SCHEMAS = frozenset(
    {"identity", "tenancy", "project", "design", "revision", "ai", "platform", "audit"}
)
VERSION_TABLE_SCHEMA = "platform"


def _resolve_migrator_url() -> str:
    configured = config.get_main_option("sqlalchemy.url")
    if configured:
        return configured
    env_url = os.environ.get("ARCHON_MIGRATOR_DATABASE_URL", "").strip()
    if not env_url:
        raise RuntimeError(
            "ARCHON_MIGRATOR_DATABASE_URL must be set to run Alembic migrations "
            "(never run migrations with the runtime archon_app role)."
        )
    if not env_url.startswith("postgresql+asyncpg://"):
        raise RuntimeError("ARCHON_MIGRATOR_DATABASE_URL must use 'postgresql+asyncpg://'")
    return env_url


def _include_name(name: str | None, type_: str, _parent_names: dict[str, str | None]) -> bool:
    if type_ == "schema":
        return name in MANAGED_SCHEMAS
    return True


def run_migrations_offline() -> None:
    url = _resolve_migrator_url()
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        include_schemas=True,
        include_name=_include_name,
        version_table_schema=VERSION_TABLE_SCHEMA,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def _do_run_migrations(connection: Connection) -> None:
    # Ensure the schema holding alembic_version exists and is owned by archon_migrator.
    connection.execute(text(f"CREATE SCHEMA IF NOT EXISTS {VERSION_TABLE_SCHEMA}"))
    connection.commit()

    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        include_schemas=True,
        include_name=_include_name,
        version_table_schema=VERSION_TABLE_SCHEMA,
        compare_type=True,
        compare_server_default=True,
    )
    with context.begin_transaction():
        context.run_migrations()


async def _run_async_migrations() -> None:
    section = config.get_section(config.config_ini_section, {})
    section["sqlalchemy.url"] = _resolve_migrator_url()

    connectable = async_engine_from_config(
        section,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    async with connectable.connect() as connection:
        await connection.run_sync(_do_run_migrations)
    await connectable.dispose()


def run_migrations_online() -> None:
    asyncio.run(_run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
