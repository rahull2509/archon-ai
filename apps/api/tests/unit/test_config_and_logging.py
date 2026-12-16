from __future__ import annotations

import json
import logging
import uuid

import pytest
from pydantic import SecretStr, ValidationError

from archon_api.core.config import Environment, Settings
from archon_api.core.logging import (
    JsonFormatter,
    configure_logging,
    org_id_var,
    redact_value,
    request_id_var,
)


def test_settings_require_asyncpg_and_redis_schemes() -> None:
    with pytest.raises(ValidationError, match="postgresql\\+asyncpg://"):
        Settings(
            _env_file=None,  # type: ignore[call-arg]
            database_url=SecretStr("postgresql://user:pass@localhost/db"),
            redis_url=SecretStr("redis://localhost:6379/0"),
        )

    with pytest.raises(ValidationError, match="redis://"):
        Settings(
            _env_file=None,  # type: ignore[call-arg]
            database_url=SecretStr("postgresql+asyncpg://user:pass@localhost/db"),
            redis_url=SecretStr("http://localhost:6379"),
        )


def test_settings_effective_jwks_url_derivation() -> None:
    s = Settings(
        _env_file=None,  # type: ignore[call-arg]
        database_url=SecretStr("postgresql+asyncpg://u:p@localhost/db"),
        redis_url=SecretStr("redis://localhost:6379/0"),
        oidc_issuer="https://clerk.example.com/",
    )
    assert s.effective_jwks_url == "https://clerk.example.com/.well-known/jwks.json"

    s_explicit = Settings(
        _env_file=None,  # type: ignore[call-arg]
        database_url=SecretStr("postgresql+asyncpg://u:p@localhost/db"),
        redis_url=SecretStr("redis://localhost:6379/0"),
        oidc_issuer="https://clerk.example.com",
        oidc_jwks_url="https://custom.example.com/keys",
    )
    assert s_explicit.effective_jwks_url == "https://custom.example.com/keys"


def test_settings_secret_str_does_not_leak_in_repr(test_settings: Settings) -> None:
    rendered = repr(test_settings)
    assert "test_pw" not in rendered
    assert test_settings.environment is Environment.TEST


def test_json_formatter_includes_correlation_and_redacts_secrets() -> None:
    formatter = JsonFormatter(service="archon-api", environment="test")
    req_id = str(uuid.uuid4())
    org_id = str(uuid.uuid4())
    t1 = request_id_var.set(req_id)
    t2 = org_id_var.set(org_id)
    try:
        record = logging.LogRecord(
            name="archon_api.test",
            level=logging.INFO,
            pathname=__file__,
            lineno=1,
            msg="user action",
            args=(),
            exc_info=None,
        )
        record.authorization = "Bearer top-secret"
        record.nested = {"db_password": "pw", "safe": "ok", "items": [{"api_key": "k"}]}
        output = json.loads(formatter.format(record))
    finally:
        request_id_var.reset(t1)
        org_id_var.reset(t2)

    assert output["message"] == "user action"
    assert output["request_id"] == req_id
    assert output["org_id"] == org_id
    assert output["authorization"] == "[REDACTED]"
    assert output["nested"]["db_password"] == "[REDACTED]"
    assert output["nested"]["safe"] == "ok"
    assert output["nested"]["items"][0]["api_key"] == "[REDACTED]"


def test_redact_value_handles_primitives() -> None:
    assert redact_value("count", 42) == 42
    assert redact_value("refresh_token", "abc") == "[REDACTED]"


def test_configure_logging_switches_formats() -> None:
    configure_logging(level="DEBUG", log_format="json", service="svc", environment="test")
    root = logging.getLogger()
    assert len(root.handlers) == 1
    assert isinstance(root.handlers[0].formatter, JsonFormatter)

    configure_logging(level="INFO", log_format="text", service="svc", environment="test")
    assert not isinstance(root.handlers[0].formatter, JsonFormatter)
