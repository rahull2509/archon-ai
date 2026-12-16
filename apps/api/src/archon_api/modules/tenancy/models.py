"""SQLAlchemy ORM models for the ``tenancy`` schema."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from archon_api.core.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from archon_api.core.db.types import CIText


class Organization(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Tenant root entity. Protected by FORCE ROW LEVEL SECURITY on ``id = platform.current_org_id()``."""

    __tablename__ = "organizations"
    __table_args__ = (
        CheckConstraint("status IN ('active', 'suspended', 'deleted')", name="organizations_status"),
        {"schema": "tenancy"},
    )

    name: Mapped[str] = mapped_column(Text, nullable=False)
    slug: Mapped[str] = mapped_column(CIText(), nullable=False, unique=True)
    status: Mapped[str] = mapped_column(Text, nullable=False, default="active", server_default="active")


class Role(Base):
    """Global RBAC role catalog (read-only for ``archon_app``)."""

    __tablename__ = "roles"
    __table_args__ = ({"schema": "tenancy"},)

    code: Mapped[str] = mapped_column(Text, primary_key=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)


class RolePermission(Base):
    """Global RBAC permission mapping per role (read-only for ``archon_app``)."""

    __tablename__ = "role_permissions"
    __table_args__ = ({"schema": "tenancy"},)

    role_code: Mapped[str] = mapped_column(
        Text, ForeignKey("tenancy.roles.code", ondelete="CASCADE"), primary_key=True
    )
    permission: Mapped[str] = mapped_column(Text, primary_key=True)


class Membership(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """User membership in an organization (RLS-enforced)."""

    __tablename__ = "memberships"
    __table_args__ = (
        UniqueConstraint("org_id", "id", name="uq_memberships_org_id_id"),
        UniqueConstraint("org_id", "user_id", name="uq_memberships_org_id_user_id"),
        CheckConstraint("status IN ('active', 'suspended')", name="memberships_status"),
        Index("ix_memberships_user_id", "user_id"),
        {"schema": "tenancy"},
    )

    org_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("tenancy.organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("identity.users.id", ondelete="CASCADE"),
        nullable=False,
    )
    role_code: Mapped[str] = mapped_column(
        Text,
        ForeignKey("tenancy.roles.code", ondelete="RESTRICT"),
        nullable=False,
    )
    status: Mapped[str] = mapped_column(Text, nullable=False, default="active", server_default="active")


class Invitation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Pending organization invitation (RLS-enforced)."""

    __tablename__ = "invitations"
    __table_args__ = (
        UniqueConstraint("org_id", "id", name="uq_invitations_org_id_id"),
        CheckConstraint(
            "status IN ('pending', 'accepted', 'revoked', 'expired')",
            name="invitations_status",
        ),
        Index("ix_invitations_org_id_email", "org_id", "email"),
        {"schema": "tenancy"},
    )

    org_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("tenancy.organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    email: Mapped[str] = mapped_column(CIText(), nullable=False)
    role_code: Mapped[str] = mapped_column(
        Text,
        ForeignKey("tenancy.roles.code", ondelete="RESTRICT"),
        nullable=False,
    )
    token_hash: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    invited_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("identity.users.id", ondelete="SET NULL"),
        nullable=True,
    )
    status: Mapped[str] = mapped_column(Text, nullable=False, default="pending", server_default="pending")
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
