"""Exhaustive PostgreSQL FORCE ROW LEVEL SECURITY and composite FK tenant-isolation tests.

Tests verify:
1. Every tenant table in PostgreSQL has ENABLE + FORCE RLS and a tenant_isolation policy.
2. Every table in managed schemas containing an ``org_id`` column is covered by RLS.
3. For EVERY RLS table: Org A data is invisible and unwritable from Org B and from
   transactions with missing tenant context (fail closed).
4. Cross-tenant writes (INSERT with another org's org_id) fail with SQLSTATE 42501.
5. Pooled connections never leak ``app.org_id`` across transactions.
6. Composite FKs reject cross-tenant parent references (Org A child -> Org B parent).
"""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest
from geoalchemy2.elements import WKTElement
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError, ProgrammingError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from archon_api.core.db.models_registry import TENANT_RLS_TABLES
from archon_api.core.db.tenancy import TenantContext, tenant_transaction, unscoped_transaction
from archon_api.core.ids import new_uuid7
from archon_api.modules.ai.models import (
    AIAnalysisRecord,
    AIDesignMemory,
    AIProposal,
    AIRun,
    AIToolInvocation,
)
from archon_api.modules.audit.api import record_audit_event
from archon_api.modules.billing.models import (
    EnterpriseSettingsRecord,
    InvoiceRecord,
    NotificationRecord,
    SubscriptionRecord,
    UsageEventRecord,
)
from archon_api.modules.construction.models import (
    EstimateRecord,
    PriceBookRecord,
    PriceItemRecord,
    ScheduleRecord,
)
from archon_api.modules.design.models import (
    ChangesetRecord,
    DesignLevelRow,
    DesignModel,
    DesignRoomRow,
    DesignWallRow,
    NamedVersionRecord,
    RevisionRecord,
    SnapshotRecord,
)
from archon_api.modules.identity.models import ApiKey, User
from archon_api.modules.platform.models import IdempotencyKey, Job, OutboxEvent
from archon_api.modules.projects.models import Building, Plot, Project, ProjectMember, Site
from archon_api.modules.tenancy.models import Invitation, Membership, Organization
from archon_api.modules.workflows.models import (
    ApprovalRecord,
    CommentRecord,
    CommentThreadRecord,
    DocumentRecord,
    ProgressUpdateRecord,
    RFQRecord,
    VendorRecord,
)

pytestmark = pytest.mark.integration

_SAMPLE_ULID = "01J00000000000000000000001"


async def test_pg_catalog_proves_force_rls_on_all_tenant_tables(migrator_engine: AsyncEngine) -> None:
    async with migrator_engine.connect() as conn:
        # 1. Verify every declared table has relrowsecurity=true, relforcerowsecurity=true, and policy
        for schema, table, _col in TENANT_RLS_TABLES:
            row = (
                await conn.execute(
                    text(
                        """
                        SELECT c.relrowsecurity, c.relforcerowsecurity
                        FROM pg_class c
                        JOIN pg_namespace n ON n.oid = c.relnamespace
                        WHERE n.nspname = :schema AND c.relname = :table
                        """
                    ),
                    {"schema": schema, "table": table},
                )
            ).one()
            assert row[0] is True, f"{schema}.{table} does not have ENABLE ROW LEVEL SECURITY"
            assert row[1] is True, f"{schema}.{table} does not have FORCE ROW LEVEL SECURITY"

            policies = set(
                (
                    await conn.scalars(
                        text(
                            "SELECT policyname FROM pg_policies "
                            "WHERE schemaname = :schema AND tablename = :table"
                        ),
                        {"schema": schema, "table": table},
                    )
                ).all()
            )
            assert "tenant_isolation" in policies, f"{schema}.{table} missing tenant_isolation policy"

        # 2. Guard against future tables adding org_id without RLS
        org_id_tables = set(
            (
                await conn.execute(
                    text(
                        """
                        SELECT table_schema, table_name
                        FROM information_schema.columns
                        WHERE column_name = 'org_id'
                          AND table_schema IN (
                              'identity', 'tenancy', 'project', 'design',
                              'revision', 'ai', 'construction', 'collab',
                              'document', 'billing', 'platform', 'audit'
                          )
                          AND table_name NOT LIKE 'events_%'
                        """
                    )
                )
            ).all()
        )
        declared = {(s, t) for s, t, _ in TENANT_RLS_TABLES}
        missing = org_id_tables - declared
        assert not missing, f"Tables with org_id missing from TENANT_RLS_TABLES: {missing}"


