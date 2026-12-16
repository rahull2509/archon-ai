"""SQLAlchemy ORM model for the append-only, monthly range-partitioned ``audit.events`` table."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Text, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from archon_api.core.db.base import Base, utcnow
from archon_api.core.ids import new_uuid7


class AuditEvent(Base):
    """Immutable tenant-scoped audit log event.

    Enforced append-only at the database layer via:
    1. ``archon_app`` receives ``SELECT, INSERT`` only (no ``UPDATE``/``DELETE``).
    2. ``BEFORE UPDATE OR DELETE`` trigger raises SQLSTATE 42501.
    3. ``FORCE ROW LEVEL SECURITY`` enforces ``org_id = platform.current_org_id()``.
    """

    __tablename__ = "events"
    __table_args__ = (
        CheckConstraint(
            "actor_kind IN ('user', 'ai', 'system', 'api_key')",
            name="events_actor_kind",
        ),
        Index("ix_events_org_id_created_at", "org_id", "created_at"),
        Index("ix_events_org_id_resource", "org_id", "resource_type", "resource_id"),
        {"schema": "audit", "postgresql_partition_by": "RANGE (created_at)"},
    )

    id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=new_uuid7)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        primary_key=True,
        nullable=False,
        default=utcnow,
        server_default=func.now(),
    )
    org_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("tenancy.organizations.id", ondelete="RESTRICT"),
        nullable=False,
    )
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("identity.users.id", ondelete="SET NULL"),
        nullable=True,
    )
    actor_kind: Mapped[str] = mapped_column(Text, nullable=False)
    action: Mapped[str] = mapped_column(Text, nullable=False)
    resource_type: Mapped[str] = mapped_column(Text, nullable=False)
    resource_id: Mapped[str] = mapped_column(Text, nullable=False)
    request_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    ip_address: Mapped[str | None] = mapped_column(Text, nullable=True)
    user_agent: Mapped[str | None] = mapped_column(Text, nullable=True)
    details: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )
