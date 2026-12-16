"""Project CRUD, lifecycle (archive/restore/delete), pagination/search, and project members."""

from __future__ import annotations

import base64
import json
import uuid
from datetime import UTC, datetime

from sqlalchemy import asc, desc, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from archon_api.core.db.tenancy import TenantContext, tenant_transaction
from archon_api.core.errors import BadRequestError, ConflictError, NotFoundError
from archon_api.core.ids import new_uuid7
from archon_api.modules.audit.api import record_audit_event
from archon_api.modules.identity.models import User
from archon_api.modules.platform.models import OutboxEvent
from archon_api.modules.projects.models import Project, ProjectMember
from archon_api.modules.projects.schemas import (
    ProjectListResponse,
    ProjectMemberResponse,
    ProjectResponse,
    ProjectSortField,
    ProjectStatusFilter,
    SortOrder,
)
from archon_api.modules.tenancy.api import OrgPrincipal, ProjectPrincipal, RoleCode
from archon_api.modules.tenancy.models import Membership


def _encode_cursor(offset: int) -> str:
    raw = json.dumps({"offset": offset}).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii")


def _decode_cursor(cursor: str | None) -> int:
    if not cursor:
        return 0
    try:
        data = json.loads(base64.urlsafe_b64decode(cursor.encode("ascii")).decode("utf-8"))
        offset = int(data["offset"])
        if offset < 0:
            raise ValueError("negative offset")
        return offset
    except (ValueError, KeyError, TypeError) as exc:
        raise BadRequestError("Invalid pagination cursor.", code="INVALID_CURSOR") from exc


def _escape_like(term: str) -> str:
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


