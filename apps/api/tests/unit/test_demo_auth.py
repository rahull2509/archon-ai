"""Unit tests for dev-only local demo authentication and production safety guards."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr, ValidationError

from archon_api.app import create_app
from archon_api.core.auth import LocalDemoAuthProvider, build_auth_provider
from archon_api.core.config import Environment, Settings
from archon_api.core.errors import UnauthorizedError


def _make_settings(**overrides: object) -> Settings:
    base: dict[str, object] = {
        "environment": Environment.DEVELOPMENT,
        "database_url": SecretStr("postgresql+asyncpg://archon_app:test@127.0.0.1:5432/archon"),
        "redis_url": SecretStr("redis://127.0.0.1:6379/0"),
        "demo_auth_enabled": False,
    }
    base.update(overrides)
    return Settings.model_validate(base)


def test_demo_auth_forbidden_in_staging_and_production() -> None:
    for env in (Environment.STAGING, Environment.PRODUCTION):
        with pytest.raises(ValidationError, match="Demo authentication is forbidden"):
            _make_settings(
                environment=env,
                demo_auth_enabled=True,
                demo_jwt_secret=SecretStr("x" * 32),
            )
        with pytest.raises(ValidationError, match="Demo authentication is forbidden"):
            _make_settings(environment=env, auth_provider="demo")


@pytest.mark.asyncio
async def test_local_demo_provider_issues_and_verifies_jwt() -> None:
    settings = _make_settings(
        environment=Environment.DEVELOPMENT,
        auth_provider="demo",
        demo_auth_enabled=True,
        demo_jwt_secret=SecretStr("local-dev-secret-at-least-32-chars!!"),
    )
    provider = build_auth_provider(settings)
    assert isinstance(provider, LocalDemoAuthProvider)

    token = provider.issue_token(
        subject="demo:architect",
        email="architect@archon.demo",
        full_name="Demo Principal Architect",
    )
    verified = await provider.verify_token(token)
    assert verified.provider == "demo"
    assert verified.subject == "demo:architect"
    assert verified.email == "architect@archon.demo"

    with pytest.raises(UnauthorizedError):
        await provider.verify_token(token + "tampered")


def test_demo_login_route_not_mounted_when_disabled() -> None:
    app = create_app(settings=_make_settings(demo_auth_enabled=False))
    with TestClient(app) as client:
        res = client.post(
            "/v1/auth/demo-login",
            json={"email": "architect@archon.demo", "password": "wrong"},
        )
        assert res.status_code == 404
