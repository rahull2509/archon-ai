"""Request and response schemas for organization, membership, and invitation management."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from archon_api.modules.tenancy.rbac import RoleCode

SlugStr = Annotated[str, StringConstraints(pattern=r"^[a-z0-9][a-z0-9-]{1,62}[a-z0-9]$")]
OrgNameStr = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=120)]
EmailStr = Annotated[
    str, StringConstraints(strip_whitespace=True, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=320)
]


class CreateOrganizationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: OrgNameStr
    slug: SlugStr


class UpdateOrganizationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: OrgNameStr | None = None
    slug: SlugStr | None = None


class OrganizationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True, frozen=True)

    id: uuid.UUID
    name: str
    slug: str
    status: str
    role_code: RoleCode | None = None
    created_at: datetime
    updated_at: datetime


class MemberResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: uuid.UUID
    org_id: uuid.UUID
    user_id: uuid.UUID
    email: str
    full_name: str | None
    role_code: RoleCode
    status: str
    created_at: datetime


class UpdateMemberRoleRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role_code: RoleCode


class CreateInvitationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    role_code: RoleCode = RoleCode.ARCHITECT
    expires_in_days: int = Field(default=7, ge=1, le=30)


class InvitationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True, frozen=True)

    id: uuid.UUID
    org_id: uuid.UUID
    email: str
    role_code: RoleCode
    status: str
    expires_at: datetime
    accepted_at: datetime | None
    created_at: datetime


class InvitationCreatedResponse(InvitationResponse):
    """Returned once upon creation; raw token is never stored or returned again."""

    invitation_token: str


class AcceptInvitationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    token: str = Field(min_length=16, max_length=256)


class SwitchOrganizationResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    active_org_id: uuid.UUID
    role_code: RoleCode
