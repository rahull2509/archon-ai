from __future__ import annotations

import importlib.util
import uuid
from pathlib import Path
from unittest.mock import AsyncMock

import httpx
import pytest

from archon_api.app import create_app
from archon_api.core.config import Settings
from archon_api.core.errors import BadRequestError
from archon_api.core.rate_limit import RateLimiter, RateLimitExceededError
from archon_api.modules.projects.service import _decode_cursor, _encode_cursor, _escape_like
from archon_api.modules.tenancy.rbac import PERMISSION_MATRIX, Permission, RoleCode
from archon_api.modules.tenancy.service import hash_invitation_token

MIG_DIR = Path(__file__).resolve().parents[2] / "alembic" / "versions"


def _load_module(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None
    assert spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_permission_matrix_matches_db_seed_migrations() -> None:
    m1 = _load_module(MIG_DIR / "20261216_0001_initial_core_schemas_and_rls.py", "mig1")
    m2 = _load_module(MIG_DIR / "20261216_0002_phase1_auth_rbac_org_project.py", "mig2")

    seeded_roles = {RoleCode(code) for code, _ in m1.SEED_ROLES}
    assert seeded_roles == set(RoleCode)

    seeded_perms: dict[RoleCode, set[Permission]] = {r: set() for r in RoleCode}
    for role_code, perm in (*m1.SEED_ROLE_PERMISSIONS, *m2.EXTRA_ROLE_PERMISSIONS):
        seeded_perms[RoleCode(role_code)].add(Permission(perm))

    for role in RoleCode:
        assert frozenset(seeded_perms[role]) == PERMISSION_MATRIX[role], f"Mismatch for role {role}"


def test_rbac_deny_by_default_invariants() -> None:
    assert Permission.ORG_BILLING in PERMISSION_MATRIX[RoleCode.OWNER]
    assert Permission.ORG_BILLING not in PERMISSION_MATRIX[RoleCode.ADMIN]
    assert Permission.PROJECTS_VIEW not in PERMISSION_MATRIX[RoleCode.BILLING_ADMIN]
    assert Permission.PROJECTS_CREATE not in PERMISSION_MATRIX[RoleCode.VIEWER]
    assert Permission.PROJECTS_DELETE not in PERMISSION_MATRIX[RoleCode.ARCHITECT]
    assert Permission.MEMBERS_MANAGE not in PERMISSION_MATRIX[RoleCode.ARCHITECT]


async def test_rate_limiter_enforces_local_and_redis_limits() -> None:
    limiter = RateLimiter()
    for _ in range(3):
        await limiter.check(redis_client=None, bucket="test", subject="127.0.0.1", limit=3, window_seconds=60)
    with pytest.raises(RateLimitExceededError) as exc_info:
        await limiter.check(redis_client=None, bucket="test", subject="127.0.0.1", limit=3, window_seconds=60)
    assert exc_info.value.status_code == 429
    assert "Retry-After" in exc_info.value.headers

    fake_redis = AsyncMock()
    fake_redis.incr.side_effect = [1, 2, 3]
    fake_redis.ttl.return_value = 45
    await limiter.check(redis_client=fake_redis, bucket="r", subject="1.2.3.4", limit=2, window_seconds=60)
    await limiter.check(redis_client=fake_redis, bucket="r", subject="1.2.3.4", limit=2, window_seconds=60)
    with pytest.raises(RateLimitExceededError) as r_exc:
        await limiter.check(
            redis_client=fake_redis, bucket="r", subject="1.2.3.4", limit=2, window_seconds=60
        )
    assert r_exc.value.headers["Retry-After"] == "45"


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/v1/me"),
        ("PATCH", "/v1/me"),
        ("GET", "/v1/me/sessions"),
        ("GET", "/v1/orgs"),
        ("POST", "/v1/orgs"),
        ("GET", f"/v1/orgs/{uuid.uuid4()}"),
        ("PATCH", f"/v1/orgs/{uuid.uuid4()}"),
        ("GET", f"/v1/orgs/{uuid.uuid4()}/members"),
        ("POST", f"/v1/orgs/{uuid.uuid4()}/invitations"),
        ("POST", "/v1/invitations/accept"),
        ("GET", f"/v1/orgs/{uuid.uuid4()}/projects"),
        ("POST", f"/v1/orgs/{uuid.uuid4()}/projects"),
        ("GET", f"/v1/orgs/{uuid.uuid4()}/projects/{uuid.uuid4()}"),
    ],
)
async def test_anonymous_users_rejected_with_401_on_all_protected_routes(
    test_settings: Settings, method: str, path: str
) -> None:
    app = create_app(settings=test_settings)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.request(method, path, json={} if method in ("POST", "PATCH") else None)
    assert resp.status_code == 401
    assert resp.json()["code"] == "MISSING_AUTH_HEADER"


async def test_bearer_token_fails_closed_when_auth_provider_not_configured(
    test_settings: Settings,
) -> None:
    app = create_app(settings=test_settings)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get("/v1/me", headers={"Authorization": "Bearer some.jwt.token"})
    assert resp.status_code == 503
    assert resp.json()["code"] == "AUTH_PROVIDER_NOT_CONFIGURED"


def test_cursor_and_token_hash_utilities() -> None:
    encoded = _encode_cursor(40)
    assert _decode_cursor(encoded) == 40
    assert _decode_cursor(None) == 0
    with pytest.raises(BadRequestError):
        _decode_cursor("not-valid-base64!!!")
    with pytest.raises(BadRequestError):
        _decode_cursor(_encode_cursor(-1))

    assert _escape_like(r"50%_off\now") == r"50\%\_off\\now"
    h = hash_invitation_token("secret-token-value")
    assert len(h) == 64
    assert h != "secret-token-value"
