"""Service layer for Phase 9 Commercial SaaS (billing, usage, webhooks, notifications, admin, enterprise)."""

from __future__ import annotations

import csv
import io
import json
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any, Literal, cast

from sqlalchemy import desc, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from archon_api.core.db.tenancy import TenantContext, tenant_transaction, unscoped_transaction
from archon_api.core.errors import BadRequestError, NotFoundError
from archon_api.core.ids import new_uuid7
from archon_api.modules.ai.models import AIRun
from archon_api.modules.audit.api import record_audit_event
from archon_api.modules.audit.models import AuditEvent
from archon_api.modules.billing.models import (
    EnterpriseSettingsRecord,
    InvoiceRecord,
    NotificationRecord,
    PlanRecord,
    SubscriptionRecord,
    UsageEventRecord,
    WebhookEventRecord,
)
from archon_api.modules.billing.schemas import (
    AdminOverviewDTO,
    AuditEventDTO,
    ChangeSubscriptionRequest,
    EnterpriseSettingsDTO,
    InvoiceDTO,
    NotificationDTO,
    PlanDTO,
    RecordUsageRequest,
    SubscriptionDTO,
    UpdateEnterpriseSettingsRequest,
    UsageMeterItemDTO,
    UsageSummaryDTO,
)
from archon_api.modules.billing.security import WebhookSignatureError, verify_stripe_signature
from archon_api.modules.construction.models import EstimateRecord
from archon_api.modules.design.models import DesignModel
from archon_api.modules.projects.models import Project
from archon_api.modules.tenancy.api import OrgPrincipal
from archon_api.modules.tenancy.models import Membership


def _to_plan_dto(p: PlanRecord) -> PlanDTO:
    return PlanDTO(
        code=p.code,
        name=p.name,
        description=p.description,
        monthly_price_cents=p.monthly_price_cents,
        annual_price_cents=p.annual_price_cents,
        currency=p.currency,
        seat_limit=p.seat_limit,
        project_limit=p.project_limit,
        ai_runs_per_month=p.ai_runs_per_month,
        exports_per_month=p.exports_per_month,
        features=dict(p.features or {}),
    )


async def _ensure_subscription(
    session: AsyncSession, *, org_id: uuid.UUID
) -> tuple[SubscriptionRecord, PlanRecord]:
    sub = await session.scalar(select(SubscriptionRecord).where(SubscriptionRecord.org_id == org_id))
    if sub is None:
        now = datetime.now(UTC)
        sub = SubscriptionRecord(
            id=new_uuid7(),
            org_id=org_id,
            plan_code="free",
            status="active",
            billing_interval="monthly",
            provider="stripe",
            current_period_start=now,
            current_period_end=now + timedelta(days=30),
        )
        session.add(sub)
        await session.flush()
    plan = await session.scalar(select(PlanRecord).where(PlanRecord.code == sub.plan_code))
    if plan is None:
        raise NotFoundError(f"Plan {sub.plan_code!r} not found.", code="PLAN_NOT_FOUND")
    return sub, plan


async def list_plans(factory: async_sessionmaker[AsyncSession]) -> list[PlanDTO]:
    async with unscoped_transaction(factory) as session:
        rows = (
            await session.scalars(
                select(PlanRecord)
                .where(PlanRecord.is_active.is_(True))
                .order_by(PlanRecord.monthly_price_cents)
            )
        ).all()
        return [_to_plan_dto(p) for p in rows]


async def get_subscription(
    factory: async_sessionmaker[AsyncSession], *, principal: OrgPrincipal
) -> SubscriptionDTO:
    ctx = TenantContext(org_id=principal.org_id, user_id=principal.user.user_id)
    async with tenant_transaction(factory, ctx) as session:
        sub, plan = await _ensure_subscription(session, org_id=principal.org_id)
        return SubscriptionDTO(
            id=sub.id,
            org_id=sub.org_id,
            plan_code=sub.plan_code,
            plan_name=plan.name,
            status=sub.status,
            billing_interval=cast(Literal["monthly", "annual"], sub.billing_interval),
            provider=sub.provider,
            current_period_start=sub.current_period_start,
            current_period_end=sub.current_period_end,
            cancel_at_period_end=sub.cancel_at_period_end,
            entitlements=_to_plan_dto(plan),
        )


