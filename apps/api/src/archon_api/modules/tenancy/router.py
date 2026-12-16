"""Organization, membership, and invitation HTTP endpoints."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, status

from archon_api.core.db.dependencies import get_session_factory
from archon_api.core.rate_limit import rate_limit
from archon_api.modules.identity.api import AuthenticatedUser, get_current_user
from archon_api.modules.tenancy import service
from archon_api.modules.tenancy.rbac import OrgPrincipal, Permission, require_org_permission
from archon_api.modules.tenancy.schemas import (
    AcceptInvitationRequest,
    CreateInvitationRequest,
    CreateOrganizationRequest,
    InvitationCreatedResponse,
    InvitationResponse,
    MemberResponse,
    OrganizationResponse,
    SwitchOrganizationResponse,
    UpdateMemberRoleRequest,
    UpdateOrganizationRequest,
)

router = APIRouter(tags=["organizations"])


def _client_meta(request: Request) -> tuple[str | None, str | None]:
    ip = request.client.host if request.client else None
    ua = request.headers.get("User-Agent")
    return ip, ua


@router.post(
    "/v1/orgs",
    response_model=OrganizationResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit(bucket="org_create", limit=10, window_seconds=60))],
)
async def create_org(
    request: Request,
    payload: CreateOrganizationRequest,
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
) -> OrganizationResponse:
    ip, ua = _client_meta(request)
    return await service.create_organization(
        get_session_factory(request),
        user=current_user,
        name=payload.name,
        slug=payload.slug,
        ip_address=ip,
        user_agent=ua,
    )


@router.get("/v1/orgs", response_model=list[OrganizationResponse])
async def list_orgs(
    request: Request,
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
) -> list[OrganizationResponse]:
    return await service.list_user_organizations(get_session_factory(request), user=current_user)


@router.get("/v1/orgs/{org_id}", response_model=OrganizationResponse)
async def get_org(
    request: Request,
    principal: Annotated[OrgPrincipal, Depends(require_org_permission(Permission.ORG_VIEW))],
) -> OrganizationResponse:
    return await service.get_organization(get_session_factory(request), principal=principal)


@router.patch("/v1/orgs/{org_id}", response_model=OrganizationResponse)
async def patch_org(
    request: Request,
    payload: UpdateOrganizationRequest,
    principal: Annotated[OrgPrincipal, Depends(require_org_permission(Permission.ORG_MANAGE))],
) -> OrganizationResponse:
    ip, ua = _client_meta(request)
    return await service.update_organization(
        get_session_factory(request),
        principal=principal,
        name=payload.name,
        slug=payload.slug,
        ip_address=ip,
        user_agent=ua,
    )


@router.post("/v1/orgs/{org_id}/switch", response_model=SwitchOrganizationResponse)
async def switch_org(
    request: Request,
    principal: Annotated[OrgPrincipal, Depends(require_org_permission(Permission.ORG_VIEW))],
) -> SwitchOrganizationResponse:
    ip, ua = _client_meta(request)
    await service.switch_organization(
        get_session_factory(request),
        principal=principal,
        ip_address=ip,
        user_agent=ua,
    )
    return SwitchOrganizationResponse(active_org_id=principal.org_id, role_code=principal.role_code)


@router.get("/v1/orgs/{org_id}/members", response_model=list[MemberResponse])
async def list_org_members(
    request: Request,
    principal: Annotated[OrgPrincipal, Depends(require_org_permission(Permission.MEMBERS_VIEW))],
) -> list[MemberResponse]:
    return await service.list_members(get_session_factory(request), principal=principal)


@router.patch("/v1/orgs/{org_id}/members/{member_user_id}", response_model=MemberResponse)
async def patch_member_role(
    request: Request,
    member_user_id: uuid.UUID,
    payload: UpdateMemberRoleRequest,
    principal: Annotated[OrgPrincipal, Depends(require_org_permission(Permission.MEMBERS_MANAGE))],
) -> MemberResponse:
    ip, ua = _client_meta(request)
    return await service.update_member_role(
        get_session_factory(request),
        principal=principal,
        target_user_id=member_user_id,
        new_role=payload.role_code,
        ip_address=ip,
        user_agent=ua,
    )


@router.delete(
    "/v1/orgs/{org_id}/members/{member_user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
)
async def delete_org_member(
    request: Request,
    member_user_id: uuid.UUID,
    principal: Annotated[OrgPrincipal, Depends(require_org_permission(Permission.MEMBERS_MANAGE))],
) -> Response:
    ip, ua = _client_meta(request)
    await service.remove_member(
        get_session_factory(request),
        principal=principal,
        target_user_id=member_user_id,
        ip_address=ip,
        user_agent=ua,
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/v1/orgs/{org_id}/invitations",
    response_model=InvitationCreatedResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit(bucket="org_invite", limit=20, window_seconds=60))],
)
async def create_org_invitation(
    request: Request,
    payload: CreateInvitationRequest,
    principal: Annotated[OrgPrincipal, Depends(require_org_permission(Permission.MEMBERS_INVITE))],
) -> InvitationCreatedResponse:
    ip, ua = _client_meta(request)
    return await service.create_invitation(
        get_session_factory(request),
        principal=principal,
        email=payload.email,
        role_code=payload.role_code,
        expires_in_days=payload.expires_in_days,
        ip_address=ip,
        user_agent=ua,
    )


@router.get("/v1/orgs/{org_id}/invitations", response_model=list[InvitationResponse])
async def list_org_invitations(
    request: Request,
    principal: Annotated[OrgPrincipal, Depends(require_org_permission(Permission.MEMBERS_VIEW))],
) -> list[InvitationResponse]:
    return await service.list_invitations(get_session_factory(request), principal=principal)


@router.delete(
    "/v1/orgs/{org_id}/invitations/{invitation_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
)
async def delete_org_invitation(
    request: Request,
    invitation_id: uuid.UUID,
    principal: Annotated[OrgPrincipal, Depends(require_org_permission(Permission.MEMBERS_MANAGE))],
) -> Response:
    ip, ua = _client_meta(request)
    await service.revoke_invitation(
        get_session_factory(request),
        principal=principal,
        invitation_id=invitation_id,
        ip_address=ip,
        user_agent=ua,
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/v1/invitations/accept",
    response_model=OrganizationResponse,
    dependencies=[Depends(rate_limit(bucket="invitation_accept", limit=10, window_seconds=60))],
)
async def accept_org_invitation(
    request: Request,
    payload: AcceptInvitationRequest,
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
) -> OrganizationResponse:
    ip, ua = _client_meta(request)
    return await service.accept_invitation(
        get_session_factory(request),
        user=current_user,
        raw_token=payload.token,
        ip_address=ip,
        user_agent=ua,
    )
