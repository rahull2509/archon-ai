"""Local development-only demo credential sign-in endpoint (Clerk disabled).

Mounted ONLY when ``ARCHON_ENVIRONMENT`` is ``development`` or ``test`` AND
``ARCHON_DEMO_AUTH_ENABLED=true``. Still uses real cryptographic HS256 JWT verification,
real PostgreSQL user/org/project persistence, real RBAC, and real FORCE ROW LEVEL SECURITY.
"""

from __future__ import annotations

import hmac
import uuid

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from archon_api.core.auth import LocalDemoAuthProvider
from archon_api.core.config import Environment, Settings
from archon_api.core.db.dependencies import get_session_factory
from archon_api.core.db.tenancy import unscoped_transaction
from archon_api.core.errors import ServiceUnavailableError, UnauthorizedError
from archon_api.core.rate_limit import rate_limit
from archon_api.modules.design import service as design_service
from archon_api.modules.identity.service import resolve_or_provision_user
from archon_api.modules.projects import service as project_service
from archon_api.modules.tenancy import service as tenancy_service
from archon_api.modules.tenancy.rbac import (
    PERMISSION_MATRIX,
    OrgPrincipal,
    ProjectPrincipal,
    RoleCode,
)

router = APIRouter(prefix="/v1/auth", tags=["auth-demo"])


class DemoLoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=4, max_length=128)


class DemoUserSummary(BaseModel):
    id: uuid.UUID
    email: str
    full_name: str | None = None


class DemoLoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"  # noqa: S105
    expires_in: int = 43_200
    demo_mode: bool = True
    user: DemoUserSummary
    default_org_id: uuid.UUID | None = None
    starter_project_id: uuid.UUID | None = None
    starter_model_id: uuid.UUID | None = None


@router.post(
    "/demo-login",
    response_model=DemoLoginResponse,
    dependencies=[Depends(rate_limit(bucket="demo_login", limit=30, window_seconds=60))],
)
async def demo_login(request: Request, payload: DemoLoginRequest) -> DemoLoginResponse:
    """Authenticate with local development demo credentials and seed a starter studio workspace."""
    settings: Settings = request.app.state.settings
    if (
        settings.environment not in (Environment.DEVELOPMENT, Environment.TEST)
        or not settings.demo_auth_enabled
        or settings.demo_password is None
    ):
        raise ServiceUnavailableError(
            "Local demo authentication is disabled on this server.",
            code="DEMO_AUTH_DISABLED",
        )

    provider = getattr(request.app.state, "auth_provider", None)
    if not isinstance(provider, LocalDemoAuthProvider):
        raise ServiceUnavailableError(
            "Local demo authentication provider is not active.",
            code="DEMO_AUTH_NOT_ACTIVE",
        )

    expected_email = settings.demo_email.strip().lower()
    expected_pw = settings.demo_password.get_secret_value()
    email_ok = hmac.compare_digest(payload.email.strip().lower(), expected_email)
    pw_ok = hmac.compare_digest(payload.password, expected_pw)
    if not (email_ok and pw_ok):
        raise UnauthorizedError("Invalid demo email or password.", code="INVALID_DEMO_CREDENTIALS")

    ttl_seconds = 43_200
    token = provider.issue_token(
        subject="demo:principal-architect",
        email=settings.demo_email,
        full_name=settings.demo_full_name,
        ttl_seconds=ttl_seconds,
    )
    verified = await provider.verify_token(token)

    factory = get_session_factory(request)
    client_ip = request.client.host if request.client else None
    user_agent = request.headers.get("User-Agent")

    async with unscoped_transaction(factory) as session:
        user = await resolve_or_provision_user(
            session,
            verified,
            ip_address=client_ip,
            user_agent=user_agent,
        )

    # Ensure the demo user has a real tenant-isolated starter organization, project, and CBM model.
    orgs = await tenancy_service.list_user_organizations(factory, user=user)
    starter_project_id: uuid.UUID | None = None
    starter_model_id: uuid.UUID | None = None

    if not orgs:
        org = await tenancy_service.create_organization(
            factory,
            user=user,
            name="ARCHON Demo Studio",
            slug="archon-demo-studio",
            ip_address=client_ip,
            user_agent=user_agent,
        )
        org_id = org.id
        owner_perms = frozenset(p.value for p in PERMISSION_MATRIX[RoleCode.OWNER])
        org_principal = OrgPrincipal(
            user=user,
            org_id=org_id,
            role_code=RoleCode.OWNER,
            permissions=owner_perms,
        )
        proj = await project_service.create_project(
            factory,
            principal=org_principal,
            name="Modern Courtyard Residence (Demo)",
            description=(
                "Starter 15m x 20m residential design project provisioned for local demo exploration."
            ),
            ip_address=client_ip,
            user_agent=user_agent,
        )
        starter_project_id = proj.id
        proj_principal = ProjectPrincipal(
            org_principal=org_principal,
            project_id=proj.id,
            effective_role=RoleCode.OWNER,
            effective_permissions=owner_perms,
        )
        model_state = await design_service.create_design_model(
            factory,
            principal=proj_principal,
            name="Ground Floor Concept (Demo)",
            plot_width_mm=15_000,
            plot_depth_mm=20_000,
            true_north_deg=0.0,
        )
        starter_model_id = model_state.summary.id
    else:
        org_id = user.default_org_id or orgs[0].id

    return DemoLoginResponse(
        access_token=token,
        expires_in=ttl_seconds,
        user=DemoUserSummary(id=user.user_id, email=user.email, full_name=user.full_name),
        default_org_id=org_id,
        starter_project_id=starter_project_id,
        starter_model_id=starter_model_id,
    )
