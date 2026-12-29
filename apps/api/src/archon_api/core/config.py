"""Application configuration via pydantic-settings.

All secrets come from environment variables (or AWS Secrets Manager in deployed
environments). No default passwords or API keys are hardcoded.
"""

from __future__ import annotations

from enum import StrEnum
from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Environment(StrEnum):
    DEVELOPMENT = "development"
    TEST = "test"
    STAGING = "staging"
    PRODUCTION = "production"


class Settings(BaseSettings):
    """Runtime settings for the ARCHON API service."""

    model_config = SettingsConfigDict(
        env_prefix="ARCHON_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # --- Service identity
    service_name: str = "archon-api"
    environment: Environment = Environment.DEVELOPMENT
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    log_format: Literal["json", "text"] = "json"
    debug: bool = False

    # --- HTTP & CORS
    api_prefix: str = "/v1"
    cors_origins: list[str] = Field(
        default_factory=lambda: ["http://localhost:3000", "http://127.0.0.1:3000"]
    )
    max_request_body_bytes: int = Field(default=10 * 1024 * 1024, ge=1024)

    # --- Database (runtime role: archon_app — MUST NOT be superuser or bypassrls)
    database_url: SecretStr = Field(
        description="Async SQLAlchemy URL for the least-privilege runtime role (archon_app)."
    )
    migrator_database_url: SecretStr | None = Field(
        default=None,
        description="Async SQLAlchemy URL for Alembic migrations (archon_migrator). Unused at runtime.",
    )
    db_pool_size: int = Field(default=10, ge=1, le=200)
    db_max_overflow: int = Field(default=20, ge=0, le=200)
    db_pool_timeout_s: float = Field(default=10.0, gt=0.0, le=120.0)
    db_connect_timeout_s: float = Field(default=5.0, gt=0.0, le=60.0)
    db_command_timeout_s: float = Field(default=30.0, gt=0.0, le=300.0)
    db_echo: bool = False

    # --- Redis
    redis_url: SecretStr = Field(description="Redis URL (broker/cache/readiness).")
    redis_socket_timeout_s: float = Field(default=2.0, gt=0.0, le=30.0)
    readiness_check_timeout_s: float = Field(default=2.0, gt=0.0, le=15.0)

    # --- Identity provider (Decision D-010: Clerk via provider-agnostic OIDC/JWKS)
    auth_provider: Literal["clerk", "oidc", "demo"] = "clerk"
    oidc_issuer: str | None = Field(
        default=None,
        description="Expected OIDC token issuer URL (e.g. Clerk Frontend API URL).",
    )
    oidc_jwks_url: str | None = Field(
        default=None,
        description="JWKS endpoint URL; defaults to '<oidc_issuer>/.well-known/jwks.json'.",
    )
    oidc_audience: str | None = Field(
        default=None,
        description="Optional expected JWT 'aud' claim.",
    )
    clerk_authorized_parties: list[str] = Field(
        default_factory=list,
        description="Optional Clerk 'azp' allow-list (frontend origins).",
    )
    oidc_jwks_cache_ttl_s: int = Field(default=300, ge=30, le=3600)
    oidc_http_timeout_s: float = Field(default=5.0, gt=0.0, le=30.0)

    # --- Local development demo auth (STRICTLY forbidden in staging/production)
    demo_auth_enabled: bool = Field(
        default=False,
        description="Enable local dev-only demo credential sign-in when Clerk is disabled.",
    )
    demo_jwt_secret: SecretStr | None = Field(
        default=None,
        description="HS256 signing secret for local development demo tokens.",
    )
    demo_email: str = Field(default="architect@archon.demo")
    demo_password: SecretStr | None = Field(default=None)
    demo_full_name: str = Field(default="Demo Principal Architect")

    # --- Commercial SaaS billing (Stripe-compatible, optional in local dev; fail-closed if unset)
    stripe_api_key: SecretStr | None = Field(
        default=None,
        description="Optional Stripe secret API key injected from secrets manager.",
    )
    stripe_webhook_secret: SecretStr | None = Field(
        default=None,
        description="Webhook signing secret (whsec_...) for HMAC-SHA256 verification.",
    )

    # --- AI LLM Providers (optional; falls back cleanly to deterministic rule + CP-SAT solver)
    gemini_api_key: SecretStr | None = Field(
        default=None,
        description="Google Gemini API key (ARCHON_GEMINI_API_KEY) for LLM routing.",
    )
    gemini_model: str = Field(
        default="gemini-2.5-flash",
        description="Google Gemini model name used by AI Architect agents.",
    )
    openai_api_key: SecretStr | None = Field(
        default=None,
        description="Optional OpenAI-compatible API key (ARCHON_OPENAI_API_KEY).",
    )
    openai_model: str = Field(default="gpt-4o-mini")

    # --- Phase 10: Observability & Production Security
    metrics_enabled: bool = True
    metrics_token: SecretStr | None = Field(
        default=None,
        description="Optional Bearer token required to scrape /metrics in staging/production.",
    )
    otel_exporter_otlp_endpoint: str | None = Field(
        default=None,
        description="Optional OpenTelemetry OTLP collector endpoint.",
    )
    sentry_dsn: SecretStr | None = Field(
        default=None,
        description="Optional Sentry DSN injected via AWS Secrets Manager.",
    )
    sentry_traces_sample_rate: float = Field(default=0.1, ge=0.0, le=1.0)
    hsts_max_age_seconds: int = Field(default=63072000, ge=0)

    @field_validator("database_url", "migrator_database_url", mode="after")
    @classmethod
    def _validate_asyncpg_scheme(cls, value: SecretStr | None) -> SecretStr | None:
        if value is None:
            return None
        raw = value.get_secret_value()
        if not raw.startswith("postgresql+asyncpg://"):
            raise ValueError("Database URL must use the 'postgresql+asyncpg://' driver scheme")
        return value

    @field_validator("redis_url", mode="after")
    @classmethod
    def _validate_redis_scheme(cls, value: SecretStr) -> SecretStr:
        raw = value.get_secret_value()
        if not raw.startswith(("redis://", "rediss://")):
            raise ValueError("Redis URL must start with 'redis://' or 'rediss://'")
        return value

    @model_validator(mode="after")
    def _forbid_demo_auth_outside_dev(self) -> Settings:
        if (self.demo_auth_enabled or self.auth_provider == "demo") and self.environment in (
            Environment.STAGING,
            Environment.PRODUCTION,
        ):
            raise ValueError("Demo authentication is forbidden in staging and production environments.")
        return self

    @property
    def effective_jwks_url(self) -> str | None:
        if self.oidc_jwks_url:
            return self.oidc_jwks_url
        if self.oidc_issuer:
            return f"{self.oidc_issuer.rstrip('/')}/.well-known/jwks.json"
        return None


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Cached process-level settings loader."""
    return Settings()