async def create_project(
    factory: async_sessionmaker[AsyncSession],
    *,
    principal: OrgPrincipal,
    name: str,
    description: str | None,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> ProjectResponse:
    """Create a project and assign the creator as initial project member.

    Intentionally does NOT fabricate partial/invalid CBM geometry; site/plot/model
    creation occurs explicitly once plot geometry is supplied.
    """
    project_id = new_uuid7()
    ctx = TenantContext(org_id=principal.org_id, user_id=principal.user.user_id)
    async with tenant_transaction(factory, ctx) as session:
        project = Project(
            id=project_id,
            org_id=principal.org_id,
            name=name,
            description=description,
            status="active",
            created_by_user_id=principal.user.user_id,
        )
        session.add(project)
        await session.flush()

        session.add(
            ProjectMember(
                org_id=principal.org_id,
                project_id=project_id,
                user_id=principal.user.user_id,
                role_code=principal.role_code.value,
            )
        )
        session.add(
            OutboxEvent(
                org_id=principal.org_id,
                aggregate_type="project",
                aggregate_id=str(project_id),
                event_type="project.created",
                payload={"project_id": str(project_id), "name": name},
            )
        )
        await record_audit_event(
            session,
            org_id=principal.org_id,
            actor_user_id=principal.user.user_id,
            actor_kind="user",
            action="project.created",
            resource_type="project",
            resource_id=str(project_id),
            ip_address=ip_address,
            user_agent=user_agent,
            details={"name": name},
        )
        await session.flush()
        return ProjectResponse.model_validate(project)


async def list_projects(
    factory: async_sessionmaker[AsyncSession],
    *,
    principal: OrgPrincipal,
    limit: int = 20,
    cursor: str | None = None,
    search: str | None = None,
    status_filter: ProjectStatusFilter = "active",
    sort_by: ProjectSortField = "updated_at",
    sort_order: SortOrder = "desc",
) -> ProjectListResponse:
    offset = _decode_cursor(cursor)
    ctx = TenantContext(org_id=principal.org_id, user_id=principal.user.user_id)

    async with tenant_transaction(factory, ctx) as session:
        conditions = [Project.org_id == principal.org_id]
        if status_filter == "all":
            conditions.append(Project.status != "deleted")
        else:
            conditions.append(Project.status == status_filter)

        if search and search.strip():
            pattern = f"%{_escape_like(search.strip())}%"
            conditions.append(
                or_(
                    Project.name.ilike(pattern, escape="\\"),
                    Project.description.ilike(pattern, escape="\\"),
                )
            )

        total = int((await session.scalar(select(func.count()).select_from(Project).where(*conditions))) or 0)

        sort_col = {
            "updated_at": Project.updated_at,
            "created_at": Project.created_at,
            "name": Project.name,
        }[sort_by]
        direction = asc if sort_order == "asc" else desc

        stmt = (
            select(Project)
            .where(*conditions)
            .order_by(direction(sort_col), direction(Project.id))
            .offset(offset)
            .limit(limit + 1)
        )
        rows = list((await session.scalars(stmt)).all())
        has_more = len(rows) > limit
        page = rows[:limit]
        next_cursor = _encode_cursor(offset + limit) if has_more else None
        return ProjectListResponse(
            items=[ProjectResponse.model_validate(p) for p in page],
            next_cursor=next_cursor,
            total=total,
        )


async def get_project(
    factory: async_sessionmaker[AsyncSession],
    *,
    principal: ProjectPrincipal,
) -> ProjectResponse:
    ctx = TenantContext(org_id=principal.org_principal.org_id, user_id=principal.org_principal.user.user_id)
    async with tenant_transaction(factory, ctx) as session:
        project = await session.scalar(
            select(Project).where(
                Project.id == principal.project_id,
                Project.org_id == principal.org_principal.org_id,
                Project.status != "deleted",
            )
        )
        if project is None:
            raise NotFoundError("Project not found.", code="PROJECT_NOT_FOUND")
        return ProjectResponse.model_validate(project)


async def update_project(
    factory: async_sessionmaker[AsyncSession],
    *,
    principal: ProjectPrincipal,
    name: str | None,
    description: str | None,
    set_description: bool,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> ProjectResponse:
    org_id = principal.org_principal.org_id
    user_id = principal.org_principal.user.user_id
    ctx = TenantContext(org_id=org_id, user_id=user_id)
    async with tenant_transaction(factory, ctx) as session:
        project = await session.scalar(
            select(Project).where(
                Project.id == principal.project_id,
                Project.org_id == org_id,
                Project.status != "deleted",
            )
        )
        if project is None:
            raise NotFoundError("Project not found.", code="PROJECT_NOT_FOUND")
        if project.status == "archived":
            raise ConflictError(
                "Archived projects must be restored before editing.",
                code="PROJECT_ARCHIVED",
            )

        changed: list[str] = []
        if name is not None and name != project.name:
            project.name = name
            changed.append("name")
        if set_description and description != project.description:
            project.description = description
            changed.append("description")

        if changed:
            await record_audit_event(
                session,
                org_id=org_id,
                actor_user_id=user_id,
                actor_kind="user",
                action="project.updated",
                resource_type="project",
                resource_id=str(project.id),
                ip_address=ip_address,
                user_agent=user_agent,
                details={"changed_fields": changed},
            )
        await session.flush()
        return ProjectResponse.model_validate(project)


async def archive_project(
    factory: async_sessionmaker[AsyncSession],
    *,
    principal: ProjectPrincipal,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> ProjectResponse:
    org_id = principal.org_principal.org_id
    user_id = principal.org_principal.user.user_id
    ctx = TenantContext(org_id=org_id, user_id=user_id)
    async with tenant_transaction(factory, ctx) as session:
        project = await session.scalar(
            select(Project).where(
                Project.id == principal.project_id,
                Project.org_id == org_id,
                Project.status != "deleted",
            )
        )
        if project is None:
            raise NotFoundError("Project not found.", code="PROJECT_NOT_FOUND")
        if project.status == "archived":
            return ProjectResponse.model_validate(project)

        project.status = "archived"
        project.archived_at = datetime.now(tz=UTC)
        await record_audit_event(
            session,
            org_id=org_id,
            actor_user_id=user_id,
            actor_kind="user",
            action="project.archived",
            resource_type="project",
            resource_id=str(project.id),
            ip_address=ip_address,
            user_agent=user_agent,
        )
        await session.flush()
        return ProjectResponse.model_validate(project)


async def restore_project(
    factory: async_sessionmaker[AsyncSession],
    *,
    principal: ProjectPrincipal,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> ProjectResponse:
    org_id = principal.org_principal.org_id
    user_id = principal.org_principal.user.user_id
    ctx = TenantContext(org_id=org_id, user_id=user_id)
    async with tenant_transaction(factory, ctx) as session:
        project = await session.scalar(
            select(Project).where(
                Project.id == principal.project_id,
                Project.org_id == org_id,
                Project.status != "deleted",
            )
        )
        if project is None:
            raise NotFoundError("Project not found.", code="PROJECT_NOT_FOUND")
        if project.status != "archived":
            raise ConflictError("Only archived projects can be restored.", code="PROJECT_NOT_ARCHIVED")

        project.status = "active"
        project.archived_at = None
        await record_audit_event(
            session,
            org_id=org_id,
            actor_user_id=user_id,
            actor_kind="user",
            action="project.restored",
            resource_type="project",
            resource_id=str(project.id),
            ip_address=ip_address,
            user_agent=user_agent,
        )
        await session.flush()
        return ProjectResponse.model_validate(project)


async def delete_project(
    factory: async_sessionmaker[AsyncSession],
    *,
    principal: ProjectPrincipal,
    confirm: bool,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> None:
    """Soft-delete policy with explicit safeguard: must be archived first OR pass ``confirm=True``."""
    org_id = principal.org_principal.org_id
    user_id = principal.org_principal.user.user_id
    ctx = TenantContext(org_id=org_id, user_id=user_id)
    async with tenant_transaction(factory, ctx) as session:
        project = await session.scalar(
            select(Project).where(
                Project.id == principal.project_id,
                Project.org_id == org_id,
                Project.status != "deleted",
            )
        )
        if project is None:
            raise NotFoundError("Project not found.", code="PROJECT_NOT_FOUND")
        if project.status != "archived" and not confirm:
            raise ConflictError(
                "Active projects must be archived before deletion or confirmed with confirm=true.",
                code="PROJECT_DELETE_SAFEGUARD",
            )

        project.status = "deleted"
        project.deleted_at = datetime.now(tz=UTC)
        session.add(
            OutboxEvent(
                org_id=org_id,
                aggregate_type="project",
                aggregate_id=str(project.id),
                event_type="project.deleted",
                payload={"project_id": str(project.id)},
            )
        )
        await record_audit_event(
            session,
            org_id=org_id,
            actor_user_id=user_id,
            actor_kind="user",
            action="project.deleted",
            resource_type="project",
            resource_id=str(project.id),
            ip_address=ip_address,
            user_agent=user_agent,
            details={"confirmed_active_delete": confirm},
        )


async def list_project_members(
    factory: async_sessionmaker[AsyncSession],
    *,
    principal: ProjectPrincipal,
) -> list[ProjectMemberResponse]:
    org_id = principal.org_principal.org_id
    user_id = principal.org_principal.user.user_id
    ctx = TenantContext(org_id=org_id, user_id=user_id)
    async with tenant_transaction(factory, ctx) as session:
        stmt = (
            select(ProjectMember, User)
            .join(User, User.id == ProjectMember.user_id)
            .where(
                ProjectMember.org_id == org_id,
                ProjectMember.project_id == principal.project_id,
            )
            .order_by(ProjectMember.created_at.asc())
        )
        rows = (await session.execute(stmt)).all()
        return [
            ProjectMemberResponse(
                id=pm.id,
                org_id=pm.org_id,
                project_id=pm.project_id,
                user_id=pm.user_id,
                email=u.email,
                full_name=u.full_name,
                role_code=RoleCode(pm.role_code),
                created_at=pm.created_at,
            )
            for pm, u in rows
        ]


async def add_project_member(
    factory: async_sessionmaker[AsyncSession],
    *,
    principal: ProjectPrincipal,
    target_user_id: uuid.UUID,
    role_code: RoleCode,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> ProjectMemberResponse:
    org_id = principal.org_principal.org_id
    actor_id = principal.org_principal.user.user_id
    ctx = TenantContext(org_id=org_id, user_id=actor_id)
    try:
        async with tenant_transaction(factory, ctx) as session:
            org_member = await session.scalar(
                select(Membership).where(
                    Membership.org_id == org_id,
                    Membership.user_id == target_user_id,
                    Membership.status == "active",
                )
            )
            if org_member is None:
                raise NotFoundError(
                    "Target user is not an active member of this organization.",
                    code="ORG_MEMBER_NOT_FOUND",
                )

            pm = ProjectMember(
                org_id=org_id,
                project_id=principal.project_id,
                user_id=target_user_id,
                role_code=role_code.value,
            )
            session.add(pm)
            await session.flush()

            await record_audit_event(
                session,
                org_id=org_id,
                actor_user_id=actor_id,
                actor_kind="user",
                action="project_member.added",
                resource_type="project_member",
                resource_id=str(pm.id),
                ip_address=ip_address,
                user_agent=user_agent,
                details={
                    "project_id": str(principal.project_id),
                    "target_user_id": str(target_user_id),
                    "role_code": role_code.value,
                },
            )
            user_row = await session.get(User, target_user_id)
            if user_row is None:
                raise NotFoundError("User not found.", code="USER_NOT_FOUND")
            return ProjectMemberResponse(
                id=pm.id,
                org_id=pm.org_id,
                project_id=pm.project_id,
                user_id=pm.user_id,
                email=user_row.email,
                full_name=user_row.full_name,
                role_code=RoleCode(pm.role_code),
                created_at=pm.created_at,
            )
    except IntegrityError as exc:
        raise ConflictError(
            "User is already assigned to this project.", code="PROJECT_MEMBER_EXISTS"
        ) from exc


async def update_project_member_role(
    factory: async_sessionmaker[AsyncSession],
    *,
    principal: ProjectPrincipal,
    target_user_id: uuid.UUID,
    role_code: RoleCode,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> ProjectMemberResponse:
    org_id = principal.org_principal.org_id
    actor_id = principal.org_principal.user.user_id
    ctx = TenantContext(org_id=org_id, user_id=actor_id)
    async with tenant_transaction(factory, ctx) as session:
        pm = await session.scalar(
            select(ProjectMember).where(
                ProjectMember.org_id == org_id,
                ProjectMember.project_id == principal.project_id,
                ProjectMember.user_id == target_user_id,
            )
        )
        if pm is None:
            raise NotFoundError("Project member not found.", code="PROJECT_MEMBER_NOT_FOUND")

        old_role = pm.role_code
        pm.role_code = role_code.value
        await record_audit_event(
            session,
            org_id=org_id,
            actor_user_id=actor_id,
            actor_kind="user",
            action="project_member.role_updated",
            resource_type="project_member",
            resource_id=str(pm.id),
            ip_address=ip_address,
            user_agent=user_agent,
            details={"old_role": old_role, "new_role": role_code.value},
        )
        await session.flush()
        user_row = await session.get(User, target_user_id)
        if user_row is None:
            raise NotFoundError("User not found.", code="USER_NOT_FOUND")
        return ProjectMemberResponse(
            id=pm.id,
            org_id=pm.org_id,
            project_id=pm.project_id,
            user_id=pm.user_id,
            email=user_row.email,
            full_name=user_row.full_name,
            role_code=RoleCode(pm.role_code),
            created_at=pm.created_at,
        )


async def remove_project_member(
    factory: async_sessionmaker[AsyncSession],
    *,
    principal: ProjectPrincipal,
    target_user_id: uuid.UUID,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> None:
    org_id = principal.org_principal.org_id
    actor_id = principal.org_principal.user.user_id
    ctx = TenantContext(org_id=org_id, user_id=actor_id)
    async with tenant_transaction(factory, ctx) as session:
        pm = await session.scalar(
            select(ProjectMember).where(
                ProjectMember.org_id == org_id,
                ProjectMember.project_id == principal.project_id,
                ProjectMember.user_id == target_user_id,
            )
        )
        if pm is None:
            raise NotFoundError("Project member not found.", code="PROJECT_MEMBER_NOT_FOUND")
        pm_id = pm.id
        await session.delete(pm)
        await record_audit_event(
            session,
            org_id=org_id,
            actor_user_id=actor_id,
            actor_kind="user",
            action="project_member.removed",
            resource_type="project_member",
            resource_id=str(pm_id),
            ip_address=ip_address,
            user_agent=user_agent,
            details={"target_user_id": str(target_user_id)},
        )
