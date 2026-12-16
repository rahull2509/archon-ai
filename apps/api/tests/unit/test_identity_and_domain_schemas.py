from __future__ import annotations

import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest
from pydantic import ValidationError

from archon_api.core.auth import VerifiedToken
from archon_api.core.errors import ForbiddenError, UnauthorizedError
from archon_api.modules.identity.models import User, UserIdentity
from archon_api.modules.identity.schemas import UpdateProfileRequest
from archon_api.modules.identity.service import AuthenticatedUser, resolve_or_provision_user
from archon_api.modules.projects.schemas import CreateProjectRequest, UpdateProjectRequest
from archon_api.modules.tenancy.models import Membership, Organization
from archon_api.modules.tenancy.rbac import RoleCode, resolve_org_principal
from archon_api.modules.tenancy.schemas import (
    AcceptInvitationRequest,
    CreateInvitationRequest,
    CreateOrganizationRequest,
)


def test_organization_and_invitation_schemas_enforce_strict_validation() -> None:
    org = CreateOrganizationRequest(name="  Studio Archon  ", slug="studio-archon")
    assert org.name == "Studio Archon"

    with pytest.raises(ValidationError):
        CreateOrganizationRequest(name="Studio", slug="INVALID SLUG!")
    with pytest.raises(ValidationError):
        CreateOrganizationRequest(name="X", slug="ab")
    with pytest.raises(ValidationError):
        CreateOrganizationRequest.model_validate({"name": "Valid", "slug": "valid-slug", "extra": 1})

    inv = CreateInvitationRequest(
        email="architect@example.com", role_code=RoleCode.ENGINEER, expires_in_days=14
    )
    assert inv.role_code is RoleCode.ENGINEER
    with pytest.raises(ValidationError):
        CreateInvitationRequest(email="not-an-email")
    with pytest.raises(ValidationError):
        CreateInvitationRequest(email="a@b.com", expires_in_days=90)
    with pytest.raises(ValidationError):
        AcceptInvitationRequest(token="short")


def test_project_and_profile_schemas_enforce_strict_validation() -> None:
    p = CreateProjectRequest(name="  Villa One  ", description="Plot 42")
    assert p.name == "Villa One"
    with pytest.raises(ValidationError):
        CreateProjectRequest(name="A")
    with pytest.raises(ValidationError):
        UpdateProjectRequest.model_validate({"name": "Ok Name", "unknown": True})
    with pytest.raises(ValidationError):
        UpdateProfileRequest.model_validate({"full_name": ""})


async def test_resolve_or_provision_user_error_and_provisioning_branches() -> None:
    # Missing email on first login -> 401 EMAIL_CLAIM_REQUIRED
    session = MagicMock()
    session.scalar = AsyncMock(return_value=None)
    session.flush = AsyncMock()
    tok_no_email = VerifiedToken(provider="clerk", subject="sub_1", issuer="https://clerk.test", email=None)
    with pytest.raises(UnauthorizedError, match="email claim"):
        await resolve_or_provision_user(session, tok_no_email)

    # Inactive linked user -> 403 USER_INACTIVE
    uid = uuid.uuid4()
    inactive = User(id=uid, email="x@example.com", full_name="X", is_active=False)
    linked = UserIdentity(user_id=uid, provider="clerk", subject="sub_2", email="x@example.com")
    session2 = MagicMock()
    session2.scalar = AsyncMock(return_value=linked)
    session2.get = AsyncMock(return_value=inactive)
    tok = VerifiedToken(provider="clerk", subject="sub_2", issuer="https://clerk.test", email="x@example.com")
    with pytest.raises(ForbiddenError, match="deactivated"):
        await resolve_or_provision_user(session2, tok)


async def test_resolve_org_principal_denies_by_default() -> None:
    user = AuthenticatedUser(
        user_id=uuid.uuid4(),
        email="u@example.com",
        full_name="U",
        default_org_id=None,
        external_provider="clerk",
        external_subject="sub_u",
    )
    org_id = uuid.uuid4()

    # No active membership -> 403 ORG_ACCESS_DENIED
    s1 = MagicMock()
    s1.scalar = AsyncMock(return_value=None)
    with pytest.raises(ForbiddenError, match="active access"):
        await resolve_org_principal(s1, user=user, org_id=org_id)

    # Active membership but org suspended/missing -> 403 ORG_INACTIVE
    s2 = MagicMock()
    s2.scalar = AsyncMock(
        side_effect=[
            Membership(org_id=org_id, user_id=user.user_id, role_code="owner", status="active"),
            None,
        ]
    )
    with pytest.raises(ForbiddenError, match="not active"):
        await resolve_org_principal(s2, user=user, org_id=org_id)

    # Active membership + active org -> returns OrgPrincipal with DB permissions
    s3 = MagicMock()
    s3.scalar = AsyncMock(
        side_effect=[
            Membership(org_id=org_id, user_id=user.user_id, role_code="viewer", status="active"),
            Organization(id=org_id, name="O", slug="o", status="active"),
        ]
    )
    scalars_res = MagicMock()
    scalars_res.all.return_value = ["org.view", "projects.view"]
    s3.scalars = AsyncMock(return_value=scalars_res)
    principal = await resolve_org_principal(s3, user=user, org_id=org_id)
    assert principal.role_code is RoleCode.VIEWER
    assert principal.has_permission("projects.view")
    assert not principal.has_permission("projects.delete")
