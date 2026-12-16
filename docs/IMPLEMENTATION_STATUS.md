# ARCHON AI — Implementation Status

> Last verified: 2026-12-16

## Current Phase
**Phase 1 — Foundation (Tasks 1.1–1.3 implemented locally; live DB/CI verification pending Docker start or GitHub Actions run)**
Phase 0 committed and pushed to `origin/main` (`5e8b0a8`).

## Completed Tasks
### Phase 0 — Repository & Architecture Audit (Committed & Pushed: `5e8b0a8`)
- [x] Repository & environment audit ([`docs/PHASE_0_AUDIT.md`](PHASE_0_AUDIT.md)).
- [x] Full documentation foundation (16 required docs + audit & risk register).
- [x] Canonical Building Model v1.0.0 (`packages/cbm`, `archon-cbm`) + exported JSON Schemas + 87 passing tests (96.06% coverage).
- [x] Decision **D-010** accepted: Clerk for initial authentication behind a provider-agnostic OIDC/JWKS abstraction.

### Phase 1 — Foundation (Tasks 1.1–1.3 Implemented, Locally Verified Where Host Environment Permits)
- [x] **Task 1.1 — FastAPI Application Factory & Modular Backend Skeleton (`apps/api`, `archon-api`)**:
  - `create_app()` factory ([`app.py`](../apps/api/src/archon_api/app.py)), ASGI entrypoint ([`main.py`](../apps/api/src/archon_api/main.py)), `pydantic-settings` config with `SecretStr` and strict URL validation ([`config.py`](../apps/api/src/archon_api/core/config.py)).
  - Structured JSON logging with request/org correlation IDs and recursive secret redaction ([`logging.py`](../apps/api/src/archon_api/core/logging.py)).
  - RFC 9457 (`application/problem+json`) exception hierarchy and SQLAlchemy/HTTP/validation handlers ([`errors.py`](../apps/api/src/archon_api/core/errors.py)).
  - Request correlation, body size limit (`413`), and security headers middleware ([`middleware.py`](../apps/api/src/archon_api/core/middleware.py)).
  - Health endpoints: `GET /healthz` (liveness) and `GET /readyz` (concurrent bounded-timeout PostgreSQL + Redis probes returning `200 ready` or `503 degraded`) ([`modules/health/router.py`](../apps/api/src/archon_api/modules/health/router.py)).
  - Provider-agnostic OIDC/JWKS authentication abstraction (`AuthProvider`, `OIDCAuthProvider`, `ClerkAuthProvider`) verified with real RSA keys ([`auth.py`](../apps/api/src/archon_api/core/auth.py)).
- [x] **Task 1.2 — SQLAlchemy 2 Async Integration, Alembic & Role Separation**:
  - Async SQLAlchemy 2 (`asyncpg`) engine/session factories + connection role inspection ([`core/db/engine.py`](../apps/api/src/archon_api/core/db/engine.py)).
  - Async Alembic environment ([`apps/api/alembic/env.py`](../apps/api/alembic/env.py)) storing version table in `platform.alembic_version`, requiring `ARCHON_MIGRATOR_DATABASE_URL` (`archon_migrator`), while runtime uses least-privilege `archon_app`.
  - Transaction-local tenant context (`TenantContext`, `set_tenant_context`, `tenant_transaction`, FastAPI fail-closed `get_tenant_db_session`) binding `app.org_id` / `app.user_id` via parameterized `set_config(..., true)` ([`core/db/tenancy.py`](../apps/api/src/archon_api/core/db/tenancy.py), [`dependencies.py`](../apps/api/src/archon_api/core/db/dependencies.py)).
- [x] **Task 1.3 — Core PostgreSQL Schemas, Composite FKs & Forced RLS**:
  - ORM models and reversible migration [`20261216_0001_initial_core_schemas_and_rls.py`](../apps/api/alembic/versions/20261216_0001_initial_core_schemas_and_rls.py) covering 5 schemas (`identity`, `tenancy`, `project`, `platform`, `audit`) and 18 tables (including PostGIS `geometry`/`geography` columns + GiST indexes, monthly range-partitioned append-only `audit.events` with immutability trigger, seeded 8-role RBAC catalog, composite `(org_id, ...)` FKs on all `project.*` child tables).
  - `ENABLE ROW LEVEL SECURITY` + `FORCE ROW LEVEL SECURITY` + fail-closed `tenant_isolation` policies via `platform.current_org_id()` (`NULLIF(current_setting('app.org_id', true), '')::uuid`) across all 13 tenant tables.
- [x] **Docker Compose & CI Integration**:
  - Multi-stage non-root [`apps/api/Dockerfile`](../apps/api/Dockerfile).
  - Updated [`infra/docker/docker-compose.yml`](../infra/docker/docker-compose.yml) with `postgres`, `redis`, one-shot `migrate` (`archon_migrator`), and `api` (`archon_app` only) — validated via `docker compose config --quiet`.
  - Updated [`.github/workflows/ci.yml`](../.github/workflows/ci.yml) with `python-unit`, `python-integration` (live PostGIS + Redis services running `01-roles-and-extensions.sh`, Alembic upgrade/downgrade/re-upgrade, and all 10 integration/tenant-isolation tests with `ARCHON_REQUIRE_INTEGRATION=1`), and `infra` jobs.

