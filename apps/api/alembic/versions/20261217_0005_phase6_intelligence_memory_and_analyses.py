"""Phase 6 intelligence tables: ai.memories and ai.analyses with composite FKs and FORCE RLS.

Revision ID: 20261217_0005
Revises: 20261217_0004
Create Date: 2026-12-17
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261217_0005"
down_revision: str | None = "20261217_0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PHASE6_RLS_TABLES: tuple[tuple[str, str, str], ...] = (
    ("ai", "memories", "org_id"),
    ("ai", "analyses", "org_id"),
)


def _enable_force_rls(schema: str, table: str, org_col: str) -> None:
    fq = f"{schema}.{table}"
    op.execute(f"ALTER TABLE {fq} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {fq} FORCE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY tenant_isolation ON {fq} "
        f"FOR ALL "
        f"USING ({org_col} = platform.current_org_id()) "
        f"WITH CHECK ({org_col} = platform.current_org_id())"
    )


def upgrade() -> None:
    op.create_table(
        "memories",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False, server_default="preference"),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("tags", postgresql.ARRAY(sa.Text()), nullable=False, server_default="{}"),
        sa.Column("source_revision", sa.Integer(), nullable=True),
        sa.Column(
            "created_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("identity.users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(
            ["org_id", "project_id"],
            ["project.projects.org_id", "project.projects.id"],
            name="fk_ai_memories_org_project",
            ondelete="CASCADE",
        ),
        sa.CheckConstraint(
            "kind IN ('preference', 'constraint', 'decision', 'material', 'feedback')",
            name="ck_memories_ai_memories_kind",
        ),
        schema="ai",
    )
    op.create_index(
        "ix_ai_memories_org_project", "memories", ["org_id", "project_id", "created_at"], schema="ai"
    )

    op.create_table(
        "analyses",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("model_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("model_revision", sa.Integer(), nullable=False),
        sa.Column("content_hash", sa.Text(), nullable=False),
        sa.Column("overall_score", sa.Double(), nullable=False),
        sa.Column("report", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "created_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("identity.users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(
            ["org_id", "model_id"],
            ["design.models.org_id", "design.models.id"],
            name="fk_ai_analyses_org_model",
            ondelete="CASCADE",
        ),
        schema="ai",
    )
    op.create_index(
        "ix_ai_analyses_org_model_created", "analyses", ["org_id", "model_id", "created_at"], schema="ai"
    )

    for schema, table, col in PHASE6_RLS_TABLES:
        _enable_force_rls(schema, table, col)

    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'archon_app') THEN
                GRANT SELECT, INSERT, DELETE ON ai.memories TO archon_app;
                GRANT SELECT, INSERT ON ai.analyses TO archon_app;
            END IF;
        END $$;
        """
    )


def downgrade() -> None:
    op.drop_table("analyses", schema="ai")
    op.drop_table("memories", schema="ai")
