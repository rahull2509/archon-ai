from __future__ import annotations

import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest
from starlette.requests import Request

from archon_api.core.db.dependencies import get_request_tenant_context
from archon_api.core.db.tenancy import (
    TenantContext,
    clear_tenant_context,
    set_tenant_context,
    tenant_transaction,
)
from archon_api.core.errors import TenantContextRequiredError
from archon_api.core.ids import new_uuid7


def test_uuid7_version_variant_and_monotonic_order() -> None:
    early = new_uuid7(timestamp_ms=1_700_000_000_000, rand_bytes=b"\xff" * 10)
    late = new_uuid7(timestamp_ms=1_700_000_000_001, rand_bytes=b"\x00" * 10)
    assert early.version == 7
    assert late.version == 7
    assert early < late
    assert len({new_uuid7() for _ in range(1_000)}) == 1_000


def test_tenant_context_requires_uuid_types() -> None:
    uid = new_uuid7()
    ctx = TenantContext(org_id=uid)
    assert ctx.org_id == uid
    assert ctx.user_id is None

    with pytest.raises(TypeError, match="org_id"):
        TenantContext(org_id="not-a-uuid")  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="user_id"):
        TenantContext(org_id=uid, user_id="bad")  # type: ignore[arg-type]


async def test_set_and_clear_tenant_context_require_active_transaction() -> None:
    session = MagicMock()
    session.in_transaction.return_value = False
    with pytest.raises(RuntimeError, match="active database transaction"):
        await set_tenant_context(session, TenantContext(org_id=new_uuid7()))
    with pytest.raises(RuntimeError, match="active database transaction"):
        await clear_tenant_context(session)


async def test_set_tenant_context_executes_parameterized_set_config() -> None:
    session = MagicMock()
    session.in_transaction.return_value = True
    session.execute = AsyncMock()
    org_id = uuid.uuid4()
    user_id = uuid.uuid4()

    await set_tenant_context(session, TenantContext(org_id=org_id, user_id=user_id))
    assert session.execute.await_count == 2
    first_call_params = session.execute.await_args_list[0].args[1]
    second_call_params = session.execute.await_args_list[1].args[1]
    assert first_call_params == {"setting_name": "app.org_id", "setting_val": str(org_id)}
    assert second_call_params == {"setting_name": "app.user_id", "setting_val": str(user_id)}


async def test_tenant_transaction_rejects_missing_context() -> None:
    factory = MagicMock()
    with pytest.raises(TenantContextRequiredError):
        async with tenant_transaction(factory, None):
            pass
    factory.assert_not_called()


def test_get_request_tenant_context_fails_closed() -> None:
    scope = {"type": "http", "method": "GET", "path": "/", "headers": []}
    request = Request(scope)
    with pytest.raises(TenantContextRequiredError):
        get_request_tenant_context(request)

    expected = TenantContext(org_id=new_uuid7())
    request.state.tenant_context = expected
    assert get_request_tenant_context(request) == expected