async def change_subscription_plan(
    factory: async_sessionmaker[AsyncSession],
    *,
    principal: OrgPrincipal,
    payload: ChangeSubscriptionRequest,
) -> SubscriptionDTO:
    ctx = TenantContext(org_id=principal.org_id, user_id=principal.user.user_id)
    async with tenant_transaction(factory, ctx) as session:
        plan = await session.scalar(select(PlanRecord).where(PlanRecord.code == payload.plan_code))
        if plan is None:
            raise NotFoundError(f"Unknown plan {payload.plan_code!r}.", code="PLAN_NOT_FOUND")
        sub, _old_plan = await _ensure_subscription(session, org_id=principal.org_id)
        old_code = sub.plan_code
        now = datetime.now(UTC)
        sub.plan_code = plan.code
        sub.billing_interval = payload.billing_interval
        sub.cancel_at_period_end = payload.cancel_at_period_end
        sub.status = "active"
        sub.current_period_start = now
        sub.current_period_end = now + timedelta(days=365 if payload.billing_interval == "annual" else 30)
        sub.updated_at = now

        price = plan.annual_price_cents if payload.billing_interval == "annual" else plan.monthly_price_cents
        if price > 0:
            inv_no = f"INV-{now.strftime('%Y%m')}-{new_uuid7().hex[:6].upper()}"
            session.add(
                InvoiceRecord(
                    id=new_uuid7(),
                    org_id=principal.org_id,
                    invoice_number=inv_no,
                    plan_code=plan.code,
                    status="paid",
                    currency=plan.currency,
                    amount_due_cents=price,
                    amount_paid_cents=price,
                    issued_at=now,
                    paid_at=now,
                )
            )
        session.add(
            NotificationRecord(
                id=new_uuid7(),
                org_id=principal.org_id,
                user_id=None,
                kind="billing",
                title=f"Subscription updated to {plan.name}",
                body=f"Plan changed from {old_code} to {plan.code} ({payload.billing_interval}).",
                link_path="/settings/billing",
            )
        )
        await record_audit_event(
            session,
            org_id=principal.org_id,
            actor_user_id=principal.user.user_id,
            actor_kind="user",
            action="billing.subscription.updated",
            resource_type="subscription",
            resource_id=str(sub.id),
            details={
                "old_plan": old_code,
                "new_plan": plan.code,
                "interval": payload.billing_interval,
                "amount_cents": price,
            },
        )
        await session.flush()
        return SubscriptionDTO(
            id=sub.id,
            org_id=sub.org_id,
            plan_code=sub.plan_code,
            plan_name=plan.name,
            status=sub.status,
            billing_interval=payload.billing_interval,
            provider=sub.provider,
            current_period_start=sub.current_period_start,
            current_period_end=sub.current_period_end,
            cancel_at_period_end=sub.cancel_at_period_end,
            entitlements=_to_plan_dto(plan),
        )


async def record_usage_event(
    factory: async_sessionmaker[AsyncSession],
    *,
    principal: OrgPrincipal,
    payload: RecordUsageRequest,
) -> UsageSummaryDTO:
    ctx = TenantContext(org_id=principal.org_id, user_id=principal.user.user_id)
    async with tenant_transaction(factory, ctx) as session:
        session.add(
            UsageEventRecord(
                id=new_uuid7(),
                org_id=principal.org_id,
                actor_user_id=principal.user.user_id,
                metric=payload.metric,
                quantity=payload.quantity,
                details=payload.details,
            )
        )
        await session.flush()
    return await get_usage_summary(factory, principal=principal)


def _meter(metric: str, used: int, limit: int) -> UsageMeterItemDTO:
    pct = round((used / limit) * 100.0, 1) if limit > 0 else 0.0
    return UsageMeterItemDTO(
        metric=metric, used=used, limit=limit, utilization_pct=pct, over_quota=used > limit
    )