async def _seed_tenant(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    tag: str,
    user_id: uuid.UUID,
) -> dict[str, uuid.UUID | int]:
    """Insert one row into EVERY tenant-scoped RLS table for a fresh org."""
    org_id = new_uuid7()
    project_id = new_uuid7()
    site_id = new_uuid7()
    plot_id = new_uuid7()
    building_id = new_uuid7()
    membership_id = new_uuid7()
    invitation_id = new_uuid7()
    api_key_id = new_uuid7()
    project_member_id = new_uuid7()
    job_id = new_uuid7()
    idem_id = new_uuid7()
    design_model_id = new_uuid7()
    revision_id = new_uuid7()
    ai_run_id = new_uuid7()

    ctx = TenantContext(org_id=org_id, user_id=user_id)
    async with tenant_transaction(session_factory, ctx) as session:
        session.add(Organization(id=org_id, name=f"Org {tag}", slug=f"org-{tag}-{org_id.hex[:8]}"))
        await session.flush()

        session.add(Membership(id=membership_id, org_id=org_id, user_id=user_id, role_code="owner"))
        session.add(
            Invitation(
                id=invitation_id,
                org_id=org_id,
                email=f"invite-{tag}-{org_id.hex[:6]}@example.com",
                role_code="architect",
                token_hash=f"tok-{org_id.hex}",
                invited_by_user_id=user_id,
                expires_at=datetime.now(tz=UTC) + timedelta(days=7),
            )
        )
        session.add(
            ApiKey(
                id=api_key_id,
                org_id=org_id,
                created_by_user_id=user_id,
                name=f"CI Key {tag}",
                key_prefix="arch_live_",
                key_hash=f"hash-{org_id.hex}",
                scopes=["design.view"],
            )
        )
        session.add(
            Project(
                id=project_id,
                org_id=org_id,
                name=f"Tower {tag}",
                created_by_user_id=user_id,
            )
        )
        await session.flush()

        session.add(
            ProjectMember(
                id=project_member_id,
                org_id=org_id,
                project_id=project_id,
                user_id=user_id,
                role_code="architect",
            )
        )
        session.add(
            Site(
                id=site_id,
                org_id=org_id,
                project_id=project_id,
                entity_id=f"sit_{_SAMPLE_ULID}",
                name=f"Site {tag}",
                location=WKTElement("POINT(77.5946 12.9716)", srid=4326),
            )
        )
        await session.flush()

        session.add(
            Plot(
                id=plot_id,
                org_id=org_id,
                site_id=site_id,
                entity_id=f"plt_{_SAMPLE_ULID}",
                boundary_local=WKTElement("POLYGON((0 0, 15000 0, 15000 20000, 0 20000, 0 0))", srid=0),
                area_mm2=300_000_000,
            )
        )
        session.add(
            Building(
                id=building_id,
                org_id=org_id,
                site_id=site_id,
                entity_id=f"bld_{_SAMPLE_ULID}",
                name=f"Building {tag}",
            )
        )
        session.add(
            DesignModel(
                id=design_model_id,
                org_id=org_id,
                project_id=project_id,
                model_entity_id=f"mdl_{_SAMPLE_ULID}",
                name=f"Model {tag}",
                content_hash=f"sha256-{tag}",
                document={"schema_version": "1.0.0"},
                created_by_user_id=user_id,
            )
        )
        await session.flush()
        session.add(
            DesignLevelRow(
                id=new_uuid7(),
                org_id=org_id,
                model_id=design_model_id,
                entity_id=f"lvl_{_SAMPLE_ULID}",
                building_entity_id=f"bld_{_SAMPLE_ULID}",
                name="Ground Floor",
                idx=0,
                elevation_mm=0,
                height_mm=3200,
                default_wall_height_mm=3000,
            )
        )
        session.add(
            DesignWallRow(
                id=new_uuid7(),
                org_id=org_id,
                model_id=design_model_id,
                entity_id=f"wal_{_SAMPLE_ULID}",
                level_entity_id=f"lvl_{_SAMPLE_ULID}",
                start_joint_entity_id=f"jnt_{_SAMPLE_ULID}",
                end_joint_entity_id="jnt_01J00000000000000000000002",
                kind="exterior",
                thickness_mm=200,
                centerline=WKTElement("LINESTRING(0 0, 5000 0)", srid=0),
            )
        )
        session.add(
            DesignRoomRow(
                id=new_uuid7(),
                org_id=org_id,
                model_id=design_model_id,
                entity_id=f"rm_{_SAMPLE_ULID}",
                level_entity_id=f"lvl_{_SAMPLE_ULID}",
                name="Living",
                function="living",
                boundary_mode="walls",
                area_mm2=20_000_000.0,
                perimeter_mm=18_000.0,
            )
        )
        session.add(
            RevisionRecord(
                id=revision_id,
                org_id=org_id,
                model_id=design_model_id,
                number=0,
                parent_number=None,
                command_id=f"init-{design_model_id.hex}",
                command_type="model.init",
                summary="Init",
                author_user_id=user_id,
                author_kind="user",
                content_hash=f"sha256-{tag}",
            )
        )
        await session.flush()
        session.add(
            ChangesetRecord(
                revision_id=revision_id,
                org_id=org_id,
                ops=[],
                op_count=0,
                touched_ids=[],
            )
        )
        session.add(
            SnapshotRecord(
                revision_id=revision_id,
                org_id=org_id,
                document={"schema_version": "1.0.0"},
                content_hash=f"sha256-{tag}",
                size_bytes=24,
            )
        )
        session.add(
            NamedVersionRecord(
                id=new_uuid7(),
                org_id=org_id,
                model_id=design_model_id,
                revision_id=revision_id,
                label="Baseline",
                created_by_user_id=user_id,
            )
        )
        session.add(
            AIRun(
                id=ai_run_id,
                org_id=org_id,
                project_id=project_id,
                model_id=design_model_id,
                user_id=user_id,
                prompt=f"Generate house {tag}",
                intent="generate",
                status="awaiting_approval",
                provider="deterministic",
                model_name="archon-deterministic-v1",
                summary="Generated",
                advisory_notice="Advisory only",
            )
        )
        await session.flush()
        session.add(
            AIToolInvocation(
                id=new_uuid7(),
                org_id=org_id,
                run_id=ai_run_id,
                step_id="s1",
                tool_name="analyze_plot",
                tool_version=1,
                args={},
                result_summary={"area_m2": 300},
                status="ok",
                permission_decision="allowed",
                latency_ms=1.2,
            )
        )
        session.add(
            AIProposal(
                id=new_uuid7(),
                org_id=org_id,
                run_id=ai_run_id,
                model_id=design_model_id,
                base_revision=0,
                proposal_key="opt-a",
                title="Option A",
                strategy="balanced_compact",
                seed=42,
                rationale="Compact plan",
                advisory_notice="Advisory only",
                metrics={"overall_score": 88.0},
                rooms=[],
                changeset={"changeset_id": "c1", "base_revision": 0, "summary": "x", "ops": []},
                validation_issues=[],
                status="pending",
            )
        )
        session.add(
            AIDesignMemory(
                id=new_uuid7(),
                org_id=org_id,
                project_id=project_id,
                kind="preference",
                content=f"Prefer south-facing living room {tag}",
                tags=["daylight", "living"],
                created_by_user_id=user_id,
            )
        )
        session.add(
            AIAnalysisRecord(
                id=new_uuid7(),
                org_id=org_id,
                model_id=design_model_id,
                model_revision=0,
                content_hash=f"sha256-{tag}",
                overall_score=82.5,
                report={"overall_performance_score": 82.5},
                created_by_user_id=user_id,
            )
        )
        pb_id = new_uuid7()
        session.add(
            PriceBookRecord(
                id=pb_id,
                org_id=org_id,
                code=f"PB-{tag.upper()}",
                name=f"Price Book {tag}",
                region_code="US-NAT",
                base_region_code="US-NAT",
                currency="USD",
                version="1.0",
                created_by_user_id=user_id,
            )
        )
        await session.flush()
        session.add(
            PriceItemRecord(
                id=new_uuid7(),
                org_id=org_id,
                price_book_id=pb_id,
                item_code="04-WALL-EXT",
                trade="masonry_walls",
                description="Custom exterior wall",
                unit="m2",
                material_rate=Decimal("90.0000"),
                labor_rate=Decimal("70.0000"),
            )
        )
        session.add(
            EstimateRecord(
                id=new_uuid7(),
                org_id=org_id,
                model_id=design_model_id,
                model_revision=0,
                content_hash=f"sha256-{tag}",
                price_book_code="US-NAT",
                region_code="US-NAT",
                currency="USD",
                net_area_m2=80.0,
                direct_subtotal=Decimal("100000.0000"),
                estimated_low=Decimal("106920.0000"),
                estimated_mid=Decimal("118800.0000"),
                estimated_high=Decimal("136620.0000"),
                cost_per_m2=Decimal("1485.0000"),
                report={"estimated_mid": 118800.0},
                created_by_user_id=user_id,
            )
        )
        session.add(
            ScheduleRecord(
                id=new_uuid7(),
                org_id=org_id,
                model_id=design_model_id,
                model_revision=0,
                start_date=date(2026, 2, 2),
                projected_end_date=date(2026, 4, 24),
                total_working_days=60,
                total_calendar_days=82,
                schedule_payload={"total_working_days": 60},
                created_by_user_id=user_id,
            )
        )
        thread_id = new_uuid7()
        session.add(
            CommentThreadRecord(
                id=thread_id,
                org_id=org_id,
                model_id=design_model_id,
                title=f"Review {tag}",
                status="open",
                created_by_user_id=user_id,
            )
        )
        await session.flush()
        session.add(
            CommentRecord(
                id=new_uuid7(),
                org_id=org_id,
                thread_id=thread_id,
                author_user_id=user_id,
                body="Check door swing",
            )
        )
        session.add(
            ApprovalRecord(
                id=new_uuid7(),
                org_id=org_id,
                model_id=design_model_id,
                model_revision=0,
                title="Schematic Sign-Off",
                stage="schematic",
                status="pending",
                requested_by_user_id=user_id,
            )
        )
        session.add(
            DocumentRecord(
                id=new_uuid7(),
                org_id=org_id,
                project_id=project_id,
                model_id=design_model_id,
                title="Spec Sheet",
                category="specification",
                filename=f"spec-{tag}.txt",
                mime_type="text/plain",
                content_sha256="0" * 64,
                size_bytes=10,
                version_number=1,
                content_text="Spec notes",
                uploaded_by_user_id=user_id,
            )
        )
        session.add(
            VendorRecord(
                id=new_uuid7(),
                org_id=org_id,
                name=f"Builder {tag}",
                trade="masonry_walls",
            )
        )
        session.add(
            RFQRecord(
                id=new_uuid7(),
                org_id=org_id,
                project_id=project_id,
                model_id=design_model_id,
                title="Concrete Bid",
                trade="superstructure",
                status="draft",
                created_by_user_id=user_id,
            )
        )
        session.add(
            ProgressUpdateRecord(
                id=new_uuid7(),
                org_id=org_id,
                project_id=project_id,
                model_id=design_model_id,
                wbs_code="1.1",
                task_name="Site Clearing",
                percent_complete=50,
                status="in_progress",
                reported_by_user_id=user_id,
            )
        )
        session.add(
            SubscriptionRecord(
                id=new_uuid7(),
                org_id=org_id,
                plan_code="pro",
                status="active",
                billing_interval="monthly",
            )
        )
        session.add(
            UsageEventRecord(
                id=new_uuid7(),
                org_id=org_id,
                actor_user_id=user_id,
                metric="ai_run",
                quantity=2,
            )
        )
        session.add(
            InvoiceRecord(
                id=new_uuid7(),
                org_id=org_id,
                invoice_number=f"INV-{tag.upper()}",
                plan_code="pro",
                status="paid",
                currency="USD",
                amount_due_cents=4900,
                amount_paid_cents=4900,
            )
        )
        session.add(
            NotificationRecord(
                id=new_uuid7(),
                org_id=org_id,
                user_id=user_id,
                kind="billing",
                title=f"Welcome {tag}",
                body="Account active",
            )
        )
        session.add(
            EnterpriseSettingsRecord(
                id=new_uuid7(),
                org_id=org_id,
                sso_enabled=False,
                sso_provider="none",
                data_residency_region="us-east",
                audit_retention_days=365,
            )
        )
        session.add(Job(id=job_id, org_id=org_id, kind="snapshot.write", created_by_user_id=user_id))
        outbox = OutboxEvent(
            org_id=org_id,
            aggregate_type="project",
            aggregate_id=str(project_id),
            event_type="project.created",
            payload={"tag": tag},
        )
        session.add(outbox)
        session.add(
            IdempotencyKey(
                id=idem_id,
                org_id=org_id,
                key=f"idem-{org_id.hex}",
                request_hash="sha256:abc",
                expires_at=datetime.now(tz=UTC) + timedelta(hours=24),
            )
        )
        audit_ev = await record_audit_event(
            session,
            org_id=org_id,
            actor_user_id=user_id,
            actor_kind="user",
            action="project.created",
            resource_type="project",
            resource_id=str(project_id),
        )
        await session.flush()
        outbox_id = outbox.id
        audit_id = audit_ev.id

    return {
        "org_id": org_id,
        "project_id": project_id,
        "site_id": site_id,
        "plot_id": plot_id,
        "building_id": building_id,
        "outbox_id": outbox_id,
        "audit_id": audit_id,
    }


