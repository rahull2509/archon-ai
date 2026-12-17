"""Phase 8 professional workflows: collab, document, and contractor tables with FORCE RLS.

Revision ID: 20261217_0007
Revises: 20261217_0006
Create Date: 2026-12-18
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261217_0007"
down_revision: str | None = "20261217_0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

WORKFLOW_RLS_TABLES: tuple[tuple[str, str, str], ...] = (
    ("collab", "comment_threads", "org_id"),
    ("collab", "comments", "org_id"),
    ("collab", "approvals", "org_id"),
    ("document", "documents", "org_id"),
    ("construction", "vendors", "org_id"),
    ("construction", "rfqs", "org_id"),
    ("construction", "progress_updates", "org_id"),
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
    op.execute("CREATE SCHEMA IF NOT EXISTS collab")
    op.execute("CREATE SCHEMA IF NOT EXISTS document")

    op.create_table(
        "comment_threads",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("model_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("entity_id", sa.Text(), nullable=True),
        sa.Column("level_entity_id", sa.Text(), nullable=True),
        sa.Column("anchor_x_mm", sa.BigInteger(), nullable=True),
        sa.Column("anchor_y_mm", sa.BigInteger(), nullable=True),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False, server_default="open"),
        sa.Column(
            "created_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("identity.users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "resolved_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("identity.users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.UniqueConstraint("org_id", "id", name="uq_collab_threads_org_id"),
        sa.ForeignKeyConstraint(
            ["org_id", "model_id"],
            ["design.models.org_id", "design.models.id"],
            name="fk_collab_threads_org_model",
            ondelete="CASCADE",
        ),
        sa.CheckConstraint("status IN ('open', 'resolved')", name="ck_collab_threads_status"),
        schema="collab",
    )
    op.create_index(
        "ix_collab_threads_org_model",
        "comment_threads",
        ["org_id", "model_id", "created_at"],
        schema="collab",
    )

    op.create_table(
        "comments",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("thread_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "author_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("identity.users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(
            ["org_id", "thread_id"],
            ["collab.comment_threads.org_id", "collab.comment_threads.id"],
            name="fk_collab_comments_org_thread",
            ondelete="CASCADE",
        ),
        schema="collab",
    )
    op.create_index(
        "ix_collab_comments_org_thread", "comments", ["org_id", "thread_id", "created_at"], schema="collab"
    )

    op.create_table(
        "approvals",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("model_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("model_revision", sa.Integer(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("stage", sa.Text(), nullable=False, server_default="schematic"),
        sa.Column("status", sa.Text(), nullable=False, server_default="pending"),
        sa.Column("request_notes", sa.Text(), nullable=False, server_default=""),
        sa.Column("decision_notes", sa.Text(), nullable=True),
        sa.Column(
            "requested_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("identity.users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "decided_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("identity.users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(
            ["org_id", "model_id"],
            ["design.models.org_id", "design.models.id"],
            name="fk_collab_approvals_org_model",
            ondelete="CASCADE",
        ),
        sa.CheckConstraint(
            "stage IN ('concept', 'schematic', 'design_dev', 'construction_docs')",
            name="ck_collab_approvals_stage",
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'approved', 'changes_requested', 'rejected')",
            name="ck_collab_approvals_status",
        ),
        schema="collab",
    )
    op.create_index(
        "ix_collab_approvals_org_model", "approvals", ["org_id", "model_id", "created_at"], schema="collab"
    )

    op.create_table(
        "documents",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("model_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("category", sa.Text(), nullable=False, server_default="other"),
        sa.Column("filename", sa.Text(), nullable=False),
        sa.Column("mime_type", sa.Text(), nullable=False, server_default="application/octet-stream"),
        sa.Column("content_sha256", sa.Text(), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("content_text", sa.Text(), nullable=False),
        sa.Column(
            "uploaded_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("identity.users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(
            ["org_id", "project_id"],
            ["project.projects.org_id", "project.projects.id"],
            name="fk_document_documents_org_project",
            ondelete="CASCADE",
        ),
        sa.CheckConstraint(
            "category IN ('drawing', 'specification', 'boq', 'ifc', 'dxf', 'pdf', "
            "'permit', 'contract', 'other')",
            name="ck_document_documents_category",
        ),
        sa.CheckConstraint("size_bytes >= 0", name="ck_document_documents_size"),
        schema="document",
    )
    op.create_index(
        "ix_document_documents_org_project",
        "documents",
        ["org_id", "project_id", "created_at"],
        schema="document",
    )

    op.create_table(
        "vendors",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "org_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tenancy.organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("trade", sa.Text(), nullable=False),
        sa.Column("contact_name", sa.Text(), nullable=False, server_default=""),
        sa.Column("contact_email", sa.Text(), nullable=False, server_default=""),
        sa.Column("phone", sa.Text(), nullable=False, server_default=""),
        sa.Column("region_code", sa.Text(), nullable=False, server_default="US-NAT"),
        sa.Column("rating", sa.Double(), nullable=False, server_default="4.5"),
        sa.Column("status", sa.Text(), nullable=False, server_default="active"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.UniqueConstraint("org_id", "id", name="uq_construction_vendors_org_id"),
        sa.CheckConstraint("status IN ('active', 'inactive')", name="ck_construction_vendors_status"),
        sa.CheckConstraint("rating >= 0 AND rating <= 5", name="ck_construction_vendors_rating"),
        schema="construction",
    )
    op.create_index("ix_construction_vendors_org", "vendors", ["org_id", "created_at"], schema="construction")

    op.create_table(
        "rfqs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("model_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("vendor_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("trade", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False, server_default="draft"),
        sa.Column("quoted_amount", sa.Numeric(18, 4), nullable=True),
        sa.Column("currency", sa.Text(), nullable=False, server_default="USD"),
        sa.Column("due_date", sa.Date(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=False, server_default=""),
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
            name="fk_construction_rfqs_org_project",
            ondelete="CASCADE",
        ),
        sa.CheckConstraint(
            "status IN ('draft', 'sent', 'quoted', 'awarded', 'closed')",
            name="ck_construction_rfqs_status",
        ),
        schema="construction",
    )
    op.create_index(
        "ix_construction_rfqs_org_project",
        "rfqs",
        ["org_id", "project_id", "created_at"],
        schema="construction",
    )

    op.create_table(
        "progress_updates",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("model_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("wbs_code", sa.Text(), nullable=False),
        sa.Column("task_name", sa.Text(), nullable=False),
        sa.Column("percent_complete", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("status", sa.Text(), nullable=False, server_default="in_progress"),
        sa.Column("notes", sa.Text(), nullable=False, server_default=""),
        sa.Column(
            "reported_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("identity.users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("reported_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(
            ["org_id", "project_id"],
            ["project.projects.org_id", "project.projects.id"],
            name="fk_construction_progress_org_project",
            ondelete="CASCADE",
        ),
        sa.CheckConstraint(
            "percent_complete >= 0 AND percent_complete <= 100", name="ck_construction_progress_pct"
        ),
        sa.CheckConstraint(
            "status IN ('not_started', 'in_progress', 'delayed', 'completed')",
            name="ck_construction_progress_status",
        ),
        schema="construction",
    )
    op.create_index(
        "ix_construction_progress_org_project",
        "progress_updates",
        ["org_id", "project_id", "reported_at"],
        schema="construction",
    )

    for schema, table, col in WORKFLOW_RLS_TABLES:
        _enable_force_rls(schema, table, col)

    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'archon_app') THEN
                GRANT USAGE ON SCHEMA collab TO archon_app;
                GRANT USAGE ON SCHEMA document TO archon_app;
                GRANT SELECT, INSERT, UPDATE, DELETE ON collab.comment_threads TO archon_app;
                GRANT SELECT, INSERT ON collab.comments TO archon_app;
                GRANT SELECT, INSERT, UPDATE ON collab.approvals TO archon_app;
                GRANT SELECT, INSERT, DELETE ON document.documents TO archon_app;
                GRANT SELECT, INSERT, UPDATE, DELETE ON construction.vendors TO archon_app;
                GRANT SELECT, INSERT, UPDATE, DELETE ON construction.rfqs TO archon_app;
                GRANT SELECT, INSERT ON construction.progress_updates TO archon_app;
            END IF;
        END $$;
        """
    )


def downgrade() -> None:
    op.drop_table("progress_updates", schema="construction")
    op.drop_table("rfqs", schema="construction")
    op.drop_table("vendors", schema="construction")
    op.drop_table("documents", schema="document")
    op.drop_table("approvals", schema="collab")
    op.drop_table("comments", schema="collab")
    op.drop_table("comment_threads", schema="collab")
    op.execute("DROP SCHEMA IF EXISTS document")
    op.execute("DROP SCHEMA IF EXISTS collab")
