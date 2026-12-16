from __future__ import annotations

import asyncio
from typing import Any
from unittest.mock import AsyncMock

import httpx
import pytest

from archon_api.app import create_app
from archon_api.core.config import Environment, Settings
from archon_api.core.db import engine as db_engine_mod
from archon_api.core.redis import check_redis_ready


class _FakeDBConnection:
    def __init__(self, *, result: int = 1, exc: Exception | None = None, delay_s: float = 0.0) -> None:
        self._result = result
        self._exc = exc
        self._delay_s = delay_s

    async def __aenter__(self) -> _FakeDBConnection:
        return self

    async def __aexit__(self, *_args: object) -> None:
        return None

    async def scalar(self, _stmt: Any) -> int:
        if self._delay_s:
            await asyncio.sleep(self._delay_s)
        if self._exc is not None:
            raise self._exc
        return self._result


class _FakeDBEngine:
    def __init__(self, **kwargs: Any) -> None:
        self._kwargs = kwargs

    def connect(self) -> _FakeDBConnection:
        return _FakeDBConnection(**self._kwargs)

    async def dispose(self) -> None:
        return None


class _FakeRedis:
    def __init__(self, *, pong: Any = True, exc: Exception | None = None, delay_s: float = 0.0) -> None:
        self._pong = pong
        self._exc = exc
        self._delay_s = delay_s

    async def ping(self) -> Any:
        if self._delay_s:
            await asyncio.sleep(self._delay_s)
        if self._exc is not None:
            raise self._exc
        return self._pong

    async def aclose(self) -> None:
        return None


async def test_liveness_returns_200_with_metadata(test_settings: Settings) -> None:
    app = create_app(
        settings=test_settings,
        db_engine=_FakeDBEngine(),  # type: ignore[arg-type]
        redis_client=_FakeRedis(),  # type: ignore[arg-type]
    )
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.get("/healthz")

    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["service"] == "archon-api-test"
    assert "X-Request-ID" in resp.headers
    assert resp.headers["X-Content-Type-Options"] == "nosniff"
    assert resp.headers["X-Frame-Options"] == "DENY"


async def test_readiness_returns_200_when_postgres_and_redis_ok(test_settings: Settings) -> None:
    app = create_app(
        settings=test_settings,
        db_engine=_FakeDBEngine(result=1),  # type: ignore[arg-type]
        redis_client=_FakeRedis(pong=True),  # type: ignore[arg-type]
    )
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.get("/readyz")

    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ready"
    assert body["checks"]["postgres"]["status"] == "ok"
    assert body["checks"]["redis"]["status"] == "ok"


async def test_readiness_returns_503_when_postgres_fails(test_settings: Settings) -> None:
    app = create_app(
        settings=test_settings,
        db_engine=_FakeDBEngine(exc=OSError("secret_dsn_password_leak")),  # type: ignore[arg-type]
        redis_client=_FakeRedis(pong=True),  # type: ignore[arg-type]
    )
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.get("/readyz")

    assert resp.status_code == 503
    assert "secret_dsn_password_leak" not in resp.text
    body = resp.json()
    assert body["status"] == "degraded"
    assert body["checks"]["postgres"]["status"] == "error"
    assert body["checks"]["postgres"]["error"] == "connection_error"
    assert body["checks"]["redis"]["status"] == "ok"


async def test_readiness_returns_503_when_redis_times_out(test_settings: Settings) -> None:
    fast_timeout = test_settings.model_copy(update={"readiness_check_timeout_s": 0.05})
    app = create_app(
        settings=fast_timeout,
        db_engine=_FakeDBEngine(result=1),  # type: ignore[arg-type]
        redis_client=_FakeRedis(delay_s=0.3),  # type: ignore[arg-type]
    )
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.get("/readyz")

    assert resp.status_code == 503
    body = resp.json()
    assert body["status"] == "degraded"
    assert body["checks"]["redis"]["status"] == "error"
    assert body["checks"]["redis"]["error"] == "timeout"


async def test_check_helpers_handle_unexpected_values() -> None:
    fake_db = _FakeDBEngine(result=0)
    ok, _, err = await db_engine_mod.check_db_ready(fake_db, timeout_s=1.0)  # type: ignore[arg-type]
    assert not ok
    assert err == "unexpected_probe_result"

    fake_redis = AsyncMock()
    fake_redis.ping.return_value = "NOPE"
    ok_r, _, err_r = await check_redis_ready(fake_redis, timeout_s=1.0)
    assert not ok_r
    assert err_r == "unexpected_ping_response"


@pytest.mark.parametrize("env", [Environment.PRODUCTION, Environment.DEVELOPMENT])
def test_openapi_disabled_in_production(test_settings: Settings, env: Environment) -> None:
    cfg = test_settings.model_copy(update={"environment": env})
    app = create_app(settings=cfg)
    if env is Environment.PRODUCTION:
        assert app.openapi_url is None
        assert app.docs_url is None
    else:
        assert app.openapi_url == "/openapi.json"
