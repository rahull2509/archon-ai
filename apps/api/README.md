# archon-api — FastAPI Modular Monolith Backend

Backend service for ARCHON AI (Phase 1 Tasks 1.1–1.3 implemented).

## Module Layout
- `src/archon_api/app.py` — FastAPI application factory (`create_app`) with lifespan, CORS, middleware, and RFC 9457 error handlers.
- `src/archon_api/core/` — `config` (`pydantic-settings`), `logging` (JSON + redaction), `errors` (RFC 9457), `middleware` (request ID, body size limit, security headers), `ids` (UUIDv7), `auth` (provider-agnostic OIDC/JWKS + Clerk adapter), `redis`, and `db/` (SQLAlchemy 2 async engine, `TenantContext`, transaction-local `set_config('app.org_id', ..., true)`).
- `src/archon_api/modules/` — `health` (`/healthz`, `/readyz`), `identity`, `tenancy`, `projects`, `platform`, `audit`.
- `alembic/` — Async Alembic environment (`platform.alembic_version`, requires `ARCHON_MIGRATOR_DATABASE_URL`).

## Local Commands
```powershell
# Unit tests (no Docker required)
uv run python -m pytest -m "not integration" --cov=archon_cbm --cov=archon_api

# Offline migration SQL inspection
$env:ARCHON_MIGRATOR_DATABASE_URL = "postgresql+asyncpg://archon_migrator:pw@127.0.0.1:5432/archon"
uv run python -m alembic -c apps/api/alembic.ini upgrade head --sql

# Full stack (requires Docker Desktop)
Copy-Item .env.example .env   # fill in passwords
docker compose --env-file .env -f infra/docker/docker-compose.yml up -d --build
```
