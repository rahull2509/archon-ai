"""Project management HTTP endpoints (/v1/orgs/{org_id}/projects/...)."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response, status

from archon_api.core.db.dependencies import get_session_factory
from archon_api.modules.projects import service
from archon_api.modules.projects.schemas import (
    AddProjectMemberRequest,
    CreateProjectRequest,
    ProjectListResponse,
    ProjectMemberResponse,
    ProjectResponse,
    ProjectSortField,
    ProjectStatusFilter,
    SortOrder,
    UpdateProjectMemberRequest,
    UpdateProjectRequest,
)
from archon_api.modules.tenancy.api import (
    OrgPrincipal,
    Permission,
    ProjectPrincipal,
    require_org_permission,
    require_project_permission,
)

router = APIRouter(prefix="/v1/orgs/{org_id}/projects", tags=["projects"])


def _client_meta(request: Request) -> tuple[str | None, str | None]:
    return (request.client.host if request.client else None, request.headers.get("User-Agent"))


@router.post("", response_model=ProjectResponse, status_code=status.HTTP_201_CREATED)
async def create_project(
    request: Request,
    payload: CreateProjectRequest,
    principal: Annotated[OrgPrincipal, Depends(require_org_permission(Permission.PROJECTS_CREATE))],
) -> ProjectResponse:
    ip, ua = _client_meta(request)
    return await service.create_project(
        get_session_factory(request),
        principal=principal,
        name=payload.name,
        description=payload.description,
        ip_address=ip,
        user_agent=ua,
    )


@router.get("", response_model=ProjectListResponse)
async def list_projects(
    request: Request,
    principal: Annotated[OrgPrincipal, Depends(require_org_permission(Permission.PROJECTS_VIEW))],
    *,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    cursor: Annotated[str | None, Query()] = None,
    q: Annotated[str | None, Query(max_length=120)] = None,
    status_filter: Annotated[ProjectStatusFilter, Query(alias="status")] = "active",
    sort_by: Annotated[ProjectSortField, Query()] = "updated_at",
    sort_order: Annotated[SortOrder, Query()] = "desc",
) -> ProjectListResponse:
    return await service.list_projects(
        get_session_factory(request),
        principal=principal,
        limit=limit,
        cursor=cursor,
        search=q,
        status_filter=status_filter,
        sort_by=sort_by,
        sort_order=sort_order,
    )


@router.get("/{project_id}", response_model=ProjectResponse)
async def get_project(
    request: Request,
    principal: Annotated[ProjectPrincipal, Depends(require_project_permission(Permission.PROJECTS_VIEW))],
) -> ProjectResponse:
    return await service.get_project(get_session_factory(request), principal=principal)


@router.patch("/{project_id}", response_model=ProjectResponse)
async def patch_project(
    request: Request,
    payload: UpdateProjectRequest,
    principal: Annotated[ProjectPrincipal, Depends(require_project_permission(Permission.PROJECTS_UPDATE))],
) -> ProjectResponse:
    ip, ua = _client_meta(request)
    return await service.update_project(
        get_session_factory(request),
        principal=principal,
        name=payload.name,
        description=payload.description,
        set_description="description" in payload.model_fields_set,
        ip_address=ip,
        user_agent=ua,
    )


@router.post("/{project_id}/archive", response_model=ProjectResponse)
async def archive_project(
    request: Request,
    principal: Annotated[ProjectPrincipal, Depends(require_project_permission(Permission.PROJECTS_ARCHIVE))],
) -> ProjectResponse:
    ip, ua = _client_meta(request)
    return await service.archive_project(
        get_session_factory(request),
        principal=principal,
        ip_address=ip,
        user_agent=ua,
    )


@router.post("/{project_id}/restore", response_model=ProjectResponse)
async def restore_project(
    request: Request,
    principal: Annotated[ProjectPrincipal, Depends(require_project_permission(Permission.PROJECTS_ARCHIVE))],
) -> ProjectResponse:
    ip, ua = _client_meta(request)
    return await service.restore_project(
        get_session_factory(request),
        principal=principal,
        ip_address=ip,
        user_agent=ua,
    )


@router.delete(
    "/{project_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
)
async def delete_project(
    request: Request,
    principal: Annotated[ProjectPrincipal, Depends(require_project_permission(Permission.PROJECTS_DELETE))],
    confirm: Annotated[bool, Query()] = False,
) -> Response:
    ip, ua = _client_meta(request)
    await service.delete_project(
        get_session_factory(request),
        principal=principal,
        confirm=confirm,
        ip_address=ip,
        user_agent=ua,
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{project_id}/members", response_model=list[ProjectMemberResponse])
async def list_project_members(
    request: Request,
    principal: Annotated[ProjectPrincipal, Depends(require_project_permission(Permission.PROJECTS_VIEW))],
) -> list[ProjectMemberResponse]:
    return await service.list_project_members(get_session_factory(request), principal=principal)


@router.post(
    "/{project_id}/members",
    response_model=ProjectMemberResponse,
    status_code=status.HTTP_201_CREATED,
)
async def add_project_member(
    request: Request,
    payload: AddProjectMemberRequest,
    principal: Annotated[
        ProjectPrincipal, Depends(require_project_permission(Permission.PROJECTS_MEMBERS_MANAGE))
    ],
) -> ProjectMemberResponse:
    ip, ua = _client_meta(request)
    return await service.add_project_member(
        get_session_factory(request),
        principal=principal,
        target_user_id=payload.user_id,
        role_code=payload.role_code,
        ip_address=ip,
        user_agent=ua,
    )


@router.patch("/{project_id}/members/{member_user_id}", response_model=ProjectMemberResponse)
async def patch_project_member(
    request: Request,
    member_user_id: uuid.UUID,
    payload: UpdateProjectMemberRequest,
    principal: Annotated[
        ProjectPrincipal, Depends(require_project_permission(Permission.PROJECTS_MEMBERS_MANAGE))
    ],
) -> ProjectMemberResponse:
    ip, ua = _client_meta(request)
    return await service.update_project_member_role(
        get_session_factory(request),
        principal=principal,
        target_user_id=member_user_id,
        role_code=payload.role_code,
        ip_address=ip,
        user_agent=ua,
    )


@router.delete(
    "/{project_id}/members/{member_user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
)
async def delete_project_member(
    request: Request,
    member_user_id: uuid.UUID,
    principal: Annotated[
        ProjectPrincipal, Depends(require_project_permission(Permission.PROJECTS_MEMBERS_MANAGE))
    ],
) -> Response:
    ip, ua = _client_meta(request)
    await service.remove_project_member(
        get_session_factory(request),
        principal=principal,
        target_user_id=member_user_id,
        ip_address=ip,
        user_agent=ua,
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)
