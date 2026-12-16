"""FastAPI dependency providers for database sessions and request-scoped tenant context."""

from __future__ import annotations

from collections.abc import AsyncIterator

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from archon_api.core.db.tenancy import TenantContext, tenant_transaction, unscoped_transaction
from archon_api.core.errors import ServiceUnavailableError, TenantContextRequiredError


def get_session_factory(request: Request) -> async_sessionmaker[AsyncSession]:
    factory: async_sessionmaker[AsyncSession] | None = getattr(request.app.state, "session_factory", None)
    if factory is None:
        raise ServiceUnavailableError(
            "Database session factory is not initialized.",
            code="DATABASE_NOT_INITIALIZED",
        )
    return factory


def get_request_tenant_context(request: Request) -> TenantContext:
    """Return the verified TenantContext bound by authentication/tenancy middleware or dependencies.

    Never reads raw unverified headers. Fails closed with 403 TENANT_CONTEXT_REQUIRED
    if no verified TenantContext is present on ``request.state``.
    """
    ctx: TenantContext | None = getattr(request.state, "tenant_context", None)
    if not isinstance(ctx, TenantContext):
        raise TenantContextRequiredError("Request does not carry a verified organization tenant context.")
    return ctx


async def get_tenant_db_session(request: Request) -> AsyncIterator[AsyncSession]:
    """FastAPI dependency yielding a transaction-scoped, RLS-bound ``AsyncSession``."""
    factory = get_session_factory(request)
    ctx = get_request_tenant_context(request)
    async with tenant_transaction(factory, ctx) as session:
        yield session


async def get_unscoped_db_session(request: Request) -> AsyncIterator[AsyncSession]:
    """FastAPI dependency yielding an unscoped ``AsyncSession`` (global identity tables only)."""
    factory = get_session_factory(request)
    async with unscoped_transaction(factory) as session:
        yield session
