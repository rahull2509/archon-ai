"""Unit tests for Phase 10 production observability, Prometheus metrics, and security headers."""

from __future__ import annotations

import httpx
from pydantic import SecretStr

from archon_api.app import create_app
from archon_api.core.config import Environment, Settings
from archon_api.core.observability import init_observability, normalize_metric_path


class _FakeRedis:
    async def ping(self) -> bool:
        return True

    async def aclose(self) -> None:
        return None


def test_normalize_metric_path_bounds_uuid_and_ulid_cardinality() -> None:
    raw = (
        "/v1/orgs/550e8400-e29b-41d4-a716-446655440000"
        "/projects/550e8400-e29b-41d4-a716-446655440001"
        "/models/mdl_01J00000000000000000000001"
    )
    norm = normalize_metric_path(raw)
    assert norm == "/v1/orgs/:uuid/projects/:uuid/models/:entity_id"


def test_init_observability_runs_cleanly_without_external_keys() -> None:
    cfg = Settings(
        _env_file=None,
        environment=Environment.TEST,
        database_url=SecretStr("postgresql+asyncpg://archon_app:x@localhost:5432/archon"),
        redis_url=SecretStr("redis://localhost:6379/0"),
    )
    status = init_observability(cfg)
    assert status["prometheus"] is True
    assert status["sentry"] is False
    assert status["opentelemetry"] is False


async def test_security_headers_and_prometheus_metrics_endpoint() -> None:
    cfg = Settings(
        _env_file=None,
        environment=Environment.PRODUCTION,
        database_url=SecretStr("postgresql+asyncpg://archon_app:x@localhost:5432/archon"),
        redis_url=SecretStr("redis://localhost:6379/0"),
        metrics_token=SecretStr("scrape-secret-token-123"),
    )
    app = create_app(
        settings=cfg,
        redis_client=_FakeRedis(),  # type: ignore[arg-type]
    )

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="https://api.archon.test"
    ) as client:
        # 1. Verify hardened HTTP security headers on /healthz
        hz = await client.get("/healthz")
        assert hz.status_code == 200
        assert hz.headers["X-Content-Type-Options"] == "nosniff"
        assert hz.headers["X-Frame-Options"] == "DENY"
        assert "max-age=" in hz.headers["Strict-Transport-Security"]
        assert "frame-ancestors 'none'" in hz.headers["Content-Security-Policy"]
        assert hz.headers["Cross-Origin-Opener-Policy"] == "same-origin"
        assert "camera=()" in hz.headers["Permissions-Policy"]
        assert "X-Request-ID" in hz.headers

        # 2. Production OpenAPI docs must remain disabled
        assert (await client.get("/docs")).status_code == 404
        assert (await client.get("/openapi.json")).status_code == 404

        # 3. Protected /metrics rejects missing/wrong token (401) and accepts valid Bearer token (200)
        unauth = await client.get("/metrics")
        assert unauth.status_code == 401
        wrong = await client.get("/metrics", headers={"Authorization": "Bearer wrong"})
        assert wrong.status_code == 401

        ok = await client.get("/metrics", headers={"Authorization": "Bearer scrape-secret-token-123"})
        assert ok.status_code == 200
        assert "text/plain" in ok.headers["content-type"]
        body = ok.text
        assert "archon_process_uptime_seconds" in body
        assert 'archon_http_requests_total{method="GET",path="/healthz",status="200"} 1' in body
        assert "archon_http_request_duration_ms_bucket" in body
        # Never leak secrets into metrics exposition
        assert "scrape-secret-token-123" not in body
