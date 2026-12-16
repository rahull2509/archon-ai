"""Public interface for the audit module."""

from __future__ import annotations

import uuid
from typing import Any, Literal

from sqlalchemy.ext.asyncio import AsyncSession

from archon_api.core.logging import request_id_var
from archon_api.modules.audit.models import AuditEvent

ActorKind = Literal["user", "ai", "system", "api_key"]


async def record_audit_event(
    session: AsyncSession,
    *,
    org_id: uuid.UUID,
    actor_kind: ActorKind,
    action: str,
    resource_type: str,
    resource_id: str,
    actor_user_id: uuid.UUID | None = None,
    details: dict[str, Any] | None = None,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> AuditEvent:
    """Append an audit event inside the caller's active transaction."""
    event = AuditEvent(
        org_id=org_id,
        actor_user_id=actor_user_id,
        actor_kind=actor_kind,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        request_id=request_id_var.get(),
        ip_address=ip_address,
        user_agent=user_agent,
        details=details or {},
    )
    session.add(event)
    await session.flush()
    return event


__all__ = ["ActorKind", "record_audit_event"]
