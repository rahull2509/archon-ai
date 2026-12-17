"""FastAPI routes for Phase 9 Commercial SaaS (plans, billing, webhooks, notifications, admin, enterprise)."""

from __future__ import annotations

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, Query, Request, Response

from archon_api.core.db.dependencies import get_session_factory
from archon_api.modules.billing import service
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
    UsageSummaryDTO,
)
from archon_api.modules.tenancy.api import OrgPrincipal, Permission, require_org_permission

router = APIRouter(prefix="/v1", tags=["commercial-saas"])


@router.get("/billing/plans", response_model=list[PlanDTO])
async def get_plans(request: Request) -> list[PlanDTO]:
    return await service.list_plans(get_session_factory(request))


@router.post("/webhooks/stripe")
async def post_stripe_webhook(
    request: Request,
    stripe_signature: Annotated[str | None, Header(alias="Stripe-Signature")] = None,
) -> dict[str, Any]:
    raw_body = await request.body()
    secret_obj = request.app.state.settings.stripe_webhook_secret
    secret = secret_obj.get_secret_value() if secret_obj is not None else None
    return await service.process_stripe_webhook(
        get_session_factory(request),
        raw_body=raw_body,
        signature_header=stripe_signature,
        webhook_secret=secret,
    )


@router.get("/orgs/{org_id}/billing/subscription", response_model=SubscriptionDTO)
async def get_org_subscription(
    request: Request,
    principal: Annotated[OrgPrincipal, Depends(require_org_permission(Permission.ORG_VIEW))],
) -> SubscriptionDTO:
    return await service.get_subscription(get_session_factory(request), principal=principal)


@router.post("/orgs/{org_id}/billing/subscription", response_model=SubscriptionDTO)
async def post_org_subscription(
    request: Request,
    payload: ChangeSubscriptionRequest,
    principal: Annotated[OrgPrincipal, Depends(require_org_permission(Permission.ORG_BILLING))],
) -> SubscriptionDTO:
    return await service.change_subscription_plan(
        get_session_factory(request), principal=principal, payload=payload
    )


@router.get("/orgs/{org_id}/billing/usage", response_model=UsageSummaryDTO)
async def get_org_usage(
    request: Request,
    principal: Annotated[OrgPrincipal, Depends(require_org_permission(Permission.ORG_VIEW))],
) -> UsageSummaryDTO:
    return await service.get_usage_summary(get_session_factory(request), principal=principal)


@router.post("/orgs/{org_id}/billing/usage", response_model=UsageSummaryDTO)
async def post_org_usage(
    request: Request,
    payload: RecordUsageRequest,
    principal: Annotated[OrgPrincipal, Depends(require_org_permission(Permission.ORG_MANAGE))],
) -> UsageSummaryDTO:
    return await service.record_usage_event(
        get_session_factory(request), principal=principal, payload=payload
    )


@router.get("/orgs/{org_id}/billing/invoices", response_model=list[InvoiceDTO])
async def get_org_invoices(
    request: Request,
    principal: Annotated[OrgPrincipal, Depends(require_org_permission(Permission.ORG_VIEW))],
) -> list[InvoiceDTO]:
    return await service.list_invoices(get_session_factory(request), principal=principal)


@router.get("/orgs/{org_id}/notifications", response_model=list[NotificationDTO])
async def get_org_notifications(
    request: Request,
    principal: Annotated[OrgPrincipal, Depends(require_org_permission(Permission.ORG_VIEW))],
) -> list[NotificationDTO]:
    return await service.list_notifications(get_session_factory(request), principal=principal)


@router.post("/orgs/{org_id}/notifications/{notification_id}/read", response_model=NotificationDTO)
async def post_read_notification(
    request: Request,
    notification_id: uuid.UUID,
    principal: Annotated[OrgPrincipal, Depends(require_org_permission(Permission.ORG_VIEW))],
) -> NotificationDTO:
    return await service.mark_notification_read(
        get_session_factory(request), principal=principal, notification_id=notification_id
    )


@router.post("/orgs/{org_id}/notifications/read-all")
async def post_read_all_notifications(
    request: Request,
    principal: Annotated[OrgPrincipal, Depends(require_org_permission(Permission.ORG_VIEW))],
) -> dict[str, int]:
    count = await service.mark_all_notifications_read(get_session_factory(request), principal=principal)
    return {"marked_read": count}


@router.get("/orgs/{org_id}/admin/overview", response_model=AdminOverviewDTO)
async def get_org_admin_overview(
    request: Request,
    principal: Annotated[OrgPrincipal, Depends(require_org_permission(Permission.ORG_MANAGE))],
) -> AdminOverviewDTO:
    return await service.get_admin_overview(get_session_factory(request), principal=principal)


@router.get("/orgs/{org_id}/enterprise", response_model=EnterpriseSettingsDTO)
async def get_org_enterprise(
    request: Request,
    principal: Annotated[OrgPrincipal, Depends(require_org_permission(Permission.ORG_MANAGE))],
) -> EnterpriseSettingsDTO:
    return await service.get_enterprise_settings(get_session_factory(request), principal=principal)


@router.patch("/orgs/{org_id}/enterprise", response_model=EnterpriseSettingsDTO)
async def patch_org_enterprise(
    request: Request,
    payload: UpdateEnterpriseSettingsRequest,
    principal: Annotated[OrgPrincipal, Depends(require_org_permission(Permission.ORG_MANAGE))],
) -> EnterpriseSettingsDTO:
    return await service.update_enterprise_settings(
        get_session_factory(request), principal=principal, payload=payload
    )


@router.get("/orgs/{org_id}/audit/events", response_model=list[AuditEventDTO])
async def get_org_audit_events(
    request: Request,
    principal: Annotated[OrgPrincipal, Depends(require_org_permission(Permission.AUDIT_VIEW))],
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
) -> list[AuditEventDTO]:
    return await service.list_audit_events(get_session_factory(request), principal=principal, limit=limit)


@router.get("/orgs/{org_id}/audit/export.csv")
async def get_org_audit_csv(
    request: Request,
    principal: Annotated[OrgPrincipal, Depends(require_org_permission(Permission.AUDIT_VIEW))],
) -> Response:
    filename, csv_text = await service.export_audit_csv(get_session_factory(request), principal=principal)
    return Response(
        content=csv_text,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
