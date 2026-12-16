"""Identity provisioning, session tracking, and profile management."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from archon_api.core.auth import VerifiedToken
from archon_api.core.errors import ForbiddenError, NotFoundError, UnauthorizedError
from archon_api.modules.identity.models import Session, User, UserIdentity
from archon_api.modules.tenancy.models import Membership


@dataclass(frozen=True, slots=True)
class AuthenticatedUser:
    """Server-verified user identity resolved from a cryptographic OIDC token and DB lookup."""

    user_id: uuid.UUID
    email: str
    full_name: str | None
    default_org_id: uuid.UUID | None
    external_provider: str
    external_subject: str
    provider_session_id: str | None = None


def _extract_name(token: VerifiedToken) -> str | None:
    for key in ("name", "full_name"):
        val = token.claims.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()[:200]
    first = token.claims.get("given_name")
    last = token.claims.get("family_name")
    parts = [p.strip() for p in (first, last) if isinstance(p, str) and p.strip()]
    return " ".join(parts)[:200] if parts else None


def _extract_exp(token: VerifiedToken) -> datetime:
    raw_exp = token.claims.get("exp")
    if isinstance(raw_exp, (int, float)):
        return datetime.fromtimestamp(raw_exp, tz=UTC)
    return datetime.now(tz=UTC) + timedelta(hours=1)


async def resolve_or_provision_user(
    session: AsyncSession,
    token: VerifiedToken,
    *,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> AuthenticatedUser:
    """Resolve an authenticated OIDC subject to an ARCHON user, provisioning on first login."""
    identity = await session.scalar(
        select(UserIdentity).where(
            UserIdentity.provider == token.provider,
            UserIdentity.subject == token.subject,
        )
    )

    if identity is not None:
        user = await session.get(User, identity.user_id)
        if user is None:
            raise UnauthorizedError("Linked user account not found.", code="USER_NOT_FOUND")
        if not user.is_active:
            raise ForbiddenError("User account is deactivated.", code="USER_INACTIVE")
        if token.email and identity.email != token.email:
            identity.email = token.email
    else:
        if not token.email:
            raise UnauthorizedError(
                "Authentication token is missing a verified email claim required for provisioning.",
                code="EMAIL_CLAIM_REQUIRED",
            )
        user = await session.scalar(select(User).where(User.email == token.email))
        if user is not None:
            if not user.is_active:
                raise ForbiddenError("User account is deactivated.", code="USER_INACTIVE")
        else:
            user = User(email=token.email, full_name=_extract_name(token), is_active=True)
            session.add(user)
            await session.flush()

        identity = UserIdentity(
            user_id=user.id,
            provider=token.provider,
            subject=token.subject,
            email=token.email,
        )
        session.add(identity)
        await session.flush()

    raw_sid = token.claims.get("sid")
    provider_sid = raw_sid if isinstance(raw_sid, str) and raw_sid.strip() else None
    if provider_sid is not None:
        existing_session = await session.scalar(
            select(Session).where(
                Session.user_id == user.id,
                Session.provider_session_id == provider_sid,
            )
        )
        if existing_session is None:
            session.add(
                Session(
                    user_id=user.id,
                    provider_session_id=provider_sid,
                    ip_address=ip_address,
                    user_agent=user_agent[:512] if user_agent else None,
                    expires_at=_extract_exp(token),
                )
            )
        elif existing_session.revoked_at is not None:
            raise UnauthorizedError("Session has been revoked.", code="SESSION_REVOKED")

    await session.flush()
    return AuthenticatedUser(
        user_id=user.id,
        email=user.email,
        full_name=user.full_name,
        default_org_id=user.default_org_id,
        external_provider=identity.provider,
        external_subject=identity.subject,
        provider_session_id=provider_sid,
    )


async def get_user_record(session: AsyncSession, user_id: uuid.UUID) -> User:
    user = await session.get(User, user_id)
    if user is None:
        raise NotFoundError("User not found.", code="USER_NOT_FOUND")
    return user


async def update_user_profile(
    session: AsyncSession,
    *,
    user_id: uuid.UUID,
    full_name: str | None,
    default_org_id: uuid.UUID | None,
    set_full_name: bool,
    set_default_org: bool,
) -> User:
    """Update profile fields. Validates active org membership when setting ``default_org_id``."""
    user = await get_user_record(session, user_id)
    if set_full_name:
        user.full_name = full_name
    if set_default_org:
        if default_org_id is not None:
            membership = await session.scalar(
                select(Membership).where(
                    Membership.org_id == default_org_id,
                    Membership.user_id == user_id,
                    Membership.status == "active",
                )
            )
            if membership is None:
                raise ForbiddenError(
                    "Cannot set default organization without an active membership.",
                    code="ORG_MEMBERSHIP_REQUIRED",
                )
        user.default_org_id = default_org_id
    await session.flush()
    return user


async def list_user_sessions(session: AsyncSession, user_id: uuid.UUID) -> list[Session]:
    stmt = select(Session).where(Session.user_id == user_id).order_by(Session.created_at.desc()).limit(50)
    return list((await session.scalars(stmt)).all())