## In-Progress Tasks
- **Phase 1 Tasks 1.1–1.3 Live DB Gate**: Integration, migration reversibility, and tenant-isolation tests (`apps/api/tests/integration/`, 10 tests) are written and collected cleanly, awaiting execution against live PostGIS + Redis (blocked locally because Docker Desktop daemon is not started; will execute automatically on GitHub Actions CI upon push).

## Pending Tasks
- **Phase 1 remaining tasks** ([`docs/ROADMAP.md`](ROADMAP.md)):
  - Task 1.4: Clerk/OIDC auth FastAPI dependencies + `identity` user provisioning + RBAC `require_permission` matrix.
  - Task 1.5: Orgs, memberships, invitations, and projects CRUD endpoints + transactional audit logging.
  - Task 1.6: `design.*` and `revision.*` migrations + CBM relational persistence + command/undo/redo foundation.
  - Task 1.7: Outbox relay + Celery worker skeleton (`snapshot.write` job).
  - Task 1.8–1.10: `apps/web` (Next.js), `packages/cbm-ts`, `packages/ui`.
  - Task 1.11: Full-stack Compose + web/OpenAPI CI jobs.
- **Open product decisions** (not blocking Phase 1): **D-011** (Stripe/Razorpay, Phase 9), **D-012** (launch jurisdiction, Phases 6–7).
- **Phases 2–10**: Blocked until Phase 1 quality gates pass completely.

## Tests Executed
| Check | Command | Actual Result |
|---|---|---|
| Ruff lint | `uv run --offline python -m ruff check .` | **All checks passed** |
| Ruff format | `uv run --offline python -m ruff format --check .` | **66 files already formatted** |
| Strict type checking | pure-Python `mypy 1.15.0 --python-executable .venv\Scripts\python.exe` (D-015) | **Success: no issues found in 47 source files** |
| Unit tests & coverage (CBM + API) | `uv run --offline python -m pytest -m "not integration" -q -p no:cacheprovider --cov=archon_cbm --cov=archon_api --cov-fail-under=85` | **115 passed** (87 CBM + 28 API), 10 integration deselected, **94.00% total coverage** |
| Alembic upgrade SQL (offline) | `uv run --offline python -m alembic -c apps/api/alembic.ini upgrade head --sql` | **Exit 0** (632 SQL lines, 13 `FORCE ROW LEVEL SECURITY` statements) |
| Alembic downgrade SQL (offline) | `uv run --offline python -m alembic -c apps/api/alembic.ini downgrade 20261216_0001:base --sql` | **Exit 0** (66 SQL lines) |
| CBM JSON Schema drift | `uv run --offline python -m archon_cbm.schema_export --out packages/cbm/schema --check` | **Exit 0** (in sync) |
| Lockfile consistency | `uv lock --check --offline` | **In sync** |
| Docker Compose config | `docker compose -f infra/docker/docker-compose.yml config --quiet` | **Exit 0** (valid) |
| Integration / migration / RLS suite (local) | `uv run --offline python -m pytest -m integration -q -p no:cacheprovider` | **10 collected, 10 skipped** (Docker Desktop daemon offline on host; no local PostgreSQL/Redis) |

## Tests Passed
- **115 / 115** unit tests passing (`packages/cbm/tests`: 87; `apps/api/tests/unit`: 28).
- **0 / 10** live integration tests executed locally (blocked on Docker Desktop daemon; ready to run locally once Docker starts or automatically in GitHub Actions `python-integration` job).

## Known Bugs
- None identified in unit-tested code. Live PostgreSQL execution of migration `20261216_0001` and the 10 integration/RLS tests has not yet been executed against a live PostGIS engine (only offline SQL compilation verified so far).

## Technical Debt & Blockers
1. **Blocker — Live PostgreSQL/PostGIS & Redis execution**: Docker Desktop Linux engine (`//./pipe/dockerDesktopLinuxEngine`) is not running on the workstation. Starting Docker Desktop (or pushing to trigger GitHub Actions `python-integration`) is required to execute the 10 migration, transaction rollback, and FORCE RLS tenant-isolation tests against real PostGIS 16-3.4 and Redis 7.4 before Tasks 1.1–1.3 can be declared closed.
2. **WDAC local friction (D-015)**: Pure-Python `mypy 1.15.0` workaround remains necessary on this Windows host; Linux CI uses standard `uv run mypy`.
3. **Module import-boundary linter**: Planned for Task 1.4/1.5 (`import-linter` contract enforcing `modules.<x>.api` public boundaries).
4. **Uncommitted Phase 1 changes**: Phase 1 Tasks 1.1–1.3 files are currently uncommitted in the working tree (awaiting explicit user request to commit/push and trigger CI).

## Next Recommended Tasks
1. **Verify live PostgreSQL/PostGIS integration & RLS tests**: Start Docker Desktop locally (`docker compose --env-file .env -f infra/docker/docker-compose.yml up -d postgres redis`) OR commit & push Phase 1 Tasks 1.1–1.3 so GitHub Actions `python-integration` executes all 10 live migration + FORCE RLS tenant-isolation tests.
2. Once live migration & tenant-isolation tests pass green, proceed to **Phase 1 Tasks 1.4–1.5** (Clerk/OIDC FastAPI auth dependencies, RBAC `require_permission`, Orgs & Projects CRUD endpoints with transactional audit logging).
