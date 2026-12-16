"""SQLAlchemy ORM models for the ``project`` schema (projects, members, sites, plots, buildings).

All tables are strictly tenant-scoped with composite foreign keys including ``org_id``
so cross-tenant references are impossible even at the constraint level, in addition to
PostgreSQL FORCE ROW LEVEL SECURITY.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from geoalchemy2 import Geography, Geometry
from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    Double,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from archon_api.core.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class Project(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "projects"
    __table_args__ = (
        UniqueConstraint("org_id", "id", name="uq_projects_org_id_id"),
        CheckConstraint("status IN ('active', 'archived', 'deleted')", name="projects_status"),
        Index("ix_projects_org_id_updated_at", "org_id", "updated_at"),
        {"schema": "project"},
    )

    org_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("tenancy.organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(Text, nullable=False, default="active", server_default="active")
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("identity.users.id", ondelete="SET NULL"),
        nullable=True,
    )
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ProjectMember(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "project_members"
    __table_args__ = (
        UniqueConstraint("org_id", "id", name="uq_project_members_org_id_id"),
        UniqueConstraint("org_id", "project_id", "user_id", name="uq_project_members_org_project_user"),
        ForeignKeyConstraint(
            ["org_id", "project_id"],
            ["project.projects.org_id", "project.projects.id"],
            name="fk_project_members_org_project",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["org_id", "user_id"],
            ["tenancy.memberships.org_id", "tenancy.memberships.user_id"],
            name="fk_project_members_org_membership",
            ondelete="CASCADE",
        ),
        Index("ix_project_members_user_id", "user_id"),
        {"schema": "project"},
    )

    org_id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    project_id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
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


class Site(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "sites"
    __table_args__ = (
        UniqueConstraint("org_id", "id", name="uq_sites_org_id_id"),
        UniqueConstraint("org_id", "project_id", "entity_id", name="uq_sites_org_project_entity"),
        ForeignKeyConstraint(
            ["org_id", "project_id"],
            ["project.projects.org_id", "project.projects.id"],
            name="fk_sites_org_project",
            ondelete="CASCADE",
        ),
        CheckConstraint(
            "entity_id ~ '^sit_[0-9A-HJKMNP-TV-Z]{26}$'",
            name="sites_entity_id_format",
        ),
        CheckConstraint(
            "true_north_deg >= 0.0 AND true_north_deg < 360.0",
            name="sites_true_north_range",
        ),
        CheckConstraint(
            "projected_crs_epsg IS NULL OR (projected_crs_epsg >= 1024 AND projected_crs_epsg <= 32767)",
            name="sites_epsg_range",
        ),
        Index("ix_sites_org_id_project_id", "org_id", "project_id"),
        {"schema": "project"},
    )

    org_id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    project_id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    entity_id: Mapped[str] = mapped_column(Text, nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    true_north_deg: Mapped[float] = mapped_column(Double, nullable=False, default=0.0, server_default="0.0")
    elevation_m: Mapped[float | None] = mapped_column(Double, nullable=True)
    projected_crs_epsg: Mapped[int | None] = mapped_column(Integer, nullable=True)
    location: Mapped[Any] = mapped_column(
        Geography(geometry_type="POINT", srid=4326, spatial_index=True),
        nullable=True,
    )


class Plot(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "plots"
    __table_args__ = (
        UniqueConstraint("org_id", "id", name="uq_plots_org_id_id"),
        UniqueConstraint("org_id", "site_id", name="uq_plots_org_site"),
        ForeignKeyConstraint(
            ["org_id", "site_id"],
            ["project.sites.org_id", "project.sites.id"],
            name="fk_plots_org_site",
            ondelete="CASCADE",
        ),
        CheckConstraint(
            "entity_id ~ '^plt_[0-9A-HJKMNP-TV-Z]{26}$'",
            name="plots_entity_id_format",
        ),
        CheckConstraint("area_mm2 IS NULL OR area_mm2 > 0", name="plots_area_positive"),
        {"schema": "project"},
    )

    org_id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    site_id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    entity_id: Mapped[str] = mapped_column(Text, nullable=False)
    boundary_local: Mapped[Any] = mapped_column(
        Geometry(geometry_type="POLYGON", srid=0, spatial_index=True),
        nullable=False,
    )
    boundary_geo: Mapped[Any] = mapped_column(
        Geography(geometry_type="POLYGON", srid=4326, spatial_index=True),
        nullable=True,
    )
    setbacks: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    road_edge_indices: Mapped[list[int]] = mapped_column(
        ARRAY(Integer), nullable=False, default=list, server_default="{}"
    )
    area_mm2: Mapped[int | None] = mapped_column(BigInteger, nullable=True)


class Building(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "buildings"
    __table_args__ = (
        UniqueConstraint("org_id", "id", name="uq_buildings_org_id_id"),
        UniqueConstraint("org_id", "site_id", "entity_id", name="uq_buildings_org_site_entity"),
        ForeignKeyConstraint(
            ["org_id", "site_id"],
            ["project.sites.org_id", "project.sites.id"],
            name="fk_buildings_org_site",
            ondelete="CASCADE",
        ),
        CheckConstraint(
            "entity_id ~ '^bld_[0-9A-HJKMNP-TV-Z]{26}$'",
            name="buildings_entity_id_format",
        ),
        CheckConstraint(
            "building_use IN ("
            "'residential', 'commercial', 'mixed_use', 'institutional', 'industrial', 'other'"
            ")",
            name="buildings_use_valid",
        ),
        Index("ix_buildings_org_id_site_id", "org_id", "site_id"),
        {"schema": "project"},
    )

    org_id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    site_id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    entity_id: Mapped[str] = mapped_column(Text, nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    building_use: Mapped[str] = mapped_column(
        Text, nullable=False, default="residential", server_default="residential"
    )
