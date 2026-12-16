"""Shared pytest fixtures for ARCHON API tests."""

from __future__ import annotations

import pytest
from pydantic import SecretStr

from archon_api.core.config import Environment, Settings


def make_test_settings(**overrides: object) -> Settings:
    """Build deterministic Settings for unit tests (never reads host .env)."""
    defaults: dict[str, object] = {
        "service_name": "archon-api-test",
        "environment": Environment.TEST,
        "log_level": "INFO",
        "log_format": "json",
        "database_url": SecretStr("postgresql+asyncpg://archon_app:test_pw@127.0.0.1:5432/archon_test"),
        "redis_url": SecretStr("redis://:test_pw@127.0.0.1:6379/0"),
        "readiness_check_timeout_s": 1.0,
    }
    defaults.update(overrides)
    return Settings.model_construct(**defaults)  # validated tests construct via Settings(...) directly


@pytest.fixture
def test_settings() -> Settings:
    return Settings(
        _env_file=None,  # type: ignore[call-arg]
        service_name="archon-api-test",
        environment=Environment.TEST,
        log_level="INFO",
        log_format="json",
        database_url=SecretStr("postgresql+asyncpg://archon_app:test_pw@127.0.0.1:5432/archon_test"),
        redis_url=SecretStr("redis://:test_pw@127.0.0.1:6379/0"),
        readiness_check_timeout_s=1.0,
    )
