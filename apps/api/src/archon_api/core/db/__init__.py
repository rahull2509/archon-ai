"""Database package exports."""

from archon_api.core.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from archon_api.core.db.engine import (
    DatabaseRoleInfo,
    check_db_ready,
    create_db_engine,
    create_runtime_engine,
    create_session_factory,
    inspect_connection_role,
)
from archon_api.core.db.tenancy import (
    APP_ORG_ID_SETTING,
    APP_USER_ID_SETTING,
    TenantContext,
    clear_tenant_context,
    set_tenant_context,
    tenant_transaction,
    unscoped_transaction,
)

__all__ = [
    "APP_ORG_ID_SETTING",
    "APP_USER_ID_SETTING",
    "Base",
    "DatabaseRoleInfo",
    "TenantContext",
    "TimestampMixin",
    "UUIDPrimaryKeyMixin",
    "check_db_ready",
    "clear_tenant_context",
    "create_db_engine",
    "create_runtime_engine",
    "create_session_factory",
    "inspect_connection_role",
    "set_tenant_context",
    "tenant_transaction",
    "unscoped_transaction",
]
