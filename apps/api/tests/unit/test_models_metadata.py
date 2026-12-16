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


def test_migration_0001_rls_tables_match_registry() -> None:
    spec = importlib.util.spec_from_file_location("mig0001", MIGRATION_0001)
    assert spec is not None
    assert spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert tuple(mod.RLS_TABLES) == TENANT_RLS_TABLES
