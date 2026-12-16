"""Organization-scoped and project-scoped RBAC with explicit deny-by-default enforcement.

Security invariants:
* Never trusts client-provided role claims or organization IDs.
* Resolves active membership and granted permissions from PostgreSQL on every request.
* Binds ``request.state.tenant_context`` ONLY after active membership is verified.
* Missing membership, suspended membership, or missing permission always returns 403.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable, Coroutine
from dataclasses import dataclass
from enum import StrEnum
from typing import Annotated, Any

from fastapi import Depends, Path, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from archon_api.core.db.dependencies import get_session_factory
from archon_api.core.db.tenancy import TenantContext, tenant_transaction, user_scoped_transaction
from archon_api.core.errors import ForbiddenError, NotFoundError
from archon_api.modules.identity.api import AuthenticatedUser, get_current_user
from archon_api.modules.projects.models import Project, ProjectMember
from archon_api.modules.tenancy.models import Membership, Organization, RolePermission


class RoleCode(StrEnum):
    OWNER = "owner"
    ADMIN = "admin"
    ARCHITECT = "architect"
    ENGINEER = "engineer"
    DESIGNER = "designer"
    CONTRACTOR = "contractor"
    VIEWER = "viewer"
    BILLING_ADMIN = "billing_admin"


class Permission(StrEnum):
    ORG_VIEW = "org.view"
    ORG_MANAGE = "org.manage"
    ORG_BILLING = "org.billing"
    MEMBERS_VIEW = "members.view"
    MEMBERS_INVITE = "members.invite"
    MEMBERS_MANAGE = "members.manage"
    PROJECTS_VIEW = "projects.view"
    PROJECTS_CREATE = "projects.create"
    PROJECTS_UPDATE = "projects.update"
    PROJECTS_ARCHIVE = "projects.archive"
    PROJECTS_DELETE = "projects.delete"
    PROJECTS_MEMBERS_MANAGE = "projects.members.manage"
    DESIGN_VIEW = "design.view"
    DESIGN_EDIT = "design.edit"
    DESIGN_APPROVE = "design.approve"
    ESTIMATE_VIEW = "estimate.view"
    ESTIMATE_EDIT = "estimate.edit"
    AUDIT_VIEW = "audit.view"


ADMIN_ROLES: frozenset[RoleCode] = frozenset({RoleCode.OWNER, RoleCode.ADMIN})

# Canonical permission matrix mirrored in DB seed migrations (0001 + 0002).
PERMISSION_MATRIX: dict[RoleCode, frozenset[Permission]] = {
    RoleCode.OWNER: frozenset(Permission),
    RoleCode.ADMIN: frozenset(p for p in Permission if p is not Permission.ORG_BILLING),
    RoleCode.ARCHITECT: frozenset(
        {
            Permission.ORG_VIEW,
            Permission.MEMBERS_VIEW,
            Permission.PROJECTS_VIEW,
            Permission.PROJECTS_CREATE,
            Permission.PROJECTS_UPDATE,
            Permission.PROJECTS_ARCHIVE,
            Permission.DESIGN_VIEW,
            Permission.DESIGN_EDIT,
            Permission.DESIGN_APPROVE,
            Permission.ESTIMATE_VIEW,
        }
    ),
    RoleCode.ENGINEER: frozenset(
        {
            Permission.ORG_VIEW,
            Permission.MEMBERS_VIEW,
            Permission.PROJECTS_VIEW,
            Permission.PROJECTS_UPDATE,
            Permission.DESIGN_VIEW,
            Permission.DESIGN_EDIT,
            Permission.DESIGN_APPROVE,
            Permission.ESTIMATE_VIEW,
        }
    ),
    RoleCode.DESIGNER: frozenset(
        {
            Permission.ORG_VIEW,
            Permission.MEMBERS_VIEW,
            Permission.PROJECTS_VIEW,
            Permission.PROJECTS_UPDATE,
            Permission.DESIGN_VIEW,
            Permission.DESIGN_EDIT,
            Permission.ESTIMATE_VIEW,
        }
    ),
    RoleCode.CONTRACTOR: frozenset(
        {
            Permission.ORG_VIEW,
            Permission.MEMBERS_VIEW,
            Permission.PROJECTS_VIEW,
            Permission.DESIGN_VIEW,
            Permission.ESTIMATE_VIEW,
            Permission.ESTIMATE_EDIT,
        }
    ),
    RoleCode.VIEWER: frozenset(
        {
            Permission.ORG_VIEW,
            Permission.MEMBERS_VIEW,
            Permission.PROJECTS_VIEW,
            Permission.DESIGN_VIEW,
            Permission.ESTIMATE_VIEW,
        }
    ),
    RoleCode.BILLING_ADMIN: frozenset(
        {
            Permission.ORG_VIEW,
            Permission.ORG_BILLING,
            Permission.MEMBERS_VIEW,
        }
    ),
}

# Permissions that require explicit project membership for non-admin org members.
PROJECT_MUTATION_PERMISSIONS: frozenset[Permission] = frozenset(
    {
        Permission.PROJECTS_UPDATE,
        Permission.PROJECTS_ARCHIVE,
        Permission.PROJECTS_DELETE,
        Permission.PROJECTS_MEMBERS_MANAGE,
    }
)


@dataclass(frozen=True, slots=True)
class OrgPrincipal:
    """Verified organization-scoped principal with resolved role and permission set."""

    user: AuthenticatedUser
    org_id: uuid.UUID
    role_code: RoleCode
    permissions: frozenset[str]

    def has_permission(self, permission: Permission | str) -> bool:
        return str(permission) in self.permissions


@dataclass(frozen=True, slots=True)
class ProjectPrincipal:
    """Verified project-scoped principal combining org and project-level authorization."""

    org_principal: OrgPrincipal
    project_id: uuid.UUID
    effective_role: RoleCode
    effective_permissions: frozenset[str]


async def _load_role_permissions(session: AsyncSession, role_code: str) -> frozenset[str]:
    rows = (
        await session.scalars(select(RolePermission.permission).where(RolePermission.role_code == role_code))
    ).all()
    return frozenset(rows)


async def resolve_org_principal(
    session: AsyncSession,
    *,
    user: AuthenticatedUser,
    org_id: uuid.UUID,
) -> OrgPrincipal:
    """Verify active org + active membership and load DB permissions. Deny by default."""
    membership = await session.scalar(
        select(Membership).where(
            Membership.org_id == org_id,
            Membership.user_id == user.user_id,
            Membership.status == "active",
        )
    )
    if membership is None:
        raise ForbiddenError(
            "You do not have active access to this organization.",
            code="ORG_ACCESS_DENIED",
        )

    org = await session.scalar(
        select(Organization).where(Organization.id == org_id, Organization.status == "active")
    )
    if org is None:
        raise ForbiddenError("Organization is not active or accessible.", code="ORG_INACTIVE")

    perms = await _load_role_permissions(session, membership.role_code)
    try:
        role = RoleCode(membership.role_code)
    except ValueError as exc:
        raise ForbiddenError("Unrecognized role assignment.", code="INVALID_ROLE") from exc

    return OrgPrincipal(user=user, org_id=org_id, role_code=role, permissions=perms)


def require_org_permission(
    permission: Permission,
) -> Callable[..., Coroutine[Any, Any, OrgPrincipal]]:
    """FastAPI dependency enforcing an organization-level RBAC permission and binding RLS context."""

    async def _dependency(
        request: Request,
        org_id: Annotated[uuid.UUID, Path()],
        current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    ) -> OrgPrincipal:
        factory = get_session_factory(request)
        async with user_scoped_transaction(factory, current_user.user_id) as session:
            principal = await resolve_org_principal(session, user=current_user, org_id=org_id)

        if not principal.has_permission(permission):
            raise ForbiddenError(
                f"Missing required permission '{permission.value}'.",
                code="PERMISSION_DENIED",
            )

        request.state.tenant_context = TenantContext(org_id=org_id, user_id=current_user.user_id)
        return principal

    return _dependency


def require_project_permission(
    permission: Permission,
) -> Callable[..., Coroutine[Any, Any, ProjectPrincipal]]:
    """FastAPI dependency enforcing organization + project-level RBAC and binding RLS context.

    Rules (deny-by-default):
    1. User must hold an active membership in ``org_id``.
    2. Target ``project_id`` must exist within ``org_id`` (RLS + org check; cross-tenant
       IDs return 404/403 without leaking existence).
    3. Org ``owner`` / ``admin`` roles carry full project permissions in their own org.
    4. Non-admin org members:
       - If explicitly assigned in ``project.project_members``, their assigned project role
         determines their effective permissions on this project.
       - If not explicitly assigned, project-mutating permissions (update/archive/delete/
         manage members) are **denied**, while read permissions fall back to their org role.
    """

    async def _dependency(
        request: Request,
        org_id: Annotated[uuid.UUID, Path()],
        project_id: Annotated[uuid.UUID, Path()],
        current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    ) -> ProjectPrincipal:
        factory = get_session_factory(request)
        async with user_scoped_transaction(factory, current_user.user_id) as session:
            org_principal = await resolve_org_principal(session, user=current_user, org_id=org_id)

        tenant_ctx = TenantContext(org_id=org_id, user_id=current_user.user_id)
        async with tenant_transaction(factory, tenant_ctx) as session:
            project = await session.scalar(
                select(Project).where(Project.id == project_id, Project.org_id == org_id)
            )
            if project is None or project.status == "deleted":
                raise NotFoundError("Project not found.", code="PROJECT_NOT_FOUND")

            if org_principal.role_code in ADMIN_ROLES:
                effective_role = org_principal.role_code
                effective_perms = org_principal.permissions
            else:
                pm = await session.scalar(
                    select(ProjectMember).where(
                        ProjectMember.org_id == org_id,
                        ProjectMember.project_id == project_id,
                        ProjectMember.user_id == current_user.user_id,
                    )
                )
                if pm is not None:
                    effective_role = RoleCode(pm.role_code)
                    effective_perms = await _load_role_permissions(session, pm.role_code)
                elif permission in PROJECT_MUTATION_PERMISSIONS:
                    raise ForbiddenError(
                        "Project-level membership is required to modify this project.",
                        code="PROJECT_MEMBERSHIP_REQUIRED",
                    )
                else:
                    effective_role = org_principal.role_code
                    effective_perms = org_principal.permissions

        if permission.value not in effective_perms:
            raise ForbiddenError(
                f"Missing required project permission '{permission.value}'.",
                code="PERMISSION_DENIED",
            )

        request.state.tenant_context = tenant_ctx
        return ProjectPrincipal(
            org_principal=org_principal,
            project_id=project_id,
            effective_role=effective_role,
            effective_permissions=effective_perms,
        )

    return _dependency
