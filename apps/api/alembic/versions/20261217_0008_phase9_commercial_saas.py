"""Phase 9 commercial SaaS: billing, notifications & enterprise settings with FORCE RLS.

Revision ID: 20261217_0008
Revises: 20261217_0007
Create Date: 2026-12-18
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261217_0008"
down_revision: str | None = "20261217_0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SAAS_RLS_TABLES: tuple[tuple[str, str, str], ...] = (
    ("billing", "subscriptions", "org_id"),
    ("billing", "usage_events", "org_id"),
    ("billing", "invoices", "org_id"),
    ("platform", "notifications", "org_id"),
    ("tenancy", "enterprise_settings", "org_id"),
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
    op.execute("CREATE SCHEMA IF NOT EXISTS billing")

    op.create_table(
        "plans",
        sa.Column("code", sa.Text(), primary_key=True),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("monthly_price_cents", sa.Integer(), nullable=False),
        sa.Column("annual_price_cents", sa.Integer(), nullable=False),
        sa.Column("currency", sa.Text(), nullable=False, server_default="USD"),
        sa.Column("seat_limit", sa.Integer(), nullable=False),
        sa.Column("project_limit", sa.Integer(), nullable=False),
        sa.Column("ai_runs_per_month", sa.Integer(), nullable=False),
        sa.Column("exports_per_month", sa.Integer(), nullable=False),
        sa.Column("features", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default="{}"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        schema="billing",
    )

    op.execute(
        """
        INSERT INTO billing.plans
            (code, name, description, monthly_price_cents, annual_price_cents, currency,
             seat_limit, project_limit, ai_runs_per_month, exports_per_month, features)
        VALUES
            ('free', 'Starter', 'Explore 2D/3D CAD and preliminary AI design on 2 projects.',
             0, 0, 'USD', 2, 2, 20, 10,
             jsonb_build_object(
                 'ifc_interop', false, 'custom_price_books', false,
                 'sso_enabled', false, 'audit_export', false)),
            ('pro', 'Professional', 'For solo architects & builders with full QTO, BOQ, DXF/IFC4.',
             4900, 46800, 'USD', 5, 25, 250, 200,
             jsonb_build_object(
                 'ifc_interop', true, 'custom_price_books', true,
                 'sso_enabled', false, 'audit_export', true)),
            ('studio', 'Studio Team', 'Multi-user studio with approvals, visual diff & RFQs.',
             19900, 190800, 'USD', 25, 200, 1500, 1500,
             jsonb_build_object(
                 'ifc_interop', true, 'custom_price_books', true,
                 'sso_enabled', false, 'audit_export', true)),
            ('enterprise', 'Enterprise', 'Enterprise scale with SAML/OIDC SSO, SCIM & data residency.',
             79900, 766800, 'USD', 500, 10000, 25000, 25000,
             jsonb_build_object(
                 'ifc_interop', true, 'custom_price_books', true,
                 'sso_enabled', true, 'audit_export', true))
        ON CONFLICT (code) DO NOTHING
        """
    )

    op.create_table(
        "subscriptions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "org_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tenancy.organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "plan_code",
            sa.Text(),
            sa.ForeignKey("billing.plans.code", ondelete="RESTRICT"),
            nullable=False,
            server_default="free",
        ),
        sa.Column("status", sa.Text(), nullable=False, server_default="active"),
        sa.Column("billing_interval", sa.Text(), nullable=False, server_default="monthly"),
        sa.Column("provider", sa.Text(), nullable=False, server_default="stripe"),
        sa.Column("provider_customer_id", sa.Text(), nullable=True),
        sa.Column("provider_subscription_id", sa.Text(), nullable=True),
        sa.Column(
            "current_period_start",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "current_period_end",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now() + interval '30 days'"),
        ),
        sa.Column("cancel_at_period_end", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.UniqueConstraint("org_id", name="uq_billing_subscriptions_org_id"),
        sa.CheckConstraint(
            "status IN ('trialing', 'active', 'past_due', 'canceled')",
            name="ck_billing_subscriptions_status",
        ),
        sa.CheckConstraint(
            "billing_interval IN ('monthly', 'annual')", name="ck_billing_subscriptions_interval"
        ),
        schema="billing",
    )

    op.create_table(
        "usage_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "org_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tenancy.organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "actor_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("identity.users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("metric", sa.Text(), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("details", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default="{}"),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.CheckConstraint("quantity > 0", name="ck_billing_usage_qty_pos"),
        sa.CheckConstraint(
            "metric IN ('ai_run', 'export_dxf', 'export_ifc4', 'export_pdf', "
            "'boq_estimate', 'storage_mb', 'seat_active')",
            name="ck_billing_usage_metric",
        ),
        schema="billing",
    )
    op.create_index(
        "ix_billing_usage_org_metric_time",
        "usage_events",
        ["org_id", "metric", "recorded_at"],
        schema="billing",
    )

    op.create_table(
        "invoices",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "org_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tenancy.organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("invoice_number", sa.Text(), nullable=False),
        sa.Column("plan_code", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False, server_default="paid"),
        sa.Column("currency", sa.Text(), nullable=False, server_default="USD"),
        sa.Column("amount_due_cents", sa.Integer(), nullable=False),
        sa.Column("amount_paid_cents", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("provider_invoice_id", sa.Text(), nullable=True),
        sa.Column("issued_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("status IN ('draft', 'open', 'paid', 'void')", name="ck_billing_invoices_status"),
        schema="billing",
    )
    op.create_index("ix_billing_invoices_org_issued", "invoices", ["org_id", "issued_at"], schema="billing")

    op.create_table(
        "webhook_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("provider", sa.Text(), nullable=False),
        sa.Column("event_id", sa.Text(), nullable=False),
        sa.Column("event_type", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False, server_default="processed"),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.UniqueConstraint("provider", "event_id", name="uq_billing_webhooks_provider_event"),
        schema="billing",
    )

    op.create_table(
        "notifications",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "org_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tenancy.organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("identity.users.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("kind", sa.Text(), nullable=False, server_default="info"),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("link_path", sa.Text(), nullable=True),
        sa.Column("is_read", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.CheckConstraint(
            "kind IN ('info', 'warning', 'billing', 'approval', 'security')",
            name="ck_platform_notifications_kind",
        ),
        schema="platform",
    )
    op.create_index(
        "ix_platform_notifications_org_created",
        "notifications",
        ["org_id", "created_at"],
        schema="platform",
    )

    op.create_table(
        "enterprise_settings",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "org_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tenancy.organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("sso_enabled", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("sso_provider", sa.Text(), nullable=False, server_default="none"),
        sa.Column("sso_issuer_url", sa.Text(), nullable=True),
        sa.Column("sso_domain", sa.Text(), nullable=True),
        sa.Column("scim_enabled", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("data_residency_region", sa.Text(), nullable=False, server_default="us-east"),
        sa.Column("audit_retention_days", sa.Integer(), nullable=False, server_default="365"),
        sa.Column("enforce_mfa", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("ip_allowlist", postgresql.ARRAY(sa.Text()), nullable=False, server_default="{}"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.UniqueConstraint("org_id", name="uq_tenancy_enterprise_org_id"),
        sa.CheckConstraint("sso_provider IN ('none', 'saml', 'oidc')", name="ck_tenancy_ent_sso_provider"),
        sa.CheckConstraint(
            "data_residency_region IN ('us-east', 'eu-central', 'ap-south')",
            name="ck_tenancy_ent_residency",
        ),
        sa.CheckConstraint(
            "audit_retention_days >= 30 AND audit_retention_days <= 3650",
            name="ck_tenancy_ent_retention",
        ),
        schema="tenancy",
    )

    for schema, table, col in SAAS_RLS_TABLES:
        _enable_force_rls(schema, table, col)

    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'archon_app') THEN
                GRANT USAGE ON SCHEMA billing TO archon_app;
                GRANT SELECT ON billing.plans TO archon_app;
                GRANT SELECT, INSERT, UPDATE ON billing.subscriptions TO archon_app;
                GRANT SELECT, INSERT ON billing.usage_events TO archon_app;
                GRANT SELECT, INSERT, UPDATE ON billing.invoices TO archon_app;
                GRANT SELECT, INSERT ON billing.webhook_events TO archon_app;
                GRANT SELECT, INSERT, UPDATE ON platform.notifications TO archon_app;
                GRANT SELECT, INSERT, UPDATE ON tenancy.enterprise_settings TO archon_app;
            END IF;
        END $$;
        """
    )


def downgrade() -> None:
    op.drop_table("enterprise_settings", schema="tenancy")
    op.drop_table("notifications", schema="platform")
    op.drop_table("webhook_events", schema="billing")
    op.drop_table("invoices", schema="billing")
    op.drop_table("usage_events", schema="billing")
    op.drop_table("subscriptions", schema="billing")
    op.drop_table("plans", schema="billing")
    op.execute("DROP SCHEMA IF EXISTS billing")
