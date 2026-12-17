"""SQLAlchemy ORM models for ``design`` and ``revision`` schemas (CBM persistence & history)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from geoalchemy2 import Geometry
from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    Double,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    SmallInteger,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from archon_api.core.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, utcnow


class DesignModel(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Persisted Canonical Building Model (one design option within a project)."""

    __tablename__ = "models"
    __table_args__ = (
        UniqueConstraint("org_id", "id", name="uq_models_org_id_id"),
        UniqueConstraint("org_id", "model_entity_id", name="uq_models_org_entity"),
        ForeignKeyConstraint(
            ["org_id", "project_id"],
            ["project.projects.org_id", "project.projects.id"],
            name="fk_models_org_project",
            ondelete="CASCADE",
        ),
        CheckConstraint("head_revision >= 0", name="models_head_revision_non_negative"),
        CheckConstraint("status IN ('draft', 'active', 'archived')", name="models_status"),
        CheckConstraint("origin_kind IN ('user', 'ai', 'import', 'template')", name="models_origin_kind"),
        Index("ix_models_org_id_project_id", "org_id", "project_id"),
        {"schema": "design"},
    )

    org_id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    project_id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    model_entity_id: Mapped[str] = mapped_column(Text, nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    schema_version: Mapped[str] = mapped_column(Text, nullable=False, default="1.0.0", server_default="1.0.0")
    head_revision: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    content_hash: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False, default="active", server_default="active")
    origin_kind: Mapped[str] = mapped_column(Text, nullable=False, default="user", server_default="user")
    document: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("identity.users.id", ondelete="SET NULL"),
        nullable=True,
    )


