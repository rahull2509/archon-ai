"""Liveness (/healthz) and readiness (/readyz) HTTP endpoints."""

from __future__ import annotations

import asyncio
import hmac
import logging

from fastapi import APIRouter, Request, Response, status

from archon_api import __version__
from archon_api.core.config import Settings
from archon_api.core.db.engine import check_db_ready
from archon_api.core.errors import NotFoundError, UnauthorizedError
from archon_api.core.observability import MetricsRegistry
from archon_api.core.redis import check_redis_ready
from archon_api.modules.health.schemas import DependencyCheck, HealthResponse, ReadinessResponse

logger = logging.getLogger(__name__)

router = APIRouter(tags=["health"])


@router.get("/healthz", response_model=HealthResponse, status_code=status.HTTP_200_OK)
async def liveness(request: Request) -> HealthResponse:
    """Process liveness probe. Does not touch external dependencies."""
    settings: Settings = request.app.state.settings
    return HealthResponse(status="ok", service=settings.service_name, version=__version__)


@router.get(
    "/readyz",
    response_model=ReadinessResponse,
    responses={
        status.HTTP_200_OK: {"model": ReadinessResponse},
        status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ReadinessResponse},
    },
)
async def readiness(request: Request, response: Response) -> ReadinessResponse:
    """Readiness probe verifying PostgreSQL and Redis connectivity with bounded timeouts."""
    settings: Settings = request.app.state.settings
    timeout_s = settings.readiness_check_timeout_s

    engine = getattr(request.app.state, "db_engine", None)
    redis_client = getattr(request.app.state, "redis_client", None)

    async def _db_check() -> DependencyCheck:
        if engine is None:
            return DependencyCheck(status="error", latency_ms=0.0, error="not_initialized")
        ok, latency_ms, err = await check_db_ready(engine, timeout_s=timeout_s)
        return DependencyCheck(status="ok" if ok else "error", latency_ms=latency_ms, error=err)

    async def _redis_check() -> DependencyCheck:
        if redis_client is None:
            return DependencyCheck(status="error", latency_ms=0.0, error="not_initialized")
        ok, latency_ms, err = await check_redis_ready(redis_client, timeout_s=timeout_s)
        return DependencyCheck(status="ok" if ok else "error", latency_ms=latency_ms, error=err)

    pg_result, redis_result = await asyncio.gather(_db_check(), _redis_check())
    checks = {"postgres": pg_result, "redis": redis_result}
    all_ok = pg_result.status == "ok" and redis_result.status == "ok"

    if not all_ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        logger.warning(
            "readiness_degraded",
            extra={
                "postgres_status": pg_result.status,
                "postgres_error": pg_result.error,
                "redis_status": redis_result.status,
                "redis_error": redis_result.error,
            },
        )

    return ReadinessResponse(
        status="ready" if all_ok else "degraded",
        service=settings.service_name,
        version=__version__,
        checks=checks,
    )


@router.get("/metrics", include_in_schema=False)
async def prometheus_metrics(request: Request) -> Response:
    """Prometheus scrape endpoint (0.0.4 text format), optionally Bearer-token protected."""
    settings: Settings = request.app.state.settings
    if not settings.metrics_enabled:
        raise NotFoundError("Metrics endpoint disabled.", code="METRICS_DISABLED")

    if settings.metrics_token is not None:
        expected = settings.metrics_token.get_secret_value()
        auth_hdr = request.headers.get("Authorization", "")
        token = auth_hdr[7:].strip() if auth_hdr.startswith("Bearer ") else ""
        if not token or not hmac.compare_digest(token, expected):
            raise UnauthorizedError("Invalid or missing metrics scrape token.", code="UNAUTHORIZED")

    metrics: MetricsRegistry = request.app.state.metrics
    return Response(
        content=metrics.render_prometheus(),
        media_type="text/plain; version=0.0.4; charset=utf-8",
    )
