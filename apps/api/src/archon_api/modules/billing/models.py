"""SQLAlchemy ORM models for Phase 9 Commercial SaaS (billing, notifications, enterprise)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from archon_api.core.db.base import Base


class PlanRecord(Base):
    """Platform-wide commercial subscription plan catalog (read-only to archon_app)."""

    __tablename__ = "plans"
    __table_args__ = ({"schema": "billing"},)

    code: Mapped[str] = mapped_column(Text, primary_key=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, server_default="")
    monthly_price_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    annual_price_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    currency: Mapped[str] = mapped_column(Text, nullable=False, server_default="USD")
    seat_limit: Mapped[int] = mapped_column(Integer, nullable=False)
    project_limit: Mapped[int] = mapped_column(Integer, nullable=False)
    ai_runs_per_month: Mapped[int] = mapped_column(Integer, nullable=False)
    exports_per_month: Mapped[int] = mapped_column(Integer, nullable=False)
    features: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))


class SubscriptionRecord(Base):
    """Organization subscription state (1:1 per tenant, FORCE RLS)."""

    __tablename__ = "subscriptions"
    __table_args__ = (
        UniqueConstraint("org_id", name="uq_billing_subscriptions_org_id"),
        CheckConstraint(
            "status IN ('trialing', 'active', 'past_due', 'canceled')",
            name="ck_billing_subscriptions_status",
        ),
        CheckConstraint(
            "billing_interval IN ('monthly', 'annual')",
            name="ck_billing_subscriptions_interval",
        ),
        {"schema": "billing"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    org_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("tenancy.organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    plan_code: Mapped[str] = mapped_column(
        Text, ForeignKey("billing.plans.code", ondelete="RESTRICT"), nullable=False, server_default="free"
    )
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default="active")
    billing_interval: Mapped[str] = mapped_column(Text, nullable=False, server_default="monthly")
    provider: Mapped[str] = mapped_column(Text, nullable=False, server_default="stripe")
    provider_customer_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    provider_subscription_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    current_period_start: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
    current_period_end: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now() + interval '30 days'")
    )
    cancel_at_period_end: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )


class UsageEventRecord(Base):
    """Append-only metered usage events for quota enforcement and billing (FORCE RLS)."""

    __tablename__ = "usage_events"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_billing_usage_qty_pos"),
        CheckConstraint(
            "metric IN ('ai_run', 'export_dxf', 'export_ifc4', 'export_pdf', "
            "'boq_estimate', 'storage_mb', 'seat_active')",
            name="ck_billing_usage_metric",
        ),
        Index("ix_billing_usage_org_metric_time", "org_id", "metric", "recorded_at"),
        {"schema": "billing"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    org_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("tenancy.organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("identity.users.id", ondelete="SET NULL"), nullable=True
    )
    metric: Mapped[str] = mapped_column(Text, nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    details: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )


class InvoiceRecord(Base):
    """Organization billing invoices (FORCE RLS)."""

    __tablename__ = "invoices"
    __table_args__ = (
        CheckConstraint(
            "status IN ('draft', 'open', 'paid', 'void')",
            name="ck_billing_invoices_status",
        ),
        Index("ix_billing_invoices_org_issued", "org_id", "issued_at"),
        {"schema": "billing"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    org_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("tenancy.organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    invoice_number: Mapped[str] = mapped_column(Text, nullable=False)
    plan_code: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default="paid")
    currency: Mapped[str] = mapped_column(Text, nullable=False, server_default="USD")
    amount_due_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    amount_paid_cents: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    provider_invoice_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    issued_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class WebhookEventRecord(Base):
    """Idempotent payment webhook receipt log (platform-scoped, no org_id)."""

    __tablename__ = "webhook_events"
    __table_args__ = (
        UniqueConstraint("provider", "event_id", name="uq_billing_webhooks_provider_event"),
        {"schema": "billing"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    provider: Mapped[str] = mapped_column(Text, nullable=False)
    event_id: Mapped[str] = mapped_column(Text, nullable=False)
    event_type: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default="processed")
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )


class NotificationRecord(Base):
    """Tenant-scoped in-app notifications for users/admins (FORCE RLS)."""

    __tablename__ = "notifications"
    __table_args__ = (
        CheckConstraint(
            "kind IN ('info', 'warning', 'billing', 'approval', 'security')",
            name="ck_platform_notifications_kind",
        ),
        Index("ix_platform_notifications_org_created", "org_id", "created_at"),
        {"schema": "platform"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    org_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("tenancy.organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("identity.users.id", ondelete="CASCADE"), nullable=True
    )
    kind: Mapped[str] = mapped_column(Text, nullable=False, server_default="info")
    title: Mapped[str] = mapped_column(Text, nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    link_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_read: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )


class EnterpriseSettingsRecord(Base):
    """Enterprise SSO/SCIM, data residency, MFA, and retention controls (FORCE RLS)."""

    __tablename__ = "enterprise_settings"
    __table_args__ = (
        UniqueConstraint("org_id", name="uq_tenancy_enterprise_org_id"),
        CheckConstraint("sso_provider IN ('none', 'saml', 'oidc')", name="ck_tenancy_ent_sso_provider"),
        CheckConstraint(
            "data_residency_region IN ('us-east', 'eu-central', 'ap-south')",
            name="ck_tenancy_ent_residency",
        ),
        CheckConstraint(
            "audit_retention_days >= 30 AND audit_retention_days <= 3650",
            name="ck_tenancy_ent_retention",
        ),
        {"schema": "tenancy"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    org_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("tenancy.organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    sso_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    sso_provider: Mapped[str] = mapped_column(Text, nullable=False, server_default="none")
    sso_issuer_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    sso_domain: Mapped[str | None] = mapped_column(Text, nullable=True)
    scim_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    data_residency_region: Mapped[str] = mapped_column(Text, nullable=False, server_default="us-east")
    audit_retention_days: Mapped[int] = mapped_column(Integer, nullable=False, server_default="365")
    enforce_mfa: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    ip_allowlist: Mapped[list[str]] = mapped_column(
        ARRAY(Text), nullable=False, server_default=text("'{}'::text[]")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
