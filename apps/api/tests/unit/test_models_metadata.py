from __future__ import annotations

import importlib.util
from pathlib import Path

from archon_api.core.db.models_registry import TENANT_RLS_TABLES, get_target_metadata

MIGRATION_0001 = (
    Path(__file__).resolve().parents[2]
    / "alembic"
    / "versions"
    / "20261216_0001_initial_core_schemas_and_rls.py"
)
MIGRATION_0003 = (
    Path(__file__).resolve().parents[2]
    / "alembic"
    / "versions"
    / "20261217_0003_design_models_and_revisions.py"
)
MIGRATION_0004 = (
    Path(__file__).resolve().parents[2]
    / "alembic"
    / "versions"
    / "20261217_0004_ai_runs_proposals_and_tools.py"
)
MIGRATION_0005 = (
    Path(__file__).resolve().parents[2]
    / "alembic"
    / "versions"
    / "20261217_0005_phase6_intelligence_memory_and_analyses.py"
)
MIGRATION_0006 = (
    Path(__file__).resolve().parents[2]
    / "alembic"
    / "versions"
    / "20261217_0006_phase7_construction_engine.py"
)
MIGRATION_0007 = (
    Path(__file__).resolve().parents[2]
    / "alembic"
    / "versions"
    / "20261217_0007_phase8_professional_workflows.py"
)
MIGRATION_0008 = (
    Path(__file__).resolve().parents[2] / "alembic" / "versions" / "20261217_0008_phase9_commercial_saas.py"
)


def test_all_core_schemas_and_rls_tables_registered() -> None:
    metadata = get_target_metadata()
    registered = set(metadata.tables.keys())
    expected_tables = {
        "identity.users",
        "identity.user_identities",
        "identity.sessions",
        "identity.api_keys",
        "tenancy.organizations",
        "tenancy.roles",
        "tenancy.role_permissions",
        "tenancy.memberships",
        "tenancy.invitations",
        "project.projects",
        "project.project_members",
        "project.sites",
        "project.plots",
        "project.buildings",
        "platform.jobs",
        "platform.outbox",
        "platform.idempotency_keys",
        "audit.events",
    }
    assert expected_tables <= registered

    # Every table with an org_id column MUST be listed in TENANT_RLS_TABLES
    rls_names = {f"{schema}.{table}" for schema, table, _ in TENANT_RLS_TABLES}
    for fq_name, tbl in metadata.tables.items():
        if "org_id" in tbl.columns:
            assert fq_name in rls_names, f"{fq_name} has org_id but is missing from TENANT_RLS_TABLES"


def test_project_child_tables_have_composite_org_foreign_keys() -> None:
    metadata = get_target_metadata()
    for child in ("project.project_members", "project.sites", "project.plots", "project.buildings"):
        tbl = metadata.tables[child]
        composite_fks = [fk for fk in tbl.foreign_key_constraints if len(fk.column_keys) >= 2]
        assert composite_fks, f"{child} must declare a composite FK including org_id"
        assert any("org_id" in fk.column_keys for fk in composite_fks)


def test_migration_0001_and_0003_rls_tables_match_registry() -> None:
    s1 = importlib.util.spec_from_file_location("mig0001", MIGRATION_0001)
    assert s1 is not None
    assert s1.loader is not None
    m1 = importlib.util.module_from_spec(s1)
    s1.loader.exec_module(m1)

    s3 = importlib.util.spec_from_file_location("mig0003", MIGRATION_0003)
    assert s3 is not None
    assert s3.loader is not None
    m3 = importlib.util.module_from_spec(s3)
    s3.loader.exec_module(m3)

    s4 = importlib.util.spec_from_file_location("mig0004", MIGRATION_0004)
    assert s4 is not None
    assert s4.loader is not None
    m4 = importlib.util.module_from_spec(s4)
    s4.loader.exec_module(m4)

    s5 = importlib.util.spec_from_file_location("mig0005", MIGRATION_0005)
    assert s5 is not None
    assert s5.loader is not None
    m5 = importlib.util.module_from_spec(s5)
    s5.loader.exec_module(m5)

    s6 = importlib.util.spec_from_file_location("mig0006", MIGRATION_0006)
    assert s6 is not None
    assert s6.loader is not None
    m6 = importlib.util.module_from_spec(s6)
    s6.loader.exec_module(m6)

    s7 = importlib.util.spec_from_file_location("mig0007", MIGRATION_0007)
    assert s7 is not None
    assert s7.loader is not None
    m7 = importlib.util.module_from_spec(s7)
    s7.loader.exec_module(m7)

    s8 = importlib.util.spec_from_file_location("mig0008", MIGRATION_0008)
    assert s8 is not None
    assert s8.loader is not None
    m8 = importlib.util.module_from_spec(s8)
    s8.loader.exec_module(m8)

    assert set(m1.RLS_TABLES) | set(m3.DESIGN_RLS_TABLES) | set(m4.AI_RLS_TABLES) | set(
        m5.PHASE6_RLS_TABLES
    ) | set(m6.CONSTRUCTION_RLS_TABLES) | set(m7.WORKFLOW_RLS_TABLES) | set(m8.SAAS_RLS_TABLES) == set(
        TENANT_RLS_TABLES
    )
