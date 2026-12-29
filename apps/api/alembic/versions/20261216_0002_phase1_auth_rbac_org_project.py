"""Phase 1.4-1.5: user default_org_id, project archive/delete timestamps, granular RBAC permissions,
and fail-closed user-scoped discovery RLS policies.

Revision ID: 20261216_0002
Revises: 20261216_0001
Create Date: 2026-12-16
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261216_0002"
down_revision: str | Sequence[str] | None = "20261216_0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

EXTRA_ROLE_PERMISSIONS: tuple[tuple[str, str], ...] = (
    # owner
    ("owner", "org.view"),
    ("owner", "members.view"),
    ("owner", "members.invite"),
    ("owner", "projects.view"),
    ("owner", "projects.update"),
    ("owner", "projects.archive"),
    ("owner", "projects.members.manage"),
    # admin
    ("admin", "org.view"),
    ("admin", "members.view"),
    ("admin", "members.invite"),
    ("admin", "projects.view"),
    ("admin", "projects.update"),
    ("admin", "projects.archive"),
    ("admin", "projects.members.manage"),
    # architect
    ("architect", "org.view"),
    ("architect", "members.view"),
    ("architect", "projects.view"),
    ("architect", "projects.update"),
    ("architect", "projects.archive"),
    # engineer
    ("engineer", "org.view"),
    ("engineer", "members.view"),
    ("engineer", "projects.view"),
    ("engineer", "projects.update"),
    # designer
    ("designer", "org.view"),
    ("designer", "members.view"),
    ("designer", "projects.view"),
    ("designer", "projects.update"),
    # contractor
    ("contractor", "org.view"),
    ("contractor", "members.view"),
    ("contractor", "projects.view"),
    # viewer
    ("viewer", "org.view"),
    ("viewer", "members.view"),
    ("viewer", "projects.view"),
    # billing_admin
    ("billing_admin", "org.view"),
    ("billing_admin", "members.view"),
)


def upgrade() -> None:
    # 1. Columns on users & projects
    op.add_column(
        "users",
        sa.Column("default_org_id", postgresql.UUID(as_uuid=True), nullable=True),
        schema="identity",
    )
    op.add_column(
        "projects",
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        schema="project",
    )
    op.add_column(
        "projects",
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        schema="project",
    )

    # 2. Granular RBAC permissions for Phase 1.4-1.5
    for role_code, permission in EXTRA_ROLE_PERMISSIONS:
        op.execute(
            sa.text(
                "INSERT INTO tenancy.role_permissions (role_code, permission) "
                "VALUES (:role, :perm) ON CONFLICT DO NOTHING"
            ).bindparams(role=role_code, perm=permission)
        )

    # 3. Fail-closed user-scoped discovery policies (ONLY when app.org_id IS NULL!).
    #    When app.org_id is set (any org-scoped request), platform.current_org_id() IS NULL
    #    is FALSE, so strict single-tenant isolation is 100% unchanged.
    #    When both app.org_id and app.user_id are unset, all conditions evaluate to FALSE (0 rows).
    op.execute(
        sa.text(
            """
            CREATE POLICY membership_self_discovery ON tenancy.memberships
                FOR SELECT
                USING (
                    platform.current_org_id() IS NULL
                    AND platform.current_user_id() IS NOT NULL
                    AND user_id = platform.current_user_id()
                )
            """
        )
    )
    op.execute(
        sa.text(
            """
            CREATE POLICY org_member_discovery ON tenancy.organizations
                FOR SELECT
                USING (
                    platform.current_org_id() IS NULL
                    AND platform.current_user_id() IS NOT NULL
                    AND EXISTS (
                        SELECT 1
                        FROM tenancy.memberships m
                        WHERE m.org_id = tenancy.organizations.id
                          AND m.user_id = platform.current_user_id()
                          AND m.status = 'active'
                    )
                )
            """
        )
    )
    op.execute(
        sa.text(
            """
            CREATE POLICY invitation_token_lookup ON tenancy.invitations
                FOR SELECT
                USING (
                    platform.current_org_id() IS NULL
                    AND token_hash = NULLIF(current_setting('app.invitation_token_hash', true), '')
                )
            """
        )
    )


def downgrade() -> None:
    op.execute(sa.text("DROP POLICY IF EXISTS invitation_token_lookup ON tenancy.invitations"))
    op.execute(sa.text("DROP POLICY IF EXISTS org_member_discovery ON tenancy.organizations"))
    op.execute(sa.text("DROP POLICY IF EXISTS membership_self_discovery ON tenancy.memberships"))

    for role_code, permission in EXTRA_ROLE_PERMISSIONS:
        op.execute(
            sa.text(
                "DELETE FROM tenancy.role_permissions WHERE role_code = :role AND permission = :perm"
            ).bindparams(role=role_code, perm=permission)
        )

    op.drop_column("projects", "deleted_at", schema="project")
    op.drop_column("projects", "archived_at", schema="project")
    op.drop_column("users", "default_org_id", schema="identity")
