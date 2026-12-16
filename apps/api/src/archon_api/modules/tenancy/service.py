"""Organization, membership, and invitation business logic."""

from __future__ import annotations

import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from archon_api.core.db.tenancy import (
    TenantContext,
    invitation_lookup_transaction,
    tenant_transaction,
    user_scoped_transaction,
)
from archon_api.core.errors import BadRequestError, ConflictError, ForbiddenError, NotFoundError
from archon_api.core.ids import new_uuid7
from archon_api.modules.audit.api import record_audit_event
from archon_api.modules.identity.api import AuthenticatedUser
from archon_api.modules.identity.models import User
from archon_api.modules.tenancy.models import Invitation, Membership, Organization
from archon_api.modules.tenancy.rbac import OrgPrincipal, RoleCode
from archon_api.modules.tenancy.schemas import (
    InvitationCreatedResponse,
    InvitationResponse,
    MemberResponse,
    OrganizationResponse,
)


def hash_invitation_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


async def create_organization(
    factory: async_sessionmaker[AsyncSession],
    *,
    user: AuthenticatedUser,
    name: str,
    slug: str,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> OrganizationResponse:
    org_id = new_uuid7()
    ctx = TenantContext(org_id=org_id, user_id=user.user_id)
    try:
        async with tenant_transaction(factory, ctx) as session:
            org = Organization(id=org_id, name=name, slug=slug, status="active")
            session.add(org)
            await session.flush()

            session.add(
                Membership(
                    org_id=org_id,
                    user_id=user.user_id,
                    role_code=RoleCode.OWNER.value,
                    status="active",
                )
            )
            db_user = await session.get(User, user.user_id)
            if db_user is not None and db_user.default_org_id is None:
                db_user.default_org_id = org_id

            await record_audit_event(
                session,
                org_id=org_id,
                actor_user_id=user.user_id,
                actor_kind="user",
                action="org.created",
                resource_type="organization",
                resource_id=str(org_id),
                ip_address=ip_address,
                user_agent=user_agent,
                details={"slug": slug},
            )
            await session.flush()
            return OrganizationResponse(
                id=org.id,
                name=org.name,
                slug=org.slug,
                status=org.status,
                role_code=RoleCode.OWNER,
                created_at=org.created_at,
                updated_at=org.updated_at,
            )
    except IntegrityError as exc:
        raise ConflictError(
            f"Organization slug '{slug}' is already in use.",
            code="ORG_SLUG_CONFLICT",
        ) from exc


async def list_user_organizations(
    factory: async_sessionmaker[AsyncSession],
    *,
    user: AuthenticatedUser,
) -> list[OrganizationResponse]:
    async with user_scoped_transaction(factory, user.user_id) as session:
        stmt = (
            select(Organization, Membership.role_code)
            .join(Membership, Membership.org_id == Organization.id)
            .where(
                Membership.user_id == user.user_id,
                Membership.status == "active",
                Organization.status == "active",
            )
            .order_by(Organization.created_at.asc())
        )
        rows = (await session.execute(stmt)).all()
        return [
            OrganizationResponse(
                id=org.id,
                name=org.name,
                slug=org.slug,
                status=org.status,
                role_code=RoleCode(role_code),
                created_at=org.created_at,
                updated_at=org.updated_at,
            )
            for org, role_code in rows
        ]


async def get_organization(
    factory: async_sessionmaker[AsyncSession],
    *,
    principal: OrgPrincipal,
) -> OrganizationResponse:
    ctx = TenantContext(org_id=principal.org_id, user_id=principal.user.user_id)
    async with tenant_transaction(factory, ctx) as session:
        org = await session.get(Organization, principal.org_id)
        if org is None:
            raise NotFoundError("Organization not found.", code="ORG_NOT_FOUND")
        return OrganizationResponse(
            id=org.id,
            name=org.name,
            slug=org.slug,
            status=org.status,
            role_code=principal.role_code,
            created_at=org.created_at,
            updated_at=org.updated_at,
        )


async def update_organization(
    factory: async_sessionmaker[AsyncSession],
    *,
    principal: OrgPrincipal,
    name: str | None,
    slug: str | None,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> OrganizationResponse:
    ctx = TenantContext(org_id=principal.org_id, user_id=principal.user.user_id)
    try:
        async with tenant_transaction(factory, ctx) as session:
            org = await session.get(Organization, principal.org_id)
            if org is None:
                raise NotFoundError("Organization not found.", code="ORG_NOT_FOUND")
            changed: dict[str, str] = {}
            if name is not None and name != org.name:
                org.name = name
                changed["name"] = name
            if slug is not None and slug != org.slug:
                org.slug = slug
                changed["slug"] = slug
            if changed:
                await record_audit_event(
                    session,
                    org_id=principal.org_id,
                    actor_user_id=principal.user.user_id,
                    actor_kind="user",
                    action="org.updated",
                    resource_type="organization",
                    resource_id=str(principal.org_id),
                    ip_address=ip_address,
                    user_agent=user_agent,
                    details={"changed_fields": sorted(changed.keys())},
                )
            await session.flush()
            return OrganizationResponse(
                id=org.id,
                name=org.name,
                slug=org.slug,
                status=org.status,
                role_code=principal.role_code,
                created_at=org.created_at,
                updated_at=org.updated_at,
            )
    except IntegrityError as exc:
        raise ConflictError(
            "Organization slug is already in use.",
            code="ORG_SLUG_CONFLICT",
        ) from exc


async def switch_organization(
    factory: async_sessionmaker[AsyncSession],
    *,
    principal: OrgPrincipal,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> None:
    ctx = TenantContext(org_id=principal.org_id, user_id=principal.user.user_id)
    async with tenant_transaction(factory, ctx) as session:
        db_user = await session.get(User, principal.user.user_id)
        if db_user is None:
            raise NotFoundError("User not found.", code="USER_NOT_FOUND")
        db_user.default_org_id = principal.org_id
        await record_audit_event(
            session,
            org_id=principal.org_id,
            actor_user_id=principal.user.user_id,
            actor_kind="user",
            action="org.switched",
            resource_type="organization",
            resource_id=str(principal.org_id),
            ip_address=ip_address,
            user_agent=user_agent,
        )


async def list_members(
    factory: async_sessionmaker[AsyncSession],
    *,
    principal: OrgPrincipal,
) -> list[MemberResponse]:
    ctx = TenantContext(org_id=principal.org_id, user_id=principal.user.user_id)
    async with tenant_transaction(factory, ctx) as session:
        stmt = (
            select(Membership, User)
            .join(User, User.id == Membership.user_id)
            .where(Membership.org_id == principal.org_id)
            .order_by(Membership.created_at.asc())
        )
        rows = (await session.execute(stmt)).all()
        return [
            MemberResponse(
                id=m.id,
                org_id=m.org_id,
                user_id=m.user_id,
                email=u.email,
                full_name=u.full_name,
                role_code=RoleCode(m.role_code),
                status=m.status,
                created_at=m.created_at,
            )
            for m, u in rows
        ]


async def _count_active_owners(session: AsyncSession, org_id: uuid.UUID) -> int:
    count = await session.scalar(
        select(func.count())
        .select_from(Membership)
        .where(
            Membership.org_id == org_id,
            Membership.role_code == RoleCode.OWNER.value,
            Membership.status == "active",
        )
    )
    return int(count or 0)


async def update_member_role(
    factory: async_sessionmaker[AsyncSession],
    *,
    principal: OrgPrincipal,
    target_user_id: uuid.UUID,
    new_role: RoleCode,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> MemberResponse:
    ctx = TenantContext(org_id=principal.org_id, user_id=principal.user.user_id)
    async with tenant_transaction(factory, ctx) as session:
        membership = await session.scalar(
            select(Membership).where(
                Membership.org_id == principal.org_id,
                Membership.user_id == target_user_id,
            )
        )
        if membership is None:
            raise NotFoundError("Member not found in organization.", code="MEMBER_NOT_FOUND")

        old_role = RoleCode(membership.role_code)
        # Only an owner may grant or modify the owner role
        if (new_role is RoleCode.OWNER or old_role is RoleCode.OWNER) and (
            principal.role_code is not RoleCode.OWNER
        ):
            raise ForbiddenError(
                "Only an organization owner may assign or modify the owner role.",
                code="OWNER_ROLE_RESTRICTED",
            )

        if (
            old_role is RoleCode.OWNER
            and new_role is not RoleCode.OWNER
            and await _count_active_owners(session, principal.org_id) <= 1
        ):
            raise ConflictError(
                "Cannot demote the last active owner of an organization.",
                code="LAST_OWNER_REQUIRED",
            )

        membership.role_code = new_role.value
        await record_audit_event(
            session,
            org_id=principal.org_id,
            actor_user_id=principal.user.user_id,
            actor_kind="user",
            action="membership.role_updated",
            resource_type="membership",
            resource_id=str(membership.id),
            ip_address=ip_address,
            user_agent=user_agent,
            details={
                "target_user_id": str(target_user_id),
                "old_role": old_role.value,
                "new_role": new_role.value,
            },
        )
        await session.flush()
        user_row = await session.get(User, target_user_id)
        if user_row is None:
            raise NotFoundError("User not found.", code="USER_NOT_FOUND")
        return MemberResponse(
            id=membership.id,
            org_id=membership.org_id,
            user_id=membership.user_id,
            email=user_row.email,
            full_name=user_row.full_name,
            role_code=RoleCode(membership.role_code),
            status=membership.status,
            created_at=membership.created_at,
        )


async def remove_member(
    factory: async_sessionmaker[AsyncSession],
    *,
    principal: OrgPrincipal,
    target_user_id: uuid.UUID,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> None:
    ctx = TenantContext(org_id=principal.org_id, user_id=principal.user.user_id)
    async with tenant_transaction(factory, ctx) as session:
        membership = await session.scalar(
            select(Membership).where(
                Membership.org_id == principal.org_id,
                Membership.user_id == target_user_id,
            )
        )
        if membership is None:
            raise NotFoundError("Member not found in organization.", code="MEMBER_NOT_FOUND")

        target_role = RoleCode(membership.role_code)
        if target_role is RoleCode.OWNER:
            if principal.role_code is not RoleCode.OWNER:
                raise ForbiddenError(
                    "Only an organization owner may remove an owner.",
                    code="OWNER_ROLE_RESTRICTED",
                )
            if await _count_active_owners(session, principal.org_id) <= 1:
                raise ConflictError(
                    "Cannot remove the last active owner of an organization.",
                    code="LAST_OWNER_REQUIRED",
                )

        membership_id = membership.id
        await session.delete(membership)
        db_user = await session.get(User, target_user_id)
        if db_user is not None and db_user.default_org_id == principal.org_id:
            db_user.default_org_id = None

        await record_audit_event(
            session,
            org_id=principal.org_id,
            actor_user_id=principal.user.user_id,
            actor_kind="user",
            action="membership.removed",
            resource_type="membership",
            resource_id=str(membership_id),
            ip_address=ip_address,
            user_agent=user_agent,
            details={"target_user_id": str(target_user_id), "removed_role": target_role.value},
        )


async def create_invitation(
    factory: async_sessionmaker[AsyncSession],
    *,
    principal: OrgPrincipal,
    email: str,
    role_code: RoleCode,
    expires_in_days: int,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> InvitationCreatedResponse:
    if role_code is RoleCode.OWNER and principal.role_code is not RoleCode.OWNER:
        raise ForbiddenError(
            "Only an organization owner may invite another owner.",
            code="OWNER_ROLE_RESTRICTED",
        )

    raw_token = secrets.token_urlsafe(32)
    token_hash = hash_invitation_token(raw_token)
    expires_at = datetime.now(tz=UTC) + timedelta(days=expires_in_days)
    ctx = TenantContext(org_id=principal.org_id, user_id=principal.user.user_id)

    async with tenant_transaction(factory, ctx) as session:
        existing_member = await session.scalar(
            select(Membership)
            .join(User, User.id == Membership.user_id)
            .where(Membership.org_id == principal.org_id, User.email == email)
        )
        if existing_member is not None:
            raise ConflictError("User is already a member of this organization.", code="ALREADY_MEMBER")

        inv = Invitation(
            org_id=principal.org_id,
            email=email,
            role_code=role_code.value,
            token_hash=token_hash,
            invited_by_user_id=principal.user.user_id,
            status="pending",
            expires_at=expires_at,
        )
        session.add(inv)
        await session.flush()

        await record_audit_event(
            session,
            org_id=principal.org_id,
            actor_user_id=principal.user.user_id,
            actor_kind="user",
            action="invitation.created",
            resource_type="invitation",
            resource_id=str(inv.id),
            ip_address=ip_address,
            user_agent=user_agent,
            details={"role_code": role_code.value, "expires_at": expires_at.isoformat()},
        )
        return InvitationCreatedResponse(
            id=inv.id,
            org_id=inv.org_id,
            email=inv.email,
            role_code=RoleCode(inv.role_code),
            status=inv.status,
            expires_at=inv.expires_at,
            accepted_at=inv.accepted_at,
            created_at=inv.created_at,
            invitation_token=raw_token,
        )


async def list_invitations(
    factory: async_sessionmaker[AsyncSession],
    *,
    principal: OrgPrincipal,
) -> list[InvitationResponse]:
    ctx = TenantContext(org_id=principal.org_id, user_id=principal.user.user_id)
    async with tenant_transaction(factory, ctx) as session:
        stmt = (
            select(Invitation)
            .where(Invitation.org_id == principal.org_id)
            .order_by(Invitation.created_at.desc())
        )
        rows = (await session.scalars(stmt)).all()
        return [
            InvitationResponse(
                id=inv.id,
                org_id=inv.org_id,
                email=inv.email,
                role_code=RoleCode(inv.role_code),
                status=inv.status,
                expires_at=inv.expires_at,
                accepted_at=inv.accepted_at,
                created_at=inv.created_at,
            )
            for inv in rows
        ]


async def revoke_invitation(
    factory: async_sessionmaker[AsyncSession],
    *,
    principal: OrgPrincipal,
    invitation_id: uuid.UUID,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> None:
    ctx = TenantContext(org_id=principal.org_id, user_id=principal.user.user_id)
    async with tenant_transaction(factory, ctx) as session:
        inv = await session.scalar(
            select(Invitation).where(Invitation.id == invitation_id, Invitation.org_id == principal.org_id)
        )
        if inv is None:
            raise NotFoundError("Invitation not found.", code="INVITATION_NOT_FOUND")
        if inv.status != "pending":
            raise ConflictError("Only pending invitations can be revoked.", code="INVITATION_NOT_PENDING")
        inv.status = "revoked"
        await record_audit_event(
            session,
            org_id=principal.org_id,
            actor_user_id=principal.user.user_id,
            actor_kind="user",
            action="invitation.revoked",
            resource_type="invitation",
            resource_id=str(inv.id),
            ip_address=ip_address,
            user_agent=user_agent,
        )


async def accept_invitation(
    factory: async_sessionmaker[AsyncSession],
    *,
    user: AuthenticatedUser,
    raw_token: str,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> OrganizationResponse:
    token_hash = hash_invitation_token(raw_token)
    async with invitation_lookup_transaction(factory, token_hash) as session:
        inv = await session.scalar(select(Invitation).where(Invitation.token_hash == token_hash))
        if inv is None:
            raise NotFoundError("Invitation token is invalid.", code="INVITATION_INVALID")
        inv_id = inv.id
        inv_org_id = inv.org_id
        inv_email = inv.email
        inv_role = RoleCode(inv.role_code)
        inv_status = inv.status
        inv_expires = inv.expires_at

    if inv_email.lower() != user.email.lower():
        raise ForbiddenError(
            "This invitation was issued for a different email address.",
            code="INVITATION_EMAIL_MISMATCH",
        )
    if inv_status != "pending":
        raise BadRequestError(
            f"Invitation cannot be accepted because its status is '{inv_status}'.",
            code="INVITATION_NOT_PENDING",
        )

    now = datetime.now(tz=UTC)
    ctx = TenantContext(org_id=inv_org_id, user_id=user.user_id)
    if inv_expires <= now:
        async with tenant_transaction(factory, ctx) as session:
            locked = await session.get(Invitation, inv_id)
            if locked is not None and locked.status == "pending":
                locked.status = "expired"
        raise BadRequestError("Invitation has expired.", code="INVITATION_EXPIRED")

    async with tenant_transaction(factory, ctx) as session:
        locked = await session.scalar(select(Invitation).where(Invitation.id == inv_id).with_for_update())
        if locked is None or locked.status != "pending":
            raise ConflictError("Invitation is no longer pending.", code="INVITATION_NOT_PENDING")

        existing = await session.scalar(
            select(Membership).where(
                Membership.org_id == inv_org_id,
                Membership.user_id == user.user_id,
            )
        )
        if existing is None:
            session.add(
                Membership(
                    org_id=inv_org_id,
                    user_id=user.user_id,
                    role_code=inv_role.value,
                    status="active",
                )
            )
        locked.status = "accepted"
        locked.accepted_at = now

        db_user = await session.get(User, user.user_id)
        if db_user is not None and db_user.default_org_id is None:
            db_user.default_org_id = inv_org_id

        org = await session.get(Organization, inv_org_id)
        if org is None:
            raise NotFoundError("Organization not found.", code="ORG_NOT_FOUND")

        await record_audit_event(
            session,
            org_id=inv_org_id,
            actor_user_id=user.user_id,
            actor_kind="user",
            action="invitation.accepted",
            resource_type="invitation",
            resource_id=str(inv_id),
            ip_address=ip_address,
            user_agent=user_agent,
            details={"role_code": inv_role.value},
        )
        await session.flush()
        return OrganizationResponse(
            id=org.id,
            name=org.name,
            slug=org.slug,
            status=org.status,
            role_code=inv_role,
            created_at=org.created_at,
            updated_at=org.updated_at,
        )
