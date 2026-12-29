"""FastAPI application factory for the ARCHON AI modular monolith."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncEngine

from archon_api import __version__
from archon_api.core.auth import AuthProvider, build_auth_provider
from archon_api.core.config import Environment, Settings, get_settings
from archon_api.core.db.engine import create_runtime_engine, create_session_factory
from archon_api.core.errors import register_exception_handlers
from archon_api.core.logging import configure_logging
from archon_api.core.middleware import RequestContextMiddleware
from archon_api.core.observability import MetricsRegistry, init_observability
from archon_api.core.rate_limit import RateLimiter
from archon_api.core.redis import create_redis_client
from archon_api.modules.ai.api import router as ai_router
from archon_api.modules.billing.api import router as billing_router
from archon_api.modules.construction.api import router as construction_router
from archon_api.modules.design.api import router as design_router
from archon_api.modules.health.api import router as health_router
from archon_api.modules.identity.api import router as identity_router
from archon_api.modules.identity.demo_auth import router as demo_auth_router
from archon_api.modules.projects.api import router as projects_router
from archon_api.modules.tenancy.api import router as tenancy_router
from archon_api.modules.workflows.api import router as workflows_router

logger = logging.getLogger(__name__)


def create_app(
    *,
    settings: Settings | None = None,
    db_engine: AsyncEngine | None = None,
    redis_client: Redis | None = None,
    auth_provider: AuthProvider | None = None,
) -> FastAPI:
    """Build and configure the FastAPI application instance.

    Optional ``db_engine``, ``redis_client``, and ``auth_provider`` parameters support
    clean dependency injection in integration/unit tests without monkeypatching globals.
    """
    cfg = settings or get_settings()
    configure_logging(
        level=cfg.log_level,
        log_format=cfg.log_format,
        service=cfg.service_name,
        environment=cfg.environment.value,
    )

    owns_engine = db_engine is None
    owns_redis = redis_client is None
    owns_auth = auth_provider is None

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine = db_engine or create_runtime_engine(cfg)
        redis_conn = redis_client or create_redis_client(cfg)
        auth = auth_provider if auth_provider is not None else build_auth_provider(cfg)

        app.state.settings = cfg
        app.state.db_engine = engine
        app.state.session_factory = create_session_factory(engine)
        app.state.redis_client = redis_conn
        app.state.auth_provider = auth
        app.state.rate_limiter = RateLimiter()
        app.state.observability_status = init_observability(cfg)

        logger.info(
            "api_startup",
            extra={
                "version": __version__,
                "environment": cfg.environment.value,
                "auth_provider": cfg.auth_provider,
                "auth_configured": auth is not None,
            },
        )
        try:
            yield
        finally:
            logger.info("api_shutdown")
            if owns_auth and auth is not None:
                await auth.close()
            if owns_redis:
                await redis_conn.aclose()
            if owns_engine:
                await engine.dispose()

    app = FastAPI(
        title="ARCHON AI API",
        version=__version__,
        debug=cfg.debug,
        lifespan=lifespan,
        docs_url="/docs" if cfg.environment.value != "production" else None,
        redoc_url="/redoc" if cfg.environment.value != "production" else None,
        openapi_url="/openapi.json" if cfg.environment.value != "production" else None,
    )

    # Set settings & metrics eagerly so non-lifespan access always finds them.
    app.state.settings = cfg
    app.state.metrics = MetricsRegistry()

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "Idempotency-Key", "If-Match", "X-Request-ID"],
        expose_headers=["X-Request-ID", "ETag"],
    )
    app.add_middleware(
        RequestContextMiddleware,
        max_request_body_bytes=cfg.max_request_body_bytes,
        hsts_max_age_seconds=cfg.hsts_max_age_seconds,
    )

    register_exception_handlers(app)

    # Routers
    app.include_router(health_router)
    if cfg.environment in (Environment.DEVELOPMENT, Environment.TEST) and cfg.demo_auth_enabled:
        app.include_router(demo_auth_router)
    app.include_router(identity_router)
    app.include_router(tenancy_router)
    app.include_router(projects_router)
    app.include_router(design_router)
    app.include_router(ai_router)
    app.include_router(construction_router)
    app.include_router(workflows_router)
    app.include_router(billing_router)

    return app