async def get_usage_summary(
    factory: async_sessionmaker[AsyncSession], *, principal: OrgPrincipal
) -> UsageSummaryDTO:
    ctx = TenantContext(org_id=principal.org_id, user_id=principal.user.user_id)
    async with tenant_transaction(factory, ctx) as session:
        sub, plan = await _ensure_subscription(session, org_id=principal.org_id)
        rows = (
            await session.execute(
                select(UsageEventRecord.metric, func.coalesce(func.sum(UsageEventRecord.quantity), 0))
                .where(
                    UsageEventRecord.org_id == principal.org_id,
                    UsageEventRecord.recorded_at >= sub.current_period_start,
                )
                .group_by(UsageEventRecord.metric)
            )
        ).all()
        by_metric = {str(r[0]): int(r[1]) for r in rows}

        seat_cnt = int(
            (
                await session.scalar(
                    select(func.count(Membership.id)).where(
                        Membership.org_id == principal.org_id, Membership.status == "active"
                    )
                )
            )
            or 0
        )
        proj_cnt = int(
            (
                await session.scalar(
                    select(func.count(Project.id)).where(
                        Project.org_id == principal.org_id, Project.deleted_at.is_(None)
                    )
                )
            )
            or 0
        )
        exports_used = (
            by_metric.get("export_dxf", 0) + by_metric.get("export_ifc4", 0) + by_metric.get("export_pdf", 0)
        )
        meters = [
            _meter("seats", seat_cnt, plan.seat_limit),
            _meter("projects", proj_cnt, plan.project_limit),
            _meter("ai_runs", by_metric.get("ai_run", 0), plan.ai_runs_per_month),
            _meter("exports", exports_used, plan.exports_per_month),
        ]
        return UsageSummaryDTO(
            org_id=principal.org_id,
            plan_code=plan.code,
            period_start=sub.current_period_start,
            period_end=sub.current_period_end,
            meters=meters,
        )


async def list_invoices(
    factory: async_sessionmaker[AsyncSession], *, principal: OrgPrincipal
) -> list[InvoiceDTO]:
    ctx = TenantContext(org_id=principal.org_id, user_id=principal.user.user_id)
    async with tenant_transaction(factory, ctx) as session:
        rows = (
            await session.scalars(
                select(InvoiceRecord)
                .where(InvoiceRecord.org_id == principal.org_id)
                .order_by(desc(InvoiceRecord.issued_at))
                .limit(50)
            )
        ).all()
        return [
            InvoiceDTO(
                id=r.id,
                invoice_number=r.invoice_number,
                plan_code=r.plan_code,
                status=r.status,
                currency=r.currency,
                amount_due_cents=r.amount_due_cents,
                amount_paid_cents=r.amount_paid_cents,
                issued_at=r.issued_at,
                paid_at=r.paid_at,
            )
            for r in rows
        ]


