"""Database migration reversibility, role privilege separation, and audit immutability tests."""

from __future__ import annotations

import subprocess
from collections.abc import Callable

import pytest
from sqlalchemy import text
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from archon_api.core.db.engine import inspect_connection_role
from archon_api.core.db.tenancy import TenantContext, tenant_transaction, unscoped_transaction
from archon_api.core.ids import new_uuid7
from archon_api.modules.audit.api import record_audit_event
from archon_api.modules.tenancy.models import Organization

pytestmark = pytest.mark.integration


async def test_runtime_role_is_least_privilege_non_bypassrls(app_engine: AsyncEngine) -> None:
    role = await inspect_connection_role(app_engine)
    assert role.role_name == "archon_app"
    assert role.is_superuser is False
    assert role.bypass_rls is False

    # Runtime role MUST NOT be able to execute DDL or modify alembic_version.
    async with app_engine.begin() as conn:
        with pytest.raises(ProgrammingError):
            await conn.execute(text("CREATE TABLE project.unauthorized_ddl (id int)"))
    async with app_engine.begin() as conn:
        with pytest.raises(ProgrammingError):
            await conn.execute(text("DELETE FROM platform.alembic_version"))


async def test_rbac_seed_catalog_is_readable_and_read_only_for_app_role(
    app_session_factory: async_sessionmaker[AsyncSession],
) -> None:
    async with unscoped_transaction(app_session_factory) as session:
        roles = set((await session.scalars(text("SELECT code FROM tenancy.roles"))).all())
        assert roles == {
            "owner",
            "admin",
            "architect",
            "engineer",
            "designer",
            "contractor",
            "viewer",
            "billing_admin",
        }
        perm_count = await session.scalar(text("SELECT count(*) FROM tenancy.role_permissions"))
        assert perm_count is not None
        assert perm_count >= 25

    async def _insert_role() -> None:
        async with unscoped_transaction(app_session_factory) as session:
            await session.execute(
                text("INSERT INTO tenancy.roles (code, description) VALUES ('hacker', 'nope')")
            )

    with pytest.raises(ProgrammingError):
        await _insert_role()


async def test_audit_events_is_append_only_for_both_app_and_migrator(
    app_session_factory: async_sessionmaker[AsyncSession],
    migrator_engine: AsyncEngine,
) -> None:
    org_id = new_uuid7()
    ctx = TenantContext(org_id=org_id)
    async with tenant_transaction(app_session_factory, ctx) as session:
        session.add(Organization(id=org_id, name="Audit Org", slug=f"audit-{org_id.hex[:8]}"))
        await session.flush()
        ev = await record_audit_event(
            session,
            org_id=org_id,
            actor_kind="system",
            action="org.created",
            resource_type="organization",
            resource_id=str(org_id),
        )
        event_id = ev.id

    async def _app_update() -> None:
        async with tenant_transaction(app_session_factory, ctx) as session:
            await session.execute(
                text("UPDATE audit.events SET action = 'tampered' WHERE id = :id"),
                {"id": event_id},
            )

    async def _app_delete() -> None:
        async with tenant_transaction(app_session_factory, ctx) as session:
            await session.execute(text("DELETE FROM audit.events WHERE id = :id"), {"id": event_id})

    async def _migrator_update() -> None:
        async with migrator_engine.begin() as conn:
            await conn.execute(text("SELECT set_config('app.org_id', :org, true)"), {"org": str(org_id)})
            await conn.execute(
                text("UPDATE audit.events SET action = 'tampered' WHERE id = :id"),
                {"id": event_id},
            )

    # archon_app cannot UPDATE or DELETE audit.events (revoked privileges + trigger)
    with pytest.raises(ProgrammingError):
        await _app_update()
    with pytest.raises(ProgrammingError):
        await _app_delete()

    # Even table owner archon_migrator is blocked by the immutability trigger
    with pytest.raises(ProgrammingError, match="append-only"):
        await _migrator_update()


def test_alembic_downgrade_base_and_reupgrade_head(
    alembic_runner: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    down = alembic_runner("downgrade", "base")
    assert down.returncode == 0, f"downgrade base failed:\n{down.stdout}\n{down.stderr}"

    up = alembic_runner("upgrade", "head")
    assert up.returncode == 0, f"re-upgrade head failed:\n{up.stdout}\n{up.stderr}"
