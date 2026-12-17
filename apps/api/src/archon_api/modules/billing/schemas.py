"""Pydantic DTOs for Phase 9 Commercial SaaS (plans, billing, usage, notifications, admin, enterprise)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class PlanDTO(BaseModel):
    code: str
    name: str
    description: str
    monthly_price_cents: int
    annual_price_cents: int
    currency: str
    seat_limit: int
    project_limit: int
    ai_runs_per_month: int
    exports_per_month: int
    features: dict[str, Any]


class SubscriptionDTO(BaseModel):
    id: uuid.UUID
    org_id: uuid.UUID
    plan_code: str
    plan_name: str
    status: str
    billing_interval: Literal["monthly", "annual"]
    provider: str
    current_period_start: datetime
    current_period_end: datetime
    cancel_at_period_end: bool
    entitlements: PlanDTO


class ChangeSubscriptionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    plan_code: Literal["free", "pro", "studio", "enterprise"]
    billing_interval: Literal["monthly", "annual"] = "monthly"
    cancel_at_period_end: bool = False


class RecordUsageRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    metric: Literal[
        "ai_run", "export_dxf", "export_ifc4", "export_pdf", "boq_estimate", "storage_mb", "seat_active"
    ]
    quantity: int = Field(default=1, ge=1, le=100_000)
    details: dict[str, Any] = Field(default_factory=dict)


class UsageMeterItemDTO(BaseModel):
    metric: str
    used: int
    limit: int
    utilization_pct: float
    over_quota: bool


class UsageSummaryDTO(BaseModel):
    org_id: uuid.UUID
    plan_code: str
    period_start: datetime
    period_end: datetime
    meters: list[UsageMeterItemDTO]


class InvoiceDTO(BaseModel):
    id: uuid.UUID
    invoice_number: str
    plan_code: str
    status: str
    currency: str
    amount_due_cents: int
    amount_paid_cents: int
    issued_at: datetime
    paid_at: datetime | None


class NotificationDTO(BaseModel):
    id: uuid.UUID
    kind: str
    title: str
    body: str
    link_path: str | None
    is_read: bool
    read_at: datetime | None
    created_at: datetime


class EnterpriseSettingsDTO(BaseModel):
    org_id: uuid.UUID
    sso_enabled: bool
    sso_provider: Literal["none", "saml", "oidc"]
    sso_issuer_url: str | None
    sso_domain: str | None
    scim_enabled: bool
    data_residency_region: Literal["us-east", "eu-central", "ap-south"]
    audit_retention_days: int
    enforce_mfa: bool
    ip_allowlist: list[str]
    updated_at: datetime


class UpdateEnterpriseSettingsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sso_enabled: bool | None = None
    sso_provider: Literal["none", "saml", "oidc"] | None = None
    sso_issuer_url: str | None = Field(default=None, max_length=500)
    sso_domain: str | None = Field(default=None, max_length=200)
    scim_enabled: bool | None = None
    data_residency_region: Literal["us-east", "eu-central", "ap-south"] | None = None
    audit_retention_days: int | None = Field(default=None, ge=30, le=3650)
    enforce_mfa: bool | None = None
    ip_allowlist: list[str] | None = Field(default=None, max_length=50)


class AuditEventDTO(BaseModel):
    id: uuid.UUID
    actor_user_id: uuid.UUID | None
    actor_kind: str
    action: str
    resource_type: str
    resource_id: str
    details: dict[str, Any]
    created_at: datetime


class AdminOverviewDTO(BaseModel):
    org_id: uuid.UUID
    plan_code: str
    plan_name: str
    subscription_status: str
    active_members: int
    total_projects: int
    total_models: int
    total_ai_runs: int
    total_estimates: int
    unread_notifications: int
    recent_audit_events: list[AuditEventDTO]