class DesignLevelRow(UUIDPrimaryKeyMixin, Base):
    """Normalized level projection for SQL/spatial queries (synchronized on every commit)."""

    __tablename__ = "levels"
    __table_args__ = (
        UniqueConstraint("org_id", "model_id", "entity_id", name="uq_design_levels_model_entity"),
        ForeignKeyConstraint(
            ["org_id", "model_id"],
            ["design.models.org_id", "design.models.id"],
            name="fk_design_levels_org_model",
            ondelete="CASCADE",
        ),
        Index("ix_design_levels_org_model", "org_id", "model_id"),
        {"schema": "design"},
    )

    org_id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    model_id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    entity_id: Mapped[str] = mapped_column(Text, nullable=False)
    building_entity_id: Mapped[str] = mapped_column(Text, nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    idx: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    elevation_mm: Mapped[int] = mapped_column(BigInteger, nullable=False)
    height_mm: Mapped[int] = mapped_column(Integer, nullable=False)
    default_wall_height_mm: Mapped[int] = mapped_column(Integer, nullable=False)


class DesignWallRow(UUIDPrimaryKeyMixin, Base):
    """Normalized wall projection with PostGIS SRID-0 centerline for spatial indexing."""

    __tablename__ = "walls"
    __table_args__ = (
        UniqueConstraint("org_id", "model_id", "entity_id", name="uq_design_walls_model_entity"),
        ForeignKeyConstraint(
            ["org_id", "model_id"],
            ["design.models.org_id", "design.models.id"],
            name="fk_design_walls_org_model",
            ondelete="CASCADE",
        ),
        Index("ix_design_walls_org_model_level", "org_id", "model_id", "level_entity_id"),
        {"schema": "design"},
    )

    org_id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    model_id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    entity_id: Mapped[str] = mapped_column(Text, nullable=False)
    level_entity_id: Mapped[str] = mapped_column(Text, nullable=False)
    start_joint_entity_id: Mapped[str] = mapped_column(Text, nullable=False)
    end_joint_entity_id: Mapped[str] = mapped_column(Text, nullable=False)
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    thickness_mm: Mapped[int] = mapped_column(Integer, nullable=False)
    height_mm: Mapped[int | None] = mapped_column(Integer, nullable=True)
    centerline: Mapped[Any] = mapped_column(
        Geometry(geometry_type="LINESTRING", srid=0, spatial_index=True),
        nullable=False,
    )


class DesignRoomRow(UUIDPrimaryKeyMixin, Base):
    """Normalized room projection storing derived net area & perimeter for fast analytics."""

    __tablename__ = "rooms"
    __table_args__ = (
        UniqueConstraint("org_id", "model_id", "entity_id", name="uq_design_rooms_model_entity"),
        ForeignKeyConstraint(
            ["org_id", "model_id"],
            ["design.models.org_id", "design.models.id"],
            name="fk_design_rooms_org_model",
            ondelete="CASCADE",
        ),
        Index("ix_design_rooms_org_model_level", "org_id", "model_id", "level_entity_id"),
        {"schema": "design"},
    )

    org_id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    model_id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    entity_id: Mapped[str] = mapped_column(Text, nullable=False)
    level_entity_id: Mapped[str] = mapped_column(Text, nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    function: Mapped[str] = mapped_column(Text, nullable=False)
    boundary_mode: Mapped[str] = mapped_column(Text, nullable=False)
    area_mm2: Mapped[float | None] = mapped_column(Double, nullable=True)
    perimeter_mm: Mapped[float | None] = mapped_column(Double, nullable=True)


class RevisionRecord(UUIDPrimaryKeyMixin, Base):
    """Immutable append-only revision ledger entry."""

    __tablename__ = "revisions"
    __table_args__ = (
        UniqueConstraint("org_id", "id", name="uq_revisions_org_id_id"),
        UniqueConstraint("model_id", "number", name="uq_revisions_model_number"),
        UniqueConstraint("model_id", "command_id", name="uq_revisions_model_command"),
        ForeignKeyConstraint(
            ["org_id", "model_id"],
            ["design.models.org_id", "design.models.id"],
            name="fk_revisions_org_model",
            ondelete="CASCADE",
        ),
        CheckConstraint("number >= 0", name="revisions_number_non_negative"),
        CheckConstraint("author_kind IN ('user', 'ai', 'system')", name="revisions_author_kind"),
        Index("ix_revisions_org_model_number", "org_id", "model_id", "number"),
        {"schema": "revision"},
    )

    org_id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    model_id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    number: Mapped[int] = mapped_column(Integer, nullable=False)
    parent_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    command_id: Mapped[str] = mapped_column(Text, nullable=False)
    command_type: Mapped[str] = mapped_column(Text, nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    author_user_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("identity.users.id", ondelete="SET NULL"),
        nullable=True,
    )
    author_kind: Mapped[str] = mapped_column(Text, nullable=False, default="user", server_default="user")
    content_hash: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, server_default=func.now()
    )


class ChangesetRecord(Base):
    """Immutable ChangeSet ops associated 1:1 with a revision."""

    __tablename__ = "changesets"
    __table_args__ = (
        ForeignKeyConstraint(
            ["org_id", "revision_id"],
            ["revision.revisions.org_id", "revision.revisions.id"],
            name="fk_changesets_org_revision",
            ondelete="CASCADE",
        ),
        Index("ix_changesets_touched_ids", "touched_ids", postgresql_using="gin"),
        {"schema": "revision"},
    )

    revision_id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True)
    org_id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    ops: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False)
    op_count: Mapped[int] = mapped_column(Integer, nullable=False)
    touched_ids: Mapped[list[str]] = mapped_column(
        ARRAY(Text), nullable=False, default=list, server_default="{}"
    )


class SnapshotRecord(Base):
    """Full canonical CBM JSON snapshot stored at revision 0, every 50 revisions, and named versions."""

    __tablename__ = "snapshots"
    __table_args__ = (
        ForeignKeyConstraint(
            ["org_id", "revision_id"],
            ["revision.revisions.org_id", "revision.revisions.id"],
            name="fk_snapshots_org_revision",
            ondelete="CASCADE",
        ),
        {"schema": "revision"},
    )

    revision_id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True)
    org_id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    document: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    content_hash: Mapped[str] = mapped_column(Text, nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, server_default=func.now()
    )


class NamedVersionRecord(UUIDPrimaryKeyMixin, Base):
    """User-named milestone pinning a revision & snapshot."""

    __tablename__ = "named_versions"
    __table_args__ = (
        ForeignKeyConstraint(
            ["org_id", "model_id"],
            ["design.models.org_id", "design.models.id"],
            name="fk_named_versions_org_model",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["org_id", "revision_id"],
            ["revision.revisions.org_id", "revision.revisions.id"],
            name="fk_named_versions_org_revision",
            ondelete="CASCADE",
        ),
        Index("ix_named_versions_org_model", "org_id", "model_id"),
        {"schema": "revision"},
    )

    org_id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    model_id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    revision_id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    label: Mapped[str] = mapped_column(Text, nullable=False)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("identity.users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, server_default=func.now()
    )
