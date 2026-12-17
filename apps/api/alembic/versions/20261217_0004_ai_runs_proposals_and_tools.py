"""AI schema (runs, tool invocations, candidate proposals) with composite FKs and FORCE RLS.

Revision ID: 20261217_0004
Revises: 20261217_0003
Create Date: 2026-12-17
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261217_0004"
down_revision: str | None = "20261217_0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

AI_RLS_TABLES: tuple[tuple[str, str, str], ...] = (
    ("ai", "runs", "org_id"),
    ("ai", "tool_invocations", "org_id"),
    ("ai", "proposals", "org_id"),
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
    op.execute("CREATE SCHEMA IF NOT EXISTS ai")

    op.create_table(
        "runs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("model_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("identity.users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("prompt", sa.Text(), nullable=False),
        sa.Column("intent", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("provider", sa.Text(), nullable=False),
        sa.Column("model_name", sa.Text(), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False, server_default=""),
        sa.Column("advisory_notice", sa.Text(), nullable=False, server_default=""),
        sa.Column("brief", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column(
            "plan",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column(
            "comparison",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "token_usage",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column("cost_usd", sa.Double(), nullable=False, server_default="0"),
        sa.Column("error_code", sa.Text(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("org_id", "id", name="uq_ai_runs_org_id_id"),
        sa.ForeignKeyConstraint(
            ["org_id", "project_id"],
            ["project.projects.org_id", "project.projects.id"],
            name="fk_ai_runs_org_project",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["org_id", "model_id"],
            ["design.models.org_id", "design.models.id"],
            name="fk_ai_runs_org_model",
            ondelete="CASCADE",
        ),
        sa.CheckConstraint(
            "status IN ('queued', 'planning', 'executing', 'verifying', "
            "'awaiting_approval', 'completed', 'failed', 'cancelled')",
            name="ck_runs_ai_runs_status",
        ),
        schema="ai",
    )
    op.create_index("ix_ai_runs_org_model_created", "runs", ["org_id", "model_id", "created_at"], schema="ai")

    op.create_table(
        "tool_invocations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("run_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("step_id", sa.Text(), nullable=False),
        sa.Column("tool_name", sa.Text(), nullable=False),
        sa.Column("tool_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column(
            "args",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "result_summary",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("permission_decision", sa.Text(), nullable=False),
        sa.Column("latency_ms", sa.Double(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(
            ["org_id", "run_id"],
            ["ai.runs.org_id", "ai.runs.id"],
            name="fk_ai_tool_invocations_org_run",
            ondelete="CASCADE",
        ),
        sa.CheckConstraint(
            "status IN ('ok', 'denied', 'error')", name="ck_tool_invocations_ai_tool_invocations_status"
        ),
        sa.CheckConstraint(
            "permission_decision IN ('allowed', 'denied')",
            name="ck_tool_invocations_ai_tool_invocations_perm",
        ),
        schema="ai",
    )
    op.create_index("ix_ai_tool_invocations_org_run", "tool_invocations", ["org_id", "run_id"], schema="ai")

    op.create_table(
        "proposals",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("run_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("model_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("base_revision", sa.Integer(), nullable=False),
        sa.Column("proposal_key", sa.Text(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("strategy", sa.Text(), nullable=False),
        sa.Column("seed", sa.Integer(), nullable=False, server_default="42"),
        sa.Column("rationale", sa.Text(), nullable=False),
        sa.Column("advisory_notice", sa.Text(), nullable=False),
        sa.Column("metrics", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "rooms",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("changeset", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "validation_issues",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("repair_attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("status", sa.Text(), nullable=False, server_default="pending"),
        sa.Column(
            "approved_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("identity.users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("committed_revision", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["org_id", "run_id"],
            ["ai.runs.org_id", "ai.runs.id"],
            name="fk_ai_proposals_org_run",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["org_id", "model_id"],
            ["design.models.org_id", "design.models.id"],
            name="fk_ai_proposals_org_model",
            ondelete="CASCADE",
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'accepted', 'rejected')", name="ck_proposals_ai_proposals_status"
        ),
        schema="ai",
    )
    op.create_index("ix_ai_proposals_org_run", "proposals", ["org_id", "run_id"], schema="ai")
    op.create_index(
        "ix_ai_proposals_org_model_status", "proposals", ["org_id", "model_id", "status"], schema="ai"
    )

    for schema, table, col in AI_RLS_TABLES:
        _enable_force_rls(schema, table, col)

    # Least-privilege grants for runtime role archon_app
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'archon_app') THEN
                GRANT USAGE ON SCHEMA ai TO archon_app;
                GRANT SELECT, INSERT, UPDATE ON ai.runs, ai.proposals TO archon_app;
                GRANT SELECT, INSERT ON ai.tool_invocations TO archon_app;
            END IF;
        END $$;
        """
    )


def downgrade() -> None:
    op.drop_table("proposals", schema="ai")
    op.drop_table("tool_invocations", schema="ai")
    op.drop_table("runs", schema="ai")
    op.execute("DROP SCHEMA IF EXISTS ai CASCADE")
