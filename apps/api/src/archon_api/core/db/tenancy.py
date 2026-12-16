"""Request- and transaction-scoped tenant context for PostgreSQL Row-Level Security.

Security contract:
* Every tenant-scoped DB operation runs inside an explicit transaction where
  ``SET LOCAL app.org_id`` (via parameterized ``set_config(..., true)``) is bound
  to the verified tenant UUID.
* Because ``set_config(..., true)`` is transaction-local (identical to ``SET LOCAL``),
  the setting is automatically cleared when the transaction commits or rolls back,
  preventing tenant leakage across pooled connections.
* If no tenant context is set, PostgreSQL RLS policies evaluate
  ``platform.current_org_id()`` as ``NULL`` and fail closed (zero rows visible,
  inserts/updates/deletes rejected).
"""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from archon_api.core.errors import TenantContextRequiredError
from archon_api.core.logging import org_id_var

APP_ORG_ID_SETTING = "app.org_id"
APP_USER_ID_SETTING = "app.user_id"


@dataclass(frozen=True, slots=True)
class TenantContext:
    """Verified tenant identity bound to a single request or background job."""

    org_id: uuid.UUID
    user_id: uuid.UUID | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.org_id, uuid.UUID):
            raise TypeError("TenantContext.org_id must be a uuid.UUID")
        if self.user_id is not None and not isinstance(self.user_id, uuid.UUID):
            raise TypeError("TenantContext.user_id must be a uuid.UUID or None")


async def set_tenant_context(session: AsyncSession, ctx: TenantContext) -> None:
    """Bind ``app.org_id`` (and optional ``app.user_id``) locally to the current transaction.

    Raises ``RuntimeError`` if no transaction is active, because transaction-local
    GUC settings would otherwise not apply as intended.
    """
    if not session.in_transaction():
        raise RuntimeError("set_tenant_context must be called inside an active database transaction.")
    await session.execute(
        text("SELECT set_config(:setting_name, :setting_val, true)"),
        {"setting_name": APP_ORG_ID_SETTING, "setting_val": str(ctx.org_id)},
    )
    if ctx.user_id is not None:
        await session.execute(
            text("SELECT set_config(:setting_name, :setting_val, true)"),
            {"setting_name": APP_USER_ID_SETTING, "setting_val": str(ctx.user_id)},
        )


async def clear_tenant_context(session: AsyncSession) -> None:
    """Explicitly clear transaction-local tenant settings (evaluates to NULL in RLS)."""
    if not session.in_transaction():
        raise RuntimeError("clear_tenant_context must be called inside an active database transaction.")
    await session.execute(
        text("SELECT set_config(:org_key, '', true), set_config(:user_key, '', true)"),
        {"org_key": APP_ORG_ID_SETTING, "user_key": APP_USER_ID_SETTING},
    )


@asynccontextmanager
async def tenant_transaction(
    session_factory: async_sessionmaker[AsyncSession],
    ctx: TenantContext | None,
) -> AsyncIterator[AsyncSession]:
    """Open an ``AsyncSession`` with an active transaction bound to ``ctx``.

    * Rejects ``ctx is None`` immediately with :class:`TenantContextRequiredError`.
    * Binds ``org_id_var`` for structured logging within the block.
    * Commits on normal exit and rolls back on any exception (never swallowing errors).
    """
    if ctx is None:
        raise TenantContextRequiredError(
            "A verified organization context is required for this database operation."
        )
    log_token = org_id_var.set(str(ctx.org_id))
    try:
        async with session_factory() as session, session.begin():
            await set_tenant_context(session, ctx)
            yield session
    finally:
        org_id_var.reset(log_token)


@asynccontextmanager
async def unscoped_transaction(
    session_factory: async_sessionmaker[AsyncSession],
) -> AsyncIterator[AsyncSession]:
    """Open a transaction with NO tenant context (for global identity tables or fail-closed checks).

    Tenant-scoped RLS tables will fail closed (zero rows visible, writes denied).
    """
    async with session_factory() as session, session.begin():
        yield session


@asynccontextmanager
async def user_scoped_transaction(
    session_factory: async_sessionmaker[AsyncSession],
    user_id: uuid.UUID,
) -> AsyncIterator[AsyncSession]:
    """Open a transaction with ONLY ``app.user_id`` bound locally (``app.org_id`` remains unset).

    Used strictly for authenticated cross-org discovery (e.g. ``GET /v1/orgs`` or
    verifying an authenticated user's membership in a target organization) where
    PostgreSQL RLS policies restrict visibility to ``user_id = platform.current_user_id()``.
    """
    if not isinstance(user_id, uuid.UUID):
        raise TypeError("user_id must be a uuid.UUID")
    async with session_factory() as session, session.begin():
        await session.execute(
            text("SELECT set_config(:user_key, :user_val, true), set_config(:org_key, '', true)"),
            {"user_key": APP_USER_ID_SETTING, "user_val": str(user_id), "org_key": APP_ORG_ID_SETTING},
        )
        yield session


@asynccontextmanager
async def invitation_lookup_transaction(
    session_factory: async_sessionmaker[AsyncSession],
    token_hash: str,
) -> AsyncIterator[AsyncSession]:
    """Open a transaction scoped strictly to a single invitation token hash for acceptance lookup."""
    if not token_hash:
        raise ValueError("token_hash must be non-empty")
    async with session_factory() as session, session.begin():
        await session.execute(
            text(
                "SELECT set_config('app.invitation_token_hash', :tok, true), set_config(:org_key, '', true)"
            ),
            {"tok": token_hash, "org_key": APP_ORG_ID_SETTING},
        )
        yield session
