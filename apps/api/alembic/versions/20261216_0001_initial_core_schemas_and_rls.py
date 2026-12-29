"""Initial core schemas (identity, tenancy, project, platform, audit), composite FKs, and forced RLS.

Revision ID: 20261216_0001
Revises:
Create Date: 2026-12-16
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from geoalchemy2 import Geography, Geometry
from sqlalchemy.dialects import postgresql

revision: str = "20261216_0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

APP_ROLE = "archon_app"

# (schema, table, tenant_column)
RLS_TABLES: tuple[tuple[str, str, str], ...] = (
    ("tenancy", "organizations", "id"),
    ("tenancy", "memberships", "org_id"),
    ("tenancy", "invitations", "org_id"),
    ("identity", "api_keys", "org_id"),
    ("project", "projects", "org_id"),
    ("project", "project_members", "org_id"),
    ("project", "sites", "org_id"),
    ("project", "plots", "org_id"),
    ("project", "buildings", "org_id"),
    ("platform", "jobs", "org_id"),
    ("platform", "outbox", "org_id"),
    ("platform", "idempotency_keys", "org_id"),
    ("audit", "events", "org_id"),
)

SEED_ROLES: tuple[tuple[str, str], ...] = (
    ("owner", "Organization owner with full administrative and billing control"),
    ("admin", "Organization administrator managing members, projects, and settings"),
    ("architect", "Professional architect with full design, revision, and export permissions"),
    ("engineer", "Structural/civil engineer with design review and engineering analysis access"),
    ("designer", "Interior designer with space planning and interior editing permissions"),
    ("contractor", "Contractor with construction, BOQ, schedule, and progress access"),
    ("viewer", "Read-only stakeholder access to assigned projects"),
    ("billing_admin", "Subscription, invoice, and usage management access"),
)

SEED_ROLE_PERMISSIONS: tuple[tuple[str, str], ...] = (
    # owner
    ("owner", "org.manage"),
    ("owner", "org.billing"),
    ("owner", "members.manage"),
    ("owner", "projects.create"),
    ("owner", "projects.delete"),
    ("owner", "design.view"),
    ("owner", "design.edit"),
    ("owner", "design.approve"),
    ("owner", "estimate.view"),
    ("owner", "estimate.edit"),
    ("owner", "audit.view"),
    # admin
    ("admin", "org.manage"),
    ("admin", "members.manage"),
    ("admin", "projects.create"),
    ("admin", "projects.delete"),
    ("admin", "design.view"),
    ("admin", "design.edit"),
    ("admin", "design.approve"),
    ("admin", "estimate.view"),
    ("admin", "estimate.edit"),
    ("admin", "audit.view"),
    # architect
    ("architect", "projects.create"),
    ("architect", "design.view"),
    ("architect", "design.edit"),
    ("architect", "design.approve"),
    ("architect", "estimate.view"),
    # engineer
    ("engineer", "design.view"),
    ("engineer", "design.edit"),
    ("engineer", "design.approve"),
    ("engineer", "estimate.view"),
    # designer
    ("designer", "design.view"),
    ("designer", "design.edit"),
    ("designer", "estimate.view"),
    # contractor
    ("contractor", "design.view"),
    ("contractor", "estimate.view"),
    ("contractor", "estimate.edit"),
    # viewer
    ("viewer", "design.view"),
    ("viewer", "estimate.view"),
    # billing_admin
    ("billing_admin", "org.billing"),
)


class _CIText(sa.types.UserDefinedType[str]):
    def get_col_spec(self, **_kw: object) -> str:
        return "CITEXT"


def _create_schemas_and_functions() -> None:
    for schema in ("identity", "tenancy", "project", "platform", "audit"):
        op.execute(sa.text(f"CREATE SCHEMA IF NOT EXISTS {schema}"))

    # NULLIF handles reset/empty settings ('') so RLS always fails closed to NULL.
    op.execute(
        sa.text(
            """
            CREATE OR REPLACE FUNCTION platform.current_org_id() RETURNS uuid
            LANGUAGE sql STABLE
            AS $$
                SELECT NULLIF(current_setting('app.org_id', true), '')::uuid;
            $$;
            """
        )
    )
    op.execute(
        sa.text(
            """
            CREATE OR REPLACE FUNCTION platform.current_user_id() RETURNS uuid
            LANGUAGE sql STABLE
            AS $$
                SELECT NULLIF(current_setting('app.user_id', true), '')::uuid;
            $$;
            """
        )
    )


def _create_identity_and_tenancy_tables() -> None:
    # ------------------------------------------------------------------ identity (global)
    op.create_table(
        "users",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("email", _CIText(), nullable=False),
        sa.Column("full_name", sa.Text(), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_users"),
        sa.UniqueConstraint("email", name="uq_users_email"),
        schema="identity",
    )

    op.create_table(
        "user_identities",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("provider", sa.Text(), nullable=False),
        sa.Column("subject", sa.Text(), nullable=False),
        sa.Column("email", _CIText(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"], ["identity.users.id"], name="fk_user_identities_user_id_users", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_user_identities"),
        sa.UniqueConstraint("provider", "subject", name="uq_user_identities_provider_subject"),
        schema="identity",
    )
    op.create_index("ix_user_identities_user_id", "user_identities", ["user_id"], schema="identity")

    op.create_table(
        "sessions",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("provider_session_id", sa.Text(), nullable=True),
        sa.Column("refresh_token_hash", sa.Text(), nullable=True),
        sa.Column("ip_address", sa.Text(), nullable=True),
        sa.Column("user_agent", sa.Text(), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"], ["identity.users.id"], name="fk_sessions_user_id_users", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_sessions"),
        sa.UniqueConstraint("refresh_token_hash", name="uq_sessions_refresh_token_hash"),
        schema="identity",
    )
    op.create_index(
        "ix_sessions_user_id_expires_at", "sessions", ["user_id", "expires_at"], schema="identity"
    )

    # ------------------------------------------------------------------ tenancy
    op.create_table(
        "organizations",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("slug", _CIText(), nullable=False),
        sa.Column("status", sa.Text(), server_default=sa.text("'active'"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "status IN ('active', 'suspended', 'deleted')", name="ck_organizations_organizations_status"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_organizations"),
        sa.UniqueConstraint("slug", name="uq_organizations_slug"),
        schema="tenancy",
    )

    op.create_table(
        "roles",
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint("code", name="pk_roles"),
        schema="tenancy",
    )

    op.create_table(
        "role_permissions",
        sa.Column("role_code", sa.Text(), nullable=False),
        sa.Column("permission", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(
            ["role_code"],
            ["tenancy.roles.code"],
            name="fk_role_permissions_role_code_roles",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("role_code", "permission", name="pk_role_permissions"),
        schema="tenancy",
    )

    # Seed RBAC catalog
    roles_tbl = sa.table(
        "roles", sa.column("code", sa.Text), sa.column("description", sa.Text), schema="tenancy"
    )
    op.bulk_insert(
        roles_tbl,
        [{"code": code, "description": desc} for code, desc in SEED_ROLES],
    )
    perms_tbl = sa.table(
        "role_permissions",
        sa.column("role_code", sa.Text),
        sa.column("permission", sa.Text),
        schema="tenancy",
    )
    op.bulk_insert(
        perms_tbl,
        [{"role_code": role, "permission": perm} for role, perm in SEED_ROLE_PERMISSIONS],
    )

    op.create_table(
        "memberships",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("role_code", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), server_default=sa.text("'active'"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("status IN ('active', 'suspended')", name="ck_memberships_memberships_status"),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["tenancy.organizations.id"],
            name="fk_memberships_org_id_organizations",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["identity.users.id"], name="fk_memberships_user_id_users", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["role_code"], ["tenancy.roles.code"], name="fk_memberships_role_code_roles", ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_memberships"),
        sa.UniqueConstraint("org_id", "id", name="uq_memberships_org_id_id"),
        sa.UniqueConstraint("org_id", "user_id", name="uq_memberships_org_id_user_id"),
        schema="tenancy",
    )
    op.create_index("ix_memberships_user_id", "memberships", ["user_id"], schema="tenancy")

    op.create_table(
        "invitations",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("email", _CIText(), nullable=False),
        sa.Column("role_code", sa.Text(), nullable=False),
        sa.Column("token_hash", sa.Text(), nullable=False),
        sa.Column("invited_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("status", sa.Text(), server_default=sa.text("'pending'"), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "status IN ('pending', 'accepted', 'revoked', 'expired')",
            name="ck_invitations_invitations_status",
        ),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["tenancy.organizations.id"],
            name="fk_invitations_org_id_organizations",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["role_code"], ["tenancy.roles.code"], name="fk_invitations_role_code_roles", ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["invited_by_user_id"],
            ["identity.users.id"],
            name="fk_invitations_invited_by_user_id_users",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_invitations"),
        sa.UniqueConstraint("org_id", "id", name="uq_invitations_org_id_id"),
        sa.UniqueConstraint("token_hash", name="uq_invitations_token_hash"),
        schema="tenancy",
    )
    op.create_index("ix_invitations_org_id_email", "invitations", ["org_id", "email"], schema="tenancy")

    # ------------------------------------------------------------------ identity.api_keys (tenant-scoped)
    op.create_table(
        "api_keys",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("key_prefix", sa.Text(), nullable=False),
        sa.Column("key_hash", sa.Text(), nullable=False),
        sa.Column(
            "scopes",
            postgresql.ARRAY(sa.Text()),
            server_default=sa.text("'{}'::text[]"),
            nullable=False,
        ),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["tenancy.organizations.id"],
            name="fk_api_keys_org_id_organizations",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["identity.users.id"],
            name="fk_api_keys_created_by_user_id_users",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_api_keys"),
        sa.UniqueConstraint("org_id", "id", name="uq_api_keys_org_id_id"),
        sa.UniqueConstraint("key_hash", name="uq_api_keys_key_hash"),
        schema="identity",
    )
    op.create_index("ix_api_keys_org_id_created_at", "api_keys", ["org_id", "created_at"], schema="identity")


def _create_project_tables() -> None:
    # ------------------------------------------------------------------ project (composite FKs + PostGIS)
    op.create_table(
        "projects",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), server_default=sa.text("'active'"), nullable=False),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("status IN ('active', 'archived', 'deleted')", name="ck_projects_projects_status"),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["tenancy.organizations.id"],
            name="fk_projects_org_id_organizations",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["identity.users.id"],
            name="fk_projects_created_by_user_id_users",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_projects"),
        sa.UniqueConstraint("org_id", "id", name="uq_projects_org_id_id"),
        schema="project",
    )
    op.create_index("ix_projects_org_id_updated_at", "projects", ["org_id", "updated_at"], schema="project")

    op.create_table(
        "project_members",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("role_code", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["org_id", "project_id"],
            ["project.projects.org_id", "project.projects.id"],
            name="fk_project_members_org_project",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["org_id", "user_id"],
            ["tenancy.memberships.org_id", "tenancy.memberships.user_id"],
            name="fk_project_members_org_membership",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["identity.users.id"], name="fk_project_members_user_id_users", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["role_code"],
            ["tenancy.roles.code"],
            name="fk_project_members_role_code_roles",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_project_members"),
        sa.UniqueConstraint("org_id", "id", name="uq_project_members_org_id_id"),
        sa.UniqueConstraint("org_id", "project_id", "user_id", name="uq_project_members_org_project_user"),
        schema="project",
    )
    op.create_index("ix_project_members_user_id", "project_members", ["user_id"], schema="project")

    op.create_table(
        "sites",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("entity_id", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("true_north_deg", sa.Double(), server_default=sa.text("0.0"), nullable=False),
        sa.Column("elevation_m", sa.Double(), nullable=True),
        sa.Column("projected_crs_epsg", sa.Integer(), nullable=True),
        sa.Column(
            "location", Geography(geometry_type="POINT", srid=4326, spatial_index=False), nullable=True
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "entity_id ~ '^sit_[0-9A-HJKMNP-TV-Z]{26}$'", name="ck_sites_sites_entity_id_format"
        ),
        sa.CheckConstraint(
            "true_north_deg >= 0.0 AND true_north_deg < 360.0", name="ck_sites_sites_true_north_range"
        ),
        sa.CheckConstraint(
            "projected_crs_epsg IS NULL OR (projected_crs_epsg >= 1024 AND projected_crs_epsg <= 32767)",
            name="ck_sites_sites_epsg_range",
        ),
        sa.ForeignKeyConstraint(
            ["org_id", "project_id"],
            ["project.projects.org_id", "project.projects.id"],
            name="fk_sites_org_project",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_sites"),
        sa.UniqueConstraint("org_id", "id", name="uq_sites_org_id_id"),
        sa.UniqueConstraint("org_id", "project_id", "entity_id", name="uq_sites_org_project_entity"),
        schema="project",
    )
    op.create_index("ix_sites_org_id_project_id", "sites", ["org_id", "project_id"], schema="project")
    op.create_index("ix_sites_location", "sites", ["location"], schema="project", postgresql_using="gist")

    op.create_table(
        "plots",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("site_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("entity_id", sa.Text(), nullable=False),
        sa.Column(
            "boundary_local", Geometry(geometry_type="POLYGON", srid=0, spatial_index=False), nullable=False
        ),
        sa.Column(
            "boundary_geo", Geography(geometry_type="POLYGON", srid=4326, spatial_index=False), nullable=True
        ),
        sa.Column("setbacks", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column(
            "road_edge_indices",
            postgresql.ARRAY(sa.Integer()),
            server_default=sa.text("'{}'::integer[]"),
            nullable=False,
        ),
        sa.Column("area_mm2", sa.BigInteger(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "entity_id ~ '^plt_[0-9A-HJKMNP-TV-Z]{26}$'", name="ck_plots_plots_entity_id_format"
        ),
        sa.CheckConstraint("area_mm2 IS NULL OR area_mm2 > 0", name="ck_plots_plots_area_positive"),
        sa.ForeignKeyConstraint(
            ["org_id", "site_id"],
            ["project.sites.org_id", "project.sites.id"],
            name="fk_plots_org_site",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_plots"),
        sa.UniqueConstraint("org_id", "id", name="uq_plots_org_id_id"),
        sa.UniqueConstraint("org_id", "site_id", name="uq_plots_org_site"),
        schema="project",
    )
    op.create_index(
        "ix_plots_boundary_local", "plots", ["boundary_local"], schema="project", postgresql_using="gist"
    )
    op.create_index(
        "ix_plots_boundary_geo", "plots", ["boundary_geo"], schema="project", postgresql_using="gist"
    )

    op.create_table(
        "buildings",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("site_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("entity_id", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("building_use", sa.Text(), server_default=sa.text("'residential'"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "entity_id ~ '^bld_[0-9A-HJKMNP-TV-Z]{26}$'", name="ck_buildings_buildings_entity_id_format"
        ),
        sa.CheckConstraint(
            "building_use IN ("
            "'residential', 'commercial', 'mixed_use', 'institutional', 'industrial', 'other'"
            ")",
            name="ck_buildings_buildings_use_valid",
        ),
        sa.ForeignKeyConstraint(
            ["org_id", "site_id"],
            ["project.sites.org_id", "project.sites.id"],
            name="fk_buildings_org_site",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_buildings"),
        sa.UniqueConstraint("org_id", "id", name="uq_buildings_org_id_id"),
        sa.UniqueConstraint("org_id", "site_id", "entity_id", name="uq_buildings_org_site_entity"),
        schema="project",
    )
    op.create_index("ix_buildings_org_id_site_id", "buildings", ["org_id", "site_id"], schema="project")


def _create_platform_and_audit_tables() -> None:
    # ------------------------------------------------------------------ platform
    op.create_table(
        "jobs",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), server_default=sa.text("'queued'"), nullable=False),
        sa.Column("progress", sa.SmallInteger(), server_default=sa.text("0"), nullable=False),
        sa.Column("attempts", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("error_code", sa.Text(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column(
            "payload",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("result_ref", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "status IN ('queued', 'running', 'succeeded', 'failed', 'cancelled')", name="ck_jobs_jobs_status"
        ),
        sa.CheckConstraint("progress >= 0 AND progress <= 100", name="ck_jobs_jobs_progress_range"),
        sa.CheckConstraint("attempts >= 0", name="ck_jobs_jobs_attempts_non_negative"),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["tenancy.organizations.id"],
            name="fk_jobs_org_id_organizations",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["identity.users.id"],
            name="fk_jobs_created_by_user_id_users",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_jobs"),
        sa.UniqueConstraint("org_id", "id", name="uq_jobs_org_id_id"),
        schema="platform",
    )
    op.create_index(
        "ix_jobs_active",
        "jobs",
        ["org_id", "created_at"],
        schema="platform",
        postgresql_where=sa.text("status IN ('queued', 'running')"),
    )

    op.create_table(
        "outbox",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("aggregate_type", sa.Text(), nullable=False),
        sa.Column("aggregate_id", sa.Text(), nullable=False),
        sa.Column("event_type", sa.Text(), nullable=False),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["tenancy.organizations.id"],
            name="fk_outbox_org_id_organizations",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_outbox"),
        schema="platform",
    )
    op.create_index(
        "ix_outbox_unpublished",
        "outbox",
        ["id"],
        schema="platform",
        postgresql_where=sa.text("published_at IS NULL"),
    )
    op.create_index("ix_outbox_org_id_created_at", "outbox", ["org_id", "created_at"], schema="platform")

    op.create_table(
        "idempotency_keys",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("key", sa.Text(), nullable=False),
        sa.Column("request_hash", sa.Text(), nullable=False),
        sa.Column("response_status", sa.SmallInteger(), nullable=True),
        sa.Column("response_body", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["tenancy.organizations.id"],
            name="fk_idempotency_keys_org_id_organizations",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_idempotency_keys"),
        sa.UniqueConstraint("org_id", "key", name="uq_idempotency_keys_org_id_key"),
        schema="platform",
    )
    op.create_index("ix_idempotency_keys_expires_at", "idempotency_keys", ["expires_at"], schema="platform")

    # ------------------------------------------------------------------ audit (partitioned + append-only)
    op.create_table(
        "events",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("actor_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("actor_kind", sa.Text(), nullable=False),
        sa.Column("action", sa.Text(), nullable=False),
        sa.Column("resource_type", sa.Text(), nullable=False),
        sa.Column("resource_id", sa.Text(), nullable=False),
        sa.Column("request_id", sa.Text(), nullable=True),
        sa.Column("ip_address", sa.Text(), nullable=True),
        sa.Column("user_agent", sa.Text(), nullable=True),
        sa.Column(
            "details",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "actor_kind IN ('user', 'ai', 'system', 'api_key')", name="ck_events_events_actor_kind"
        ),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["tenancy.organizations.id"],
            name="fk_events_org_id_organizations",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["actor_user_id"],
            ["identity.users.id"],
            name="fk_events_actor_user_id_users",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", "created_at", name="pk_events"),
        schema="audit",
        postgresql_partition_by="RANGE (created_at)",
    )
    op.create_index("ix_events_org_id_created_at", "events", ["org_id", "created_at"], schema="audit")
    op.create_index(
        "ix_events_org_id_resource", "events", ["org_id", "resource_type", "resource_id"], schema="audit"
    )

    # Initial monthly partitions + default partition
    for partition_sql in (
        """
        CREATE TABLE audit.events_2026_12 PARTITION OF audit.events
            FOR VALUES FROM ('2026-12-01 00:00:00+00') TO ('2027-01-01 00:00:00+00')
        """,
        """
        CREATE TABLE audit.events_2027_01 PARTITION OF audit.events
            FOR VALUES FROM ('2027-01-01 00:00:00+00') TO ('2027-02-01 00:00:00+00')
        """,
        """
        CREATE TABLE audit.events_2027_02 PARTITION OF audit.events
            FOR VALUES FROM ('2027-02-01 00:00:00+00') TO ('2027-03-01 00:00:00+00')
        """,
        "CREATE TABLE audit.events_default PARTITION OF audit.events DEFAULT",
    ):
        op.execute(sa.text(partition_sql))

    # Append-only trigger on audit.events (propagates to partitions in PG 13+)
    op.execute(
        sa.text(
            """
            CREATE OR REPLACE FUNCTION audit.prevent_mutation() RETURNS trigger
            LANGUAGE plpgsql
            AS $$
            BEGIN
                RAISE EXCEPTION 'audit.events is append-only; % is forbidden', TG_OP
                    USING ERRCODE = '42501';
            END;
            $$
            """
        )
    )
    op.execute(
        sa.text(
            """
            CREATE TRIGGER trg_audit_events_immutable
                BEFORE UPDATE OR DELETE ON audit.events
                FOR EACH ROW EXECUTE FUNCTION audit.prevent_mutation()
            """
        )
    )


def _apply_rls_and_grants() -> None:
    # -------------------------------------------------------- FORCE ROW LEVEL SECURITY
    for schema, table, col in RLS_TABLES:
        fq = f"{schema}.{table}"
        op.execute(sa.text(f"ALTER TABLE {fq} ENABLE ROW LEVEL SECURITY"))
        op.execute(sa.text(f"ALTER TABLE {fq} FORCE ROW LEVEL SECURITY"))
        op.execute(
            sa.text(
                f"""
                CREATE POLICY tenant_isolation ON {fq}
                    FOR ALL
                    USING ({col} = platform.current_org_id())
                    WITH CHECK ({col} = platform.current_org_id());
                """
            )
        )

    # ---------------------------------------------------- Least-privilege runtime grants
    op.execute(sa.text(f"GRANT USAGE ON SCHEMA identity, tenancy, project, platform, audit TO {APP_ROLE}"))
    op.execute(
        sa.text(
            f"GRANT EXECUTE ON FUNCTION platform.current_org_id(), platform.current_user_id() TO {APP_ROLE}"
        )
    )

    dml_tables = (
        "identity.users",
        "identity.user_identities",
        "identity.sessions",
        "identity.api_keys",
        "tenancy.organizations",
        "tenancy.memberships",
        "tenancy.invitations",
        "project.projects",
        "project.project_members",
        "project.sites",
        "project.plots",
        "project.buildings",
        "platform.jobs",
        "platform.outbox",
        "platform.idempotency_keys",
    )
    for fq in dml_tables:
        op.execute(sa.text(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {fq} TO {APP_ROLE}"))

    op.execute(sa.text(f"GRANT USAGE, SELECT ON SEQUENCE platform.outbox_id_seq TO {APP_ROLE}"))

    # Reference RBAC tables: read-only at runtime
    op.execute(sa.text(f"GRANT SELECT ON tenancy.roles, tenancy.role_permissions TO {APP_ROLE}"))

    # Audit events: append-only at runtime (SELECT, INSERT only)
    op.execute(sa.text(f"GRANT SELECT, INSERT ON audit.events TO {APP_ROLE}"))


def upgrade() -> None:
    _create_schemas_and_functions()
    _create_identity_and_tenancy_tables()
    _create_project_tables()
    _create_platform_and_audit_tables()
    _apply_rls_and_grants()


def downgrade() -> None:
    # Revoke runtime grants before dropping objects
    op.execute(sa.text(f"REVOKE USAGE ON SCHEMA audit, platform, project, tenancy, identity FROM {APP_ROLE}"))

    # Drop audit (partitioned parent drops child partitions automatically)
    op.execute(sa.text("DROP TRIGGER IF EXISTS trg_audit_events_immutable ON audit.events"))
    op.drop_table("events", schema="audit")
    op.execute(sa.text("DROP FUNCTION IF EXISTS audit.prevent_mutation()"))

    # Drop platform tables & functions (keep platform schema because platform.alembic_version lives there)
    op.drop_table("idempotency_keys", schema="platform")
    op.drop_table("outbox", schema="platform")
    op.drop_table("jobs", schema="platform")
    op.execute(sa.text("DROP FUNCTION IF EXISTS platform.current_user_id()"))
    op.execute(sa.text("DROP FUNCTION IF EXISTS platform.current_org_id()"))

    # Drop project tables
    op.drop_table("buildings", schema="project")
    op.drop_table("plots", schema="project")
    op.drop_table("sites", schema="project")
    op.drop_table("project_members", schema="project")
    op.drop_table("projects", schema="project")

    # Drop tenant-scoped identity table before tenancy.organizations
    op.drop_table("api_keys", schema="identity")

    # Drop tenancy tables
    op.drop_table("invitations", schema="tenancy")
    op.drop_table("memberships", schema="tenancy")
    op.drop_table("role_permissions", schema="tenancy")
    op.drop_table("roles", schema="tenancy")
    op.drop_table("organizations", schema="tenancy")

    # Drop global identity tables
    op.drop_table("sessions", schema="identity")
    op.drop_table("user_identities", schema="identity")
    op.drop_table("users", schema="identity")

    # Drop domain schemas (except platform which holds alembic_version)
    for schema in ("audit", "project", "tenancy", "identity"):
        op.execute(sa.text(f"DROP SCHEMA IF EXISTS {schema}"))
