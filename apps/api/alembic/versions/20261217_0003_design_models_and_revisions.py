"""Design & Revision schemas (CBM persistence, spatial projections, immutable history, FORCE RLS).

Revision ID: 20261217_0003
Revises: 20261216_0002
Create Date: 2026-12-17
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from geoalchemy2 import Geometry
from sqlalchemy.dialects import postgresql

revision: str = "20261217_0003"
down_revision: str | Sequence[str] | None = "20261216_0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

APP_ROLE = "archon_app"

DESIGN_RLS_TABLES: tuple[tuple[str, str, str], ...] = (
    ("design", "models", "org_id"),
    ("design", "levels", "org_id"),
    ("design", "walls", "org_id"),
    ("design", "rooms", "org_id"),
    ("revision", "revisions", "org_id"),
    ("revision", "changesets", "org_id"),
    ("revision", "snapshots", "org_id"),
    ("revision", "named_versions", "org_id"),
)


def _create_design_tables() -> None:
    op.create_table(
        "models",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("model_entity_id", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("schema_version", sa.Text(), server_default=sa.text("'1.0.0'"), nullable=False),
        sa.Column("head_revision", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("content_hash", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), server_default=sa.text("'active'"), nullable=False),
        sa.Column("origin_kind", sa.Text(), server_default=sa.text("'user'"), nullable=False),
        sa.Column("document", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("head_revision >= 0", name="ck_models_models_head_revision_non_negative"),
        sa.CheckConstraint("status IN ('draft', 'active', 'archived')", name="ck_models_models_status"),
        sa.CheckConstraint(
            "origin_kind IN ('user', 'ai', 'import', 'template')", name="ck_models_models_origin_kind"
        ),
        sa.ForeignKeyConstraint(
            ["org_id", "project_id"],
            ["project.projects.org_id", "project.projects.id"],
            name="fk_models_org_project",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["identity.users.id"],
            name="fk_models_created_by_user_id_users",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_models"),
        sa.UniqueConstraint("org_id", "id", name="uq_models_org_id_id"),
        sa.UniqueConstraint("org_id", "model_entity_id", name="uq_models_org_entity"),
        schema="design",
    )
    op.create_index("ix_models_org_id_project_id", "models", ["org_id", "project_id"], schema="design")

    op.create_table(
        "levels",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("model_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("entity_id", sa.Text(), nullable=False),
        sa.Column("building_entity_id", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("idx", sa.SmallInteger(), nullable=False),
        sa.Column("elevation_mm", sa.BigInteger(), nullable=False),
        sa.Column("height_mm", sa.Integer(), nullable=False),
        sa.Column("default_wall_height_mm", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["org_id", "model_id"],
            ["design.models.org_id", "design.models.id"],
            name="fk_design_levels_org_model",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_levels"),
        sa.UniqueConstraint("org_id", "model_id", "entity_id", name="uq_design_levels_model_entity"),
        schema="design",
    )
    op.create_index("ix_design_levels_org_model", "levels", ["org_id", "model_id"], schema="design")

    op.create_table(
        "walls",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("model_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("entity_id", sa.Text(), nullable=False),
        sa.Column("level_entity_id", sa.Text(), nullable=False),
        sa.Column("start_joint_entity_id", sa.Text(), nullable=False),
        sa.Column("end_joint_entity_id", sa.Text(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("thickness_mm", sa.Integer(), nullable=False),
        sa.Column("height_mm", sa.Integer(), nullable=True),
        sa.Column(
            "centerline", Geometry(geometry_type="LINESTRING", srid=0, spatial_index=False), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["org_id", "model_id"],
            ["design.models.org_id", "design.models.id"],
            name="fk_design_walls_org_model",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_walls"),
        sa.UniqueConstraint("org_id", "model_id", "entity_id", name="uq_design_walls_model_entity"),
        schema="design",
    )
    op.create_index(
        "ix_design_walls_org_model_level", "walls", ["org_id", "model_id", "level_entity_id"], schema="design"
    )
    op.create_index(
        "ix_design_walls_centerline", "walls", ["centerline"], schema="design", postgresql_using="gist"
    )

    op.create_table(
        "rooms",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("model_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("entity_id", sa.Text(), nullable=False),
        sa.Column("level_entity_id", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("function", sa.Text(), nullable=False),
        sa.Column("boundary_mode", sa.Text(), nullable=False),
        sa.Column("area_mm2", sa.Double(), nullable=True),
        sa.Column("perimeter_mm", sa.Double(), nullable=True),
        sa.ForeignKeyConstraint(
            ["org_id", "model_id"],
            ["design.models.org_id", "design.models.id"],
            name="fk_design_rooms_org_model",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_rooms"),
        sa.UniqueConstraint("org_id", "model_id", "entity_id", name="uq_design_rooms_model_entity"),
        schema="design",
    )
    op.create_index(
        "ix_design_rooms_org_model_level", "rooms", ["org_id", "model_id", "level_entity_id"], schema="design"
    )


def _create_revision_tables() -> None:
    op.create_table(
        "revisions",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("model_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("parent_number", sa.Integer(), nullable=True),
        sa.Column("command_id", sa.Text(), nullable=False),
        sa.Column("command_type", sa.Text(), nullable=False),
        sa.Column("summary", sa.Text(), server_default=sa.text("''"), nullable=False),
        sa.Column("author_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("author_kind", sa.Text(), server_default=sa.text("'user'"), nullable=False),
        sa.Column("content_hash", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("number >= 0", name="ck_revisions_revisions_number_non_negative"),
        sa.CheckConstraint(
            "author_kind IN ('user', 'ai', 'system')", name="ck_revisions_revisions_author_kind"
        ),
        sa.ForeignKeyConstraint(
            ["org_id", "model_id"],
            ["design.models.org_id", "design.models.id"],
            name="fk_revisions_org_model",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["author_user_id"],
            ["identity.users.id"],
            name="fk_revisions_author_user_id_users",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_revisions"),
        sa.UniqueConstraint("org_id", "id", name="uq_revisions_org_id_id"),
        sa.UniqueConstraint("model_id", "number", name="uq_revisions_model_number"),
        sa.UniqueConstraint("model_id", "command_id", name="uq_revisions_model_command"),
        schema="revision",
    )
    op.create_index(
        "ix_revisions_org_model_number", "revisions", ["org_id", "model_id", "number"], schema="revision"
    )

    op.create_table(
        "changesets",
        sa.Column("revision_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("ops", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("op_count", sa.Integer(), nullable=False),
        sa.Column(
            "touched_ids",
            postgresql.ARRAY(sa.Text()),
            server_default=sa.text("'{}'::text[]"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["org_id", "revision_id"],
            ["revision.revisions.org_id", "revision.revisions.id"],
            name="fk_changesets_org_revision",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("revision_id", name="pk_changesets"),
        schema="revision",
    )
    op.create_index(
        "ix_changesets_touched_ids", "changesets", ["touched_ids"], schema="revision", postgresql_using="gin"
    )

    op.create_table(
        "snapshots",
        sa.Column("revision_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("document", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("content_hash", sa.Text(), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["org_id", "revision_id"],
            ["revision.revisions.org_id", "revision.revisions.id"],
            name="fk_snapshots_org_revision",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("revision_id", name="pk_snapshots"),
        schema="revision",
    )

    op.create_table(
        "named_versions",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("model_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("revision_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("label", sa.Text(), nullable=False),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["org_id", "model_id"],
            ["design.models.org_id", "design.models.id"],
            name="fk_named_versions_org_model",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["org_id", "revision_id"],
            ["revision.revisions.org_id", "revision.revisions.id"],
            name="fk_named_versions_org_revision",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["identity.users.id"],
            name="fk_named_versions_created_by_user_id_users",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_named_versions"),
        schema="revision",
    )
    op.create_index(
        "ix_named_versions_org_model", "named_versions", ["org_id", "model_id"], schema="revision"
    )


def upgrade() -> None:
    op.execute(sa.text("CREATE SCHEMA IF NOT EXISTS design"))
    op.execute(sa.text("CREATE SCHEMA IF NOT EXISTS revision"))

    _create_design_tables()
    _create_revision_tables()

    # Append-only immutability on revisions & changesets (UPDATE forbidden)
    op.execute(
        sa.text(
            """
            CREATE OR REPLACE FUNCTION revision.prevent_update() RETURNS trigger
            LANGUAGE plpgsql
            AS $$
            BEGIN
                RAISE EXCEPTION 'revision history is immutable; UPDATE is forbidden'
                    USING ERRCODE = '42501';
            END;
            $$
            """
        )
    )
    op.execute(
        sa.text(
            """
            CREATE TRIGGER trg_revisions_immutable
                BEFORE UPDATE ON revision.revisions
                FOR EACH ROW EXECUTE FUNCTION revision.prevent_update()
            """
        )
    )
    op.execute(
        sa.text(
            """
            CREATE TRIGGER trg_changesets_immutable
                BEFORE UPDATE ON revision.changesets
                FOR EACH ROW EXECUTE FUNCTION revision.prevent_update()
            """
        )
    )

    for schema, table, col in DESIGN_RLS_TABLES:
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

    op.execute(sa.text(f"GRANT USAGE ON SCHEMA design, revision TO {APP_ROLE}"))
    for fq in ("design.models", "design.levels", "design.walls", "design.rooms", "revision.named_versions"):
        op.execute(sa.text(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {fq} TO {APP_ROLE}"))
    # Append-only grants on revisions, changesets, snapshots
    for fq in ("revision.revisions", "revision.changesets", "revision.snapshots"):
        op.execute(sa.text(f"GRANT SELECT, INSERT ON {fq} TO {APP_ROLE}"))


def downgrade() -> None:
    op.execute(sa.text(f"REVOKE USAGE ON SCHEMA revision, design FROM {APP_ROLE}"))
    op.execute(sa.text("DROP TRIGGER IF EXISTS trg_changesets_immutable ON revision.changesets"))
    op.execute(sa.text("DROP TRIGGER IF EXISTS trg_revisions_immutable ON revision.revisions"))
    op.drop_table("named_versions", schema="revision")
    op.drop_table("snapshots", schema="revision")
    op.drop_table("changesets", schema="revision")
    op.drop_table("revisions", schema="revision")
    op.execute(sa.text("DROP FUNCTION IF EXISTS revision.prevent_update()"))
    op.drop_table("rooms", schema="design")
    op.drop_table("walls", schema="design")
    op.drop_table("levels", schema="design")
    op.drop_table("models", schema="design")
    op.execute(sa.text("DROP SCHEMA IF EXISTS revision"))
    op.execute(sa.text("DROP SCHEMA IF EXISTS design"))
