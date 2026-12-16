from __future__ import annotations

import httpx
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from sqlalchemy.exc import IntegrityError, OperationalError, ProgrammingError

from archon_api.app import create_app
from archon_api.core.config import Settings
from archon_api.core.errors import (
    PROBLEM_CONTENT_TYPE,
    ConflictError,
    TenantContextRequiredError,
)


class _DummyPayload(BaseModel):
    count: int


def _app_with_error_routes(test_settings: Settings) -> FastAPI:
    app = create_app(settings=test_settings)

    @app.get("/test/conflict")
    async def _conflict() -> None:
        raise ConflictError("Already exists.", code="DUPLICATE_SLUG")

    @app.get("/test/tenant-missing")
    async def _tenant_missing() -> None:
        raise TenantContextRequiredError("Org context missing.")

    @app.post("/test/validate")
    async def _validate(payload: _DummyPayload) -> dict[str, int]:
        return {"count": payload.count}

    @app.get("/test/http-404")
    async def _http_404() -> None:
        raise HTTPException(status_code=404, detail="Item missing")

    @app.get("/test/db-integrity")
    async def _db_integrity() -> None:
        raise IntegrityError("INSERT ...", {}, Exception("duplicate key value"))

    @app.get("/test/db-down")
    async def _db_down() -> None:
        raise OperationalError("SELECT 1", {}, Exception("connection refused"))

    @app.get("/test/rls-denied")
    async def _rls_denied() -> None:
        orig = Exception("new row violates row-level security policy")
        orig.sqlstate = "42501"  # type: ignore[attr-defined]
        raise ProgrammingError("INSERT ...", {}, orig)

    @app.get("/test/boom")
    async def _boom() -> None:
        raise RuntimeError("sensitive internal stack detail")

    return app


async def test_archon_and_db_errors_return_rfc9457_problem_json(test_settings: Settings) -> None:
    app = _app_with_error_routes(test_settings)
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        r_conflict = await client.get("/test/conflict", headers={"X-Request-ID": "req-12345678"})
        assert r_conflict.status_code == 409
        assert r_conflict.headers["content-type"].startswith(PROBLEM_CONTENT_TYPE)
        assert r_conflict.headers["X-Request-ID"] == "req-12345678"
        body = r_conflict.json()
        assert body["code"] == "DUPLICATE_SLUG"
        assert body["request_id"] == "req-12345678"
        assert body["type"] == "https://errors.archon.ai/duplicate-slug"

        r_tenant = await client.get("/test/tenant-missing")
        assert r_tenant.status_code == 403
        assert r_tenant.json()["code"] == "TENANT_CONTEXT_REQUIRED"

        r_val = await client.post("/test/validate", json={"count": "not-an-int"})
        assert r_val.status_code == 422
        assert r_val.json()["code"] == "REQUEST_VALIDATION_ERROR"
        assert len(r_val.json()["issues"]) == 1

        r_404 = await client.get("/test/http-404")
        assert r_404.status_code == 404
        assert r_404.json()["code"] == "HTTP_404"

        r_int = await client.get("/test/db-integrity")
        assert r_int.status_code == 409
        assert r_int.json()["code"] == "DATABASE_CONFLICT"
        assert "duplicate key" not in r_int.text

        r_down = await client.get("/test/db-down")
        assert r_down.status_code == 503
        assert r_down.headers["Retry-After"] == "5"
        assert r_down.json()["code"] == "DATABASE_UNAVAILABLE"

        r_rls = await client.get("/test/rls-denied")
        assert r_rls.status_code == 403
        assert r_rls.json()["code"] == "ACCESS_DENIED"

        r_boom = await client.get("/test/boom")
        assert r_boom.status_code == 500
        assert r_boom.json()["code"] == "INTERNAL_ERROR"
        assert "sensitive internal stack detail" not in r_boom.text


async def test_middleware_rejects_oversized_and_malformed_content_length(test_settings: Settings) -> None:
    small_cfg = test_settings.model_copy(update={"max_request_body_bytes": 1024})
    app = _app_with_error_routes(small_cfg)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        r_big = await client.post(
            "/test/validate",
            content=b"x" * 2048,
            headers={"content-type": "application/json"},
        )
        assert r_big.status_code == 413
        assert r_big.json()["code"] == "PAYLOAD_TOO_LARGE"

        r_bad_req_id = await client.get("/healthz", headers={"X-Request-ID": "bad id!!"})
        assert r_bad_req_id.status_code == 200
        assert r_bad_req_id.headers["X-Request-ID"] != "bad id!!"
