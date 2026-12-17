"""Authoritative ORM model registry for Alembic metadata and RLS verification."""

from __future__ import annotations

from sqlalchemy import MetaData

from archon_api.core.db.base import Base
from archon_api.modules.ai import models as _ai_models
from archon_api.modules.audit import models as _audit_models
from archon_api.modules.billing import models as _billing_models
from archon_api.modules.construction import models as _construction_models
from archon_api.modules.design import models as _design_models
from archon_api.modules.identity import models as _identity_models
from archon_api.modules.platform import models as _platform_models
from archon_api.modules.projects import models as _project_models
from archon_api.modules.tenancy import models as _tenancy_models
from archon_api.modules.workflows import models as _workflows_models

# Explicitly retain imported modules so Base.metadata always contains all tables.
REGISTERED_MODEL_MODULES = (
    _identity_models,
    _tenancy_models,
    _project_models,
    _design_models,
    _ai_models,
    _construction_models,
    _workflows_models,
    _billing_models,
    _platform_models,
    _audit_models,
)

# Tables that MUST enforce PostgreSQL ENABLE + FORCE ROW LEVEL SECURITY.
# Verified by the automated tenant-isolation test suite against pg_class/pg_policies.
TENANT_RLS_TABLES: tuple[tuple[str, str, str], ...] = (
    # (schema, table, tenant_id_column)
    ("tenancy", "organizations", "id"),
    ("tenancy", "memberships", "org_id"),
    ("tenancy", "invitations", "org_id"),
    ("tenancy", "enterprise_settings", "org_id"),
    ("identity", "api_keys", "org_id"),
    ("project", "projects", "org_id"),
    ("project", "project_members", "org_id"),
    ("project", "sites", "org_id"),
    ("project", "plots", "org_id"),
    ("project", "buildings", "org_id"),
    ("design", "models", "org_id"),
    ("design", "levels", "org_id"),
    ("design", "walls", "org_id"),
    ("design", "rooms", "org_id"),
    ("revision", "revisions", "org_id"),
    ("revision", "changesets", "org_id"),
    ("revision", "snapshots", "org_id"),
    ("revision", "named_versions", "org_id"),
    ("ai", "runs", "org_id"),
    ("ai", "tool_invocations", "org_id"),
    ("ai", "proposals", "org_id"),
    ("ai", "memories", "org_id"),
    ("ai", "analyses", "org_id"),
    ("construction", "price_books", "org_id"),
    ("construction", "price_items", "org_id"),
    ("construction", "estimates", "org_id"),
    ("construction", "schedules", "org_id"),
    ("construction", "vendors", "org_id"),
    ("construction", "rfqs", "org_id"),
    ("construction", "progress_updates", "org_id"),
    ("collab", "comment_threads", "org_id"),
    ("collab", "comments", "org_id"),
    ("collab", "approvals", "org_id"),
    ("document", "documents", "org_id"),
    ("billing", "subscriptions", "org_id"),
    ("billing", "usage_events", "org_id"),
    ("billing", "invoices", "org_id"),
    ("platform", "jobs", "org_id"),
    ("platform", "outbox", "org_id"),
    ("platform", "idempotency_keys", "org_id"),
    ("platform", "notifications", "org_id"),
    ("audit", "events", "org_id"),
)


def get_target_metadata() -> MetaData:
    """Return SQLAlchemy MetaData with every domain model registered."""
    return Base.metadata
