"""FastAPI authentication dependency for protected routes."""

from __future__ import annotations

from fastapi import Request

from archon_api.core.auth import AuthProvider
from archon_api.core.db.dependencies import get_session_factory
from archon_api.core.db.tenancy import unscoped_transaction
from archon_api.core.errors import ServiceUnavailableError, UnauthorizedError
from archon_api.modules.identity.service import AuthenticatedUser, resolve_or_provision_user


def _extract_bearer_token(request: Request) -> str:
    raw = request.headers.get("Authorization", "").strip()
    if not raw:
        raise UnauthorizedError("Missing Authorization header.", code="MISSING_AUTH_HEADER")
    scheme, _, token = raw.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise UnauthorizedError("Authorization header must use Bearer scheme.", code="INVALID_AUTH_HEADER")
    return token.strip()


async def get_current_user(request: Request) -> AuthenticatedUser:
    """Verify the Bearer JWT via the configured AuthProvider and resolve/provision the DB user."""
    cached: AuthenticatedUser | None = getattr(request.state, "authenticated_user", None)
    if cached is not None:
        return cached

    token = _extract_bearer_token(request)
    auth_provider: AuthProvider | None = getattr(request.app.state, "auth_provider", None)
    if auth_provider is None:
        raise ServiceUnavailableError(
            "Authentication provider is not configured on this server.",
            code="AUTH_PROVIDER_NOT_CONFIGURED",
        )

    verified = await auth_provider.verify_token(token)
    session_factory = get_session_factory(request)
    client_ip = request.client.host if request.client else None
    user_agent = request.headers.get("User-Agent")

    async with unscoped_transaction(session_factory) as session:
        user = await resolve_or_provision_user(
            session,
            verified,
            ip_address=client_ip,
            user_agent=user_agent,
        )

    request.state.authenticated_user = user
    return user