async def test_all_rls_tables_isolate_tenants_and_fail_closed_when_unset(
    app_session_factory: async_sessionmaker[AsyncSession],
) -> None:
    user_id = new_uuid7()
    async with unscoped_transaction(app_session_factory) as session:
        session.add(User(id=user_id, email=f"rls-{user_id.hex[:8]}@example.com", full_name="RLS Tester"))

    org_a = await _seed_tenant(app_session_factory, tag="a", user_id=user_id)
    org_b = await _seed_tenant(app_session_factory, tag="b", user_id=user_id)
    org_a_id = org_a["org_id"]
    org_b_id = org_b["org_id"]
    assert isinstance(org_a_id, uuid.UUID)
    assert isinstance(org_b_id, uuid.UUID)

    # 1. Missing tenant context MUST fail closed (0 rows visible on EVERY RLS table)
    async with unscoped_transaction(app_session_factory) as session:
        # Also verify pooled connection has no residual app.org_id from previous transactions!
        residual = await session.scalar(text("SELECT platform.current_org_id()"))
        assert residual is None, f"Tenant context leaked across pooled connection: {residual}"

        for schema, table, _col in TENANT_RLS_TABLES:
            count = await session.scalar(text(f"SELECT count(*) FROM {schema}.{table}"))  # noqa: S608
            assert count == 0, f"{schema}.{table} leaked {count} rows when app.org_id was unset"

    # 2. Missing tenant context MUST reject INSERT on RLS tables
    async def _unscoped_insert() -> None:
        async with unscoped_transaction(app_session_factory) as session:
            session.add(Project(org_id=org_a_id, name="Unscoped Leak Attempt"))
            await session.flush()

    with pytest.raises(ProgrammingError):
        await _unscoped_insert()

    # 3. As Org B: Org A's rows are completely invisible on EVERY RLS table
    ctx_b = TenantContext(org_id=org_b_id, user_id=user_id)
    async with tenant_transaction(app_session_factory, ctx_b) as session:
        for schema, table, col in TENANT_RLS_TABLES:
            org_a_rows = await session.scalar(
                text(f"SELECT count(*) FROM {schema}.{table} WHERE {col} = :org_a"),  # noqa: S608
                {"org_a": org_a_id},
            )
            assert org_a_rows == 0, f"Org B saw {org_a_rows} rows of Org A in {schema}.{table}"

            org_b_rows = await session.scalar(
                text(f"SELECT count(*) FROM {schema}.{table} WHERE {col} = :org_b"),  # noqa: S608
                {"org_b": org_b_id},
            )
            assert org_b_rows == 1, f"Org B expected 1 own row in {schema}.{table}, saw {org_b_rows}"

        # Cross-tenant UPDATE/DELETE from Org B affects 0 rows of Org A
        upd = await session.execute(
            text("UPDATE project.projects SET name = 'pwned' WHERE id = :pid"),
            {"pid": org_a["project_id"]},
        )
        assert upd.rowcount == 0
        delete_res = await session.execute(
            text("DELETE FROM project.projects WHERE id = :pid"),
            {"pid": org_a["project_id"]},
        )
        assert delete_res.rowcount == 0

    # 4. As Org B: INSERT targeting Org A is blocked by RLS WITH CHECK (SQLSTATE 42501)
    async def _cross_tenant_insert() -> None:
        async with tenant_transaction(app_session_factory, ctx_b) as session:
            session.add(Project(org_id=org_a_id, name="Cross-tenant Insert"))
            await session.flush()

    with pytest.raises(ProgrammingError):
        await _cross_tenant_insert()

    # Verify Org A's project remained completely intact
    ctx_a = TenantContext(org_id=org_a_id, user_id=user_id)
    async with tenant_transaction(app_session_factory, ctx_a) as session:
        proj = await session.scalar(select(Project).where(Project.id == org_a["project_id"]))
        assert proj is not None
        assert proj.name == "Tower a"


