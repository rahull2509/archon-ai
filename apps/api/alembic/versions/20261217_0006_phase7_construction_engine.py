"""Phase 7 construction schema: price_books, price_items, estimates, schedules with FORCE RLS.

Revision ID: 20261217_0006
Revises: 20261217_0005
Create Date: 2026-12-17
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261217_0006"
down_revision: str | None = "20261217_0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

CONSTRUCTION_RLS_TABLES: tuple[tuple[str, str, str], ...] = (
    ("construction", "price_books", "org_id"),
    ("construction", "price_items", "org_id"),
    ("construction", "estimates", "org_id"),
    ("construction", "schedules", "org_id"),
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
    op.execute("CREATE SCHEMA IF NOT EXISTS construction")

    op.create_table(
        "price_books",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "org_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tenancy.organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("region_code", sa.Text(), nullable=False),
        sa.Column("base_region_code", sa.Text(), nullable=False, server_default="US-NAT"),
        sa.Column("currency", sa.Text(), nullable=False),
        sa.Column("version", sa.Text(), nullable=False, server_default="1.0"),
        sa.Column("material_multiplier", sa.Double(), nullable=False, server_default="1.0"),
        sa.Column("labor_multiplier", sa.Double(), nullable=False, server_default="1.0"),
        sa.Column("overhead_pct", sa.Double(), nullable=False, server_default="10.0"),
        sa.Column("contingency_pct", sa.Double(), nullable=False, server_default="8.0"),
        sa.Column("is_default", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column(
            "created_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("identity.users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.UniqueConstraint("org_id", "id", name="uq_construction_price_books_org_id"),
        sa.UniqueConstraint("org_id", "code", "version", name="uq_construction_price_books_code_ver"),
        sa.CheckConstraint("labor_multiplier > 0", name="ck_price_books_labor_mult_pos"),
        sa.CheckConstraint("material_multiplier > 0", name="ck_price_books_mat_mult_pos"),
        schema="construction",
    )
    op.create_index(
        "ix_construction_price_books_org",
        "price_books",
        ["org_id", "created_at"],
        schema="construction",
    )

    op.create_table(
        "price_items",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("price_book_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("item_code", sa.Text(), nullable=False),
        sa.Column("trade", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("unit", sa.Text(), nullable=False),
        sa.Column("material_rate", sa.Numeric(18, 4), nullable=False),
        sa.Column("labor_rate", sa.Numeric(18, 4), nullable=False),
        sa.Column("waste_factor_pct", sa.Double(), nullable=False, server_default="5.0"),
        sa.Column("embodied_carbon_kg_per_unit", sa.Double(), nullable=False, server_default="0.0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(
            ["org_id", "price_book_id"],
            ["construction.price_books.org_id", "construction.price_books.id"],
            name="fk_construction_price_items_org_book",
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint("price_book_id", "item_code", name="uq_construction_price_items_book_code"),
        sa.CheckConstraint("material_rate >= 0", name="ck_price_items_mat_rate_nonneg"),
        sa.CheckConstraint("labor_rate >= 0", name="ck_price_items_lab_rate_nonneg"),
        schema="construction",
    )
    op.create_index(
        "ix_construction_price_items_org_book",
        "price_items",
        ["org_id", "price_book_id"],
        schema="construction",
    )

    op.create_table(
        "estimates",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("model_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("model_revision", sa.Integer(), nullable=False),
        sa.Column("content_hash", sa.Text(), nullable=False),
        sa.Column("price_book_code", sa.Text(), nullable=False),
        sa.Column("region_code", sa.Text(), nullable=False),
        sa.Column("currency", sa.Text(), nullable=False),
        sa.Column("net_area_m2", sa.Double(), nullable=False),
        sa.Column("direct_subtotal", sa.Numeric(18, 4), nullable=False),
        sa.Column("estimated_low", sa.Numeric(18, 4), nullable=False),
        sa.Column("estimated_mid", sa.Numeric(18, 4), nullable=False),
        sa.Column("estimated_high", sa.Numeric(18, 4), nullable=False),
        sa.Column("cost_per_m2", sa.Numeric(18, 4), nullable=False),
        sa.Column("report", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "created_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("identity.users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.UniqueConstraint("org_id", "id", name="uq_construction_estimates_org_id"),
        sa.ForeignKeyConstraint(
            ["org_id", "model_id"],
            ["design.models.org_id", "design.models.id"],
            name="fk_construction_estimates_org_model",
            ondelete="CASCADE",
        ),
        schema="construction",
    )
    op.create_index(
        "ix_construction_estimates_org_model",
        "estimates",
        ["org_id", "model_id", "created_at"],
        schema="construction",
    )

    op.create_table(
        "schedules",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("model_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("model_revision", sa.Integer(), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("projected_end_date", sa.Date(), nullable=False),
        sa.Column("total_working_days", sa.Integer(), nullable=False),
        sa.Column("total_calendar_days", sa.Integer(), nullable=False),
        sa.Column("schedule_payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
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
            name="fk_construction_schedules_org_model",
            ondelete="CASCADE",
        ),
        schema="construction",
    )
    op.create_index(
        "ix_construction_schedules_org_model",
        "schedules",
        ["org_id", "model_id", "created_at"],
        schema="construction",
    )

    for schema, table, col in CONSTRUCTION_RLS_TABLES:
        _enable_force_rls(schema, table, col)

    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'archon_app') THEN
                GRANT USAGE ON SCHEMA construction TO archon_app;
                GRANT SELECT, INSERT, UPDATE, DELETE ON construction.price_books TO archon_app;
                GRANT SELECT, INSERT, UPDATE, DELETE ON construction.price_items TO archon_app;
                GRANT SELECT, INSERT ON construction.estimates TO archon_app;
                GRANT SELECT, INSERT ON construction.schedules TO archon_app;
            END IF;
        END $$;
        """
    )


def downgrade() -> None:
    op.drop_table("schedules", schema="construction")
    op.drop_table("estimates", schema="construction")
    op.drop_table("price_items", schema="construction")
    op.drop_table("price_books", schema="construction")
    op.execute("DROP SCHEMA IF EXISTS construction")
