"""Integration tests for transaction rollback, DB error handling, and live /readyz probes."""

from __future__ import annotations

import httpx
import pytest
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from archon_api.app import create_app
from archon_api.core.config import Environment, Settings
from archon_api.core.db.tenancy import TenantContext, tenant_transaction
from archon_api.core.ids import new_uuid7
from archon_api.modules.audit.api import record_audit_event
from archon_api.modules.projects.models import Project
from archon_api.modules.tenancy.models import Organization

pytestmark = pytest.mark.integration


async def test_transaction_rollback_reverts_all_changes_on_error(
    app_session_factory: async_sessionmaker[AsyncSession],
) -> None:
    org_id = new_uuid7()
    project_id = new_uuid7()
    ctx = TenantContext(org_id=org_id)

    async with tenant_transaction(app_session_factory, ctx) as session:
        session.add(Organization(id=org_id, name="Rollback Org", slug=f"rb-{org_id.hex[:8]}"))

    async def _fail_mid_tx() -> None:
        async with tenant_transaction(app_session_factory, ctx) as session:
            session.add(Project(id=project_id, org_id=org_id, name="Should Roll Back"))
            await session.flush()
            await record_audit_event(
                session,
                org_id=org_id,
                actor_kind="system",
                action="project.created",
                resource_type="project",
                resource_id=str(project_id),
            )
            raise RuntimeError("forced failure")

    # Raise mid-transaction after flushing both a project and an audit event
    with pytest.raises(RuntimeError, match="forced failure"):
        await _fail_mid_tx()

    # Verify nothing persisted
    async with tenant_transaction(app_session_factory, ctx) as session:
        found = await session.scalar(select(Project).where(Project.id == project_id))
        assert found is None


async def test_duplicate_org_slug_raises_integrity_error_and_rolls_back(
    app_session_factory: async_sessionmaker[AsyncSession],
) -> None:
    slug = f"dup-slug-{new_uuid7().hex[:8]}"
    org1 = new_uuid7()
    org2 = new_uuid7()

    async with tenant_transaction(app_session_factory, TenantContext(org_id=org1)) as session:
        session.add(Organization(id=org1, name="First", slug=slug))

    async def _insert_dup() -> None:
        async with tenant_transaction(app_session_factory, TenantContext(org_id=org2)) as session:
            session.add(Organization(id=org2, name="Second", slug=slug))
            await session.flush()

    with pytest.raises(IntegrityError):
        await _insert_dup()


async def test_live_readiness_endpoint_with_postgres_and_redis(
    app_engine: AsyncEngine,
    app_db_url: str,
    redis_url: str | None,
) -> None:
    if not redis_url:
        pytest.skip("ARCHON_TEST_REDIS_URL not set")

    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        environment=Environment.TEST,
        database_url=SecretStr(app_db_url),
        redis_url=SecretStr(redis_url),
        readiness_check_timeout_s=2.0,
    )
    app = create_app(settings=settings, db_engine=app_engine)
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.get("/readyz")

    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ready"
    assert body["checks"]["postgres"]["status"] == "ok"
    assert body["checks"]["redis"]["status"] == "ok"