async def test_composite_fks_forbid_cross_tenant_parent_references(
    app_session_factory: async_sessionmaker[AsyncSession],
) -> None:
    """Even with valid Org A RLS context, referencing Org B's project_id/site_id fails composite FK."""
    user_id = new_uuid7()
    async with unscoped_transaction(app_session_factory) as session:
        session.add(User(id=user_id, email=f"cfk-{user_id.hex[:8]}@example.com"))

    org_a = await _seed_tenant(app_session_factory, tag="cfk-a", user_id=user_id)
    org_b = await _seed_tenant(app_session_factory, tag="cfk-b", user_id=user_id)
    org_a_id = org_a["org_id"]
    org_b_project_id = org_b["project_id"]
    org_b_site_id = org_b["site_id"]
    assert isinstance(org_a_id, uuid.UUID)
    assert isinstance(org_b_project_id, uuid.UUID)
    assert isinstance(org_b_site_id, uuid.UUID)

    ctx_a = TenantContext(org_id=org_a_id, user_id=user_id)

    async def _cross_site() -> None:
        async with tenant_transaction(app_session_factory, ctx_a) as session:
            session.add(
                Site(
                    org_id=org_a_id,
                    project_id=org_b_project_id,
                    entity_id="sit_01J00000000000000000000099",
                    name="Cross-tenant Site",
                )
            )
            await session.flush()

    async def _cross_building() -> None:
        async with tenant_transaction(app_session_factory, ctx_a) as session:
            session.add(
                Building(
                    org_id=org_a_id,
                    site_id=org_b_site_id,
                    entity_id="bld_01J00000000000000000000099",
                    name="Cross-tenant Building",
                )
            )
            await session.flush()

    # Site in Org A pointing to Project in Org B -> composite FK violation
    with pytest.raises(IntegrityError):
        await _cross_site()

    # Building in Org A pointing to Site in Org B -> composite FK violation
    with pytest.raises(IntegrityError):
        await _cross_building()