async def process_stripe_webhook(
    factory: async_sessionmaker[AsyncSession],
    *,
    raw_body: bytes,
    signature_header: str | None,
    webhook_secret: str | None,
) -> dict[str, Any]:
    """Verify HMAC-SHA256 Stripe signature, enforce idempotency, and apply billing state update."""
    try:
        verify_stripe_signature(raw_body, signature_header, webhook_secret)
    except WebhookSignatureError as exc:
        raise BadRequestError(str(exc), code="INVALID_WEBHOOK_SIGNATURE") from exc

    try:
        event = json.loads(raw_body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise BadRequestError("Webhook body is not valid JSON.", code="INVALID_WEBHOOK_PAYLOAD") from exc

    event_id = str(event.get("id") or "")
    event_type = str(event.get("type") or "")
    if not event_id or not event_type:
        raise BadRequestError("Webhook event missing 'id' or 'type'.", code="INVALID_WEBHOOK_PAYLOAD")

    # 1. Idempotency receipt check (platform-scoped table)
    try:
        async with unscoped_transaction(factory) as session:
            session.add(
                WebhookEventRecord(
                    id=new_uuid7(),
                    provider="stripe",
                    event_id=event_id,
                    event_type=event_type,
                    status="processed",
                    payload=event,
                )
            )
            await session.flush()
    except IntegrityError:
        return {"received": True, "duplicate": True, "event_id": event_id}

    # 2. Apply tenant-scoped subscription update if org_id metadata is present
    data_obj = (event.get("data") or {}).get("object") or {}
    meta = data_obj.get("metadata") or {}
    org_id_raw = meta.get("org_id")
    if org_id_raw:
        try:
            org_uuid = uuid.UUID(str(org_id_raw))
        except ValueError:
            return {"received": True, "duplicate": False, "event_id": event_id}

        ctx = TenantContext(org_id=org_uuid, user_id=None)
        async with tenant_transaction(factory, ctx) as session:
            sub, _plan = await _ensure_subscription(session, org_id=org_uuid)
            if event_type in ("checkout.session.completed", "customer.subscription.updated"):
                plan_code = str(meta.get("plan_code") or sub.plan_code)
                if plan_code in ("free", "pro", "studio", "enterprise"):
                    sub.plan_code = plan_code
                sub.status = str(data_obj.get("status") or "active")
                if sub.status not in ("trialing", "active", "past_due", "canceled"):
                    sub.status = "active"
                sub.provider_subscription_id = str(data_obj.get("id") or sub.provider_subscription_id or "")
            elif event_type == "invoice.payment_failed":
                sub.status = "past_due"
            elif event_type == "customer.subscription.deleted":
                sub.status = "canceled"
                sub.plan_code = "free"
            sub.updated_at = datetime.now(UTC)
            await record_audit_event(
                session,
                org_id=org_uuid,
                actor_user_id=None,
                actor_kind="system",
                action=f"billing.webhook.{event_type}",
                resource_type="subscription",
                resource_id=str(sub.id),
                details={"event_id": event_id, "status": sub.status, "plan_code": sub.plan_code},
            )
            await session.flush()

    return {"received": True, "duplicate": False, "event_id": event_id, "event_type": event_type}


# ------------------------------------------------------------------ Notifications


async def list_notifications(
    factory: async_sessionmaker[AsyncSession], *, principal: OrgPrincipal
) -> list[NotificationDTO]:
    ctx = TenantContext(org_id=principal.org_id, user_id=principal.user.user_id)
    async with tenant_transaction(factory, ctx) as session:
        rows = (
            await session.scalars(
                select(NotificationRecord)
                .where(
                    NotificationRecord.org_id == principal.org_id,
                    (NotificationRecord.user_id.is_(None))
                    | (NotificationRecord.user_id == principal.user.user_id),
                )
                .order_by(desc(NotificationRecord.created_at))
                .limit(50)
            )
        ).all()
        return [
            NotificationDTO(
                id=r.id,
                kind=r.kind,
                title=r.title,
                body=r.body,
                link_path=r.link_path,
                is_read=r.is_read,
                read_at=r.read_at,
                created_at=r.created_at,
            )
            for r in rows
        ]


async def mark_notification_read(
    factory: async_sessionmaker[AsyncSession],
    *,
    principal: OrgPrincipal,
    notification_id: uuid.UUID,
) -> NotificationDTO:
    ctx = TenantContext(org_id=principal.org_id, user_id=principal.user.user_id)
    async with tenant_transaction(factory, ctx) as session:
        rec = await session.scalar(
            select(NotificationRecord).where(
                NotificationRecord.id == notification_id, NotificationRecord.org_id == principal.org_id
            )
        )
        if rec is None:
            raise NotFoundError("Notification not found.", code="NOTIFICATION_NOT_FOUND")
        rec.is_read = True
        rec.read_at = datetime.now(UTC)
        await session.flush()
        return NotificationDTO(
            id=rec.id,
            kind=rec.kind,
            title=rec.title,
            body=rec.body,
            link_path=rec.link_path,
            is_read=rec.is_read,
            read_at=rec.read_at,
            created_at=rec.created_at,
        )


async def mark_all_notifications_read(
    factory: async_sessionmaker[AsyncSession], *, principal: OrgPrincipal
) -> int:
    ctx = TenantContext(org_id=principal.org_id, user_id=principal.user.user_id)
    async with tenant_transaction(factory, ctx) as session:
        res = await session.execute(
            update(NotificationRecord)
            .where(NotificationRecord.org_id == principal.org_id, NotificationRecord.is_read.is_(False))
            .values(is_read=True, read_at=datetime.now(UTC))
        )
        return int(getattr(res, "rowcount", 0))


# ------------------------------------------------------------------ Admin, Audit & Enterprise


async def get_admin_overview(
    factory: async_sessionmaker[AsyncSession], *, principal: OrgPrincipal
) -> AdminOverviewDTO:
    ctx = TenantContext(org_id=principal.org_id, user_id=principal.user.user_id)
    async with tenant_transaction(factory, ctx) as session:
        sub, plan = await _ensure_subscription(session, org_id=principal.org_id)
        active_members = int(
            (
                await session.scalar(
                    select(func.count(Membership.id)).where(
                        Membership.org_id == principal.org_id, Membership.status == "active"
                    )
                )
            )
            or 0
        )
        total_projects = int(
            (
                await session.scalar(
                    select(func.count(Project.id)).where(
                        Project.org_id == principal.org_id, Project.deleted_at.is_(None)
                    )
                )
            )
            or 0
        )
        total_models = int(
            (
                await session.scalar(
                    select(func.count(DesignModel.id)).where(DesignModel.org_id == principal.org_id)
                )
            )
            or 0
        )
        total_ai_runs = int(
            (await session.scalar(select(func.count(AIRun.id)).where(AIRun.org_id == principal.org_id))) or 0
        )
        total_estimates = int(
            (
                await session.scalar(
                    select(func.count(EstimateRecord.id)).where(EstimateRecord.org_id == principal.org_id)
                )
            )
            or 0
        )
        unread_notifs = int(
            (
                await session.scalar(
                    select(func.count(NotificationRecord.id)).where(
                        NotificationRecord.org_id == principal.org_id,
                        NotificationRecord.is_read.is_(False),
                    )
                )
            )
            or 0
        )
        audits = (
            await session.scalars(
                select(AuditEvent)
                .where(AuditEvent.org_id == principal.org_id)
                .order_by(desc(AuditEvent.created_at))
                .limit(20)
            )
        ).all()

        return AdminOverviewDTO(
            org_id=principal.org_id,
            plan_code=plan.code,
            plan_name=plan.name,
            subscription_status=sub.status,
            active_members=active_members,
            total_projects=total_projects,
            total_models=total_models,
            total_ai_runs=total_ai_runs,
            total_estimates=total_estimates,
            unread_notifications=unread_notifs,
            recent_audit_events=[
                AuditEventDTO(
                    id=a.id,
                    actor_user_id=a.actor_user_id,
                    actor_kind=a.actor_kind,
                    action=a.action,
                    resource_type=a.resource_type,
                    resource_id=a.resource_id,
                    details=dict(a.details or {}),
                    created_at=a.created_at,
                )
                for a in audits
            ],
        )


def _to_enterprise_dto(rec: EnterpriseSettingsRecord) -> EnterpriseSettingsDTO:
    return EnterpriseSettingsDTO(
        org_id=rec.org_id,
        sso_enabled=rec.sso_enabled,
        sso_provider=cast(Literal["none", "saml", "oidc"], rec.sso_provider),
        sso_issuer_url=rec.sso_issuer_url,
        sso_domain=rec.sso_domain,
        scim_enabled=rec.scim_enabled,
        data_residency_region=cast(Literal["us-east", "eu-central", "ap-south"], rec.data_residency_region),
        audit_retention_days=rec.audit_retention_days,
        enforce_mfa=rec.enforce_mfa,
        ip_allowlist=list(rec.ip_allowlist or []),
        updated_at=rec.updated_at,
    )


async def get_enterprise_settings(
    factory: async_sessionmaker[AsyncSession], *, principal: OrgPrincipal
) -> EnterpriseSettingsDTO:
    ctx = TenantContext(org_id=principal.org_id, user_id=principal.user.user_id)
    async with tenant_transaction(factory, ctx) as session:
        rec = await session.scalar(
            select(EnterpriseSettingsRecord).where(EnterpriseSettingsRecord.org_id == principal.org_id)
        )
        if rec is None:
            rec = EnterpriseSettingsRecord(id=new_uuid7(), org_id=principal.org_id)
            session.add(rec)
            await session.flush()
        return _to_enterprise_dto(rec)


async def update_enterprise_settings(
    factory: async_sessionmaker[AsyncSession],
    *,
    principal: OrgPrincipal,
    payload: UpdateEnterpriseSettingsRequest,
) -> EnterpriseSettingsDTO:
    ctx = TenantContext(org_id=principal.org_id, user_id=principal.user.user_id)
    async with tenant_transaction(factory, ctx) as session:
        rec = await session.scalar(
            select(EnterpriseSettingsRecord).where(EnterpriseSettingsRecord.org_id == principal.org_id)
        )
        if rec is None:
            rec = EnterpriseSettingsRecord(id=new_uuid7(), org_id=principal.org_id)
            session.add(rec)
            await session.flush()

        for field_name in (
            "sso_enabled",
            "sso_provider",
            "sso_issuer_url",
            "sso_domain",
            "scim_enabled",
            "data_residency_region",
            "audit_retention_days",
            "enforce_mfa",
            "ip_allowlist",
        ):
            val = getattr(payload, field_name)
            if val is not None:
                setattr(rec, field_name, val)
        rec.updated_at = datetime.now(UTC)

        await record_audit_event(
            session,
            org_id=principal.org_id,
            actor_user_id=principal.user.user_id,
            actor_kind="user",
            action="enterprise.settings.updated",
            resource_type="enterprise_settings",
            resource_id=str(rec.id),
            details={"sso_enabled": rec.sso_enabled, "residency": rec.data_residency_region},
        )
        await session.flush()
        return _to_enterprise_dto(rec)


async def list_audit_events(
    factory: async_sessionmaker[AsyncSession], *, principal: OrgPrincipal, limit: int = 100
) -> list[AuditEventDTO]:
    ctx = TenantContext(org_id=principal.org_id, user_id=principal.user.user_id)
    async with tenant_transaction(factory, ctx) as session:
        rows = (
            await session.scalars(
                select(AuditEvent)
                .where(AuditEvent.org_id == principal.org_id)
                .order_by(desc(AuditEvent.created_at))
                .limit(min(limit, 500))
            )
        ).all()
        return [
            AuditEventDTO(
                id=a.id,
                actor_user_id=a.actor_user_id,
                actor_kind=a.actor_kind,
                action=a.action,
                resource_type=a.resource_type,
                resource_id=a.resource_id,
                details=dict(a.details or {}),
                created_at=a.created_at,
            )
            for a in rows
        ]


async def export_audit_csv(
    factory: async_sessionmaker[AsyncSession], *, principal: OrgPrincipal
) -> tuple[str, str]:
    events = await list_audit_events(factory, principal=principal, limit=500)
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "Timestamp",
            "Event ID",
            "Actor Kind",
            "Actor User ID",
            "Action",
            "Resource Type",
            "Resource ID",
            "Details",
        ]
    )
    for ev in events:
        writer.writerow(
            [
                ev.created_at.isoformat(),
                str(ev.id),
                ev.actor_kind,
                str(ev.actor_user_id or ""),
                ev.action,
                ev.resource_type,
                ev.resource_id,
                json.dumps(ev.details, sort_keys=True),
            ]
        )
    return f"archon-audit-{principal.org_id.hex[:8]}.csv", buf.getvalue()
