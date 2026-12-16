"""Request and response schemas for project management."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, StringConstraints

from archon_api.modules.tenancy.api import RoleCode

ProjectNameStr = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=160)]
ProjectDescStr = Annotated[str, StringConstraints(strip_whitespace=True, max_length=4000)]

ProjectStatusFilter = Literal["active", "archived", "all"]
ProjectSortField = Literal["updated_at", "created_at", "name"]
SortOrder = Literal["asc", "desc"]


class CreateProjectRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: ProjectNameStr
    description: ProjectDescStr | None = None


class UpdateProjectRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: ProjectNameStr | None = None
    description: ProjectDescStr | None = None


class ProjectResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True, frozen=True)

    id: uuid.UUID
    org_id: uuid.UUID
    name: str
    description: str | None
    status: str
    created_by_user_id: uuid.UUID | None
    archived_at: datetime | None
    created_at: datetime
    updated_at: datetime


class ProjectListResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    items: list[ProjectResponse]
    next_cursor: str | None
    total: int


class ProjectMemberResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: uuid.UUID
    org_id: uuid.UUID
    project_id: uuid.UUID
    user_id: uuid.UUID
    email: str
    full_name: str | None
    role_code: RoleCode
    created_at: datetime


class AddProjectMemberRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_id: uuid.UUID
    role_code: RoleCode = RoleCode.ARCHITECT


class UpdateProjectMemberRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role_code: RoleCode
