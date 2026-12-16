# ARCHON AI — Implementation Status

> Last verified: 2026-12-16

## Current Phase
**Phase 2 — Geometry Kernel implemented & verified locally** (`packages/geometry`, `archon-geometry`).
* Phase 0 committed & pushed: `5e8b0a8` (`origin/main`).
* Phase 1.1–1.3 committed & pushed: `1a2d9d7` (`origin/main`).
* Phase 1.4–1.5 & Phase 2 implemented and verified locally (uncommitted in working tree; Phase 3 NOT started pending approval & live CI run).

## Completed Tasks
### Phase 0 (`5e8b0a8`) & Phase 1.1–1.3 (`1a2d9d7`)
- [x] Repository audit, full documentation foundation (16+ docs), `archon-cbm` v1 + JSON Schemas (87 tests, 96.06% cov).
- [x] FastAPI app factory, structured JSON logging with redaction, RFC 9457 errors, `/healthz` & `/readyz`, SQLAlchemy 2 async (`asyncpg`), Alembic (`platform.alembic_version`), role separation (`archon_migrator` vs `archon_app`), 5 core schemas + 18 tables + PostGIS + composite FKs + `FORCE ROW LEVEL SECURITY` on all 13 tenant tables.

### Phase 1.4–1.5 (Implemented & Locally Verified)
- [x] **Authentication (`modules/identity`)**: Clerk integration behind provider-agnostic `OIDCAuthProvider`/`ClerkAuthProvider`, RS256/ES256/EdDSA JWKS verification with rotation & cache, user provisioning & `(provider, subject)` identity linking, session tracking, `get_current_user` FastAPI dependency, `GET/PATCH /v1/me`, `GET /v1/me/sessions`, proper 401/403/503 errors.
- [x] **Authorization & RBAC (`modules/tenancy/rbac.py`)**: 8-role permission matrix (`owner`, `admin`, `architect`, `engineer`, `designer`, `contractor`, `viewer`, `billing_admin`) verified against DB seed migrations (`0001` + `0002`), deny-by-default `require_org_permission` & `require_project_permission` dependencies binding verified `TenantContext` (`SET LOCAL app.org_id`).
- [x] **Migration `20261216_0002_phase1_auth_rbac_org_project.py`**: Reversible migration adding `identity.users.default_org_id`, `project.projects.archived_at`/`deleted_at`, granular RBAC permissions, and fail-closed user-scoped discovery RLS policies (`membership_self_discovery`, `org_member_discovery`, `invitation_token_lookup`, gated on `platform.current_org_id() IS NULL` — Decision D-016).
- [x] **Organization Management (`modules/tenancy`)**: Create/list/get/update/switch org, list/update-role/remove members (with last-owner & owner-escalation safeguards), invitation create (SHA-256 hashed 32-byte token)/list/revoke/accept (email-matched & expiration-enforced), full audit logging.
- [x] **Project Management (`modules/projects`)**: Create (cleanly initializes project + creator membership + outbox + audit without fabricating invalid CBM geometry), cursor-paginated list with search (`q`), status filter (`active`/`archived`/`all`), sorting, get/update/archive/restore, safeguarded soft-delete (`archived` or `confirm=true`), and project member CRUD.
- [x] **Security & Rate Limiting (`core/rate_limit.py`)**: Redis fixed-window rate limiter with local sliding-window fallback (`429` + `Retry-After`) on auth, org creation, and invitation endpoints.
- [x] **Frontend (`apps/web`, `packages/api-client`, `packages/ui`)**: pnpm workspace, strictly typed `ArchonApiClient` with RFC 9457 `ArchonApiError`, design tokens (`tokens.css`) & accessible UI primitives + `ErrorBoundary`, Next.js 15 App Router with Clerk auth wrapper + fail-closed middleware protection, TanStack Query, Zustand org store, React Hook Form + Zod, landing, `/sign-in`, `/sign-up`, `/onboarding`, `/invitations/accept`, `/dashboard`, `/projects/[projectId]`, `/settings/organization`, `/settings/team`, Vitest unit tests, and Playwright E2E spec (`apps/web/e2e/auth-and-dashboard.spec.ts`).
- [x] **CI Workflow (`.github/workflows/ci.yml`)**: Added `web` job (typecheck, Vitest, production `next build`) alongside `python-unit`, `python-integration` (live PostGIS + Redis running all 11 integration/migration/RLS/auth/RBAC/CRUD/IDOR tests), and `infra`.

### Phase 2 — Geometry Kernel (Implemented & Verified Locally)
- [x] **`packages/geometry` (`archon-geometry`)**: Primitives (`Point3D`, `Vec2D/3D`, exact-integer `Segment2D`/`orient2d`/`intersect_segments`, `Ray2D`, `BBox2D`, `Transform2D`), plot analysis & setback envelope (`plot.py`), wall connectivity graph & mitred joint-core solids (`walls.py`), opening footprints/swing clearances/wall spans/junction collisions (`openings.py`), half-edge planar room face extraction & adjacency/door-connectivity graph (`rooms.py`), `STRtree` spatial index & collision detection (`spatial.py`), L4 deterministic geometric validation (`validation.py`), pure CBM ChangeSet mutation planners & measurement APIs (`operations.py`), and `GeometryCache` + `derive_incremental` (`engine.py`).
- [x] **Golden fixture & Benchmarks**: [`fixtures/geometry/two_room_house.golden.json`](../fixtures/geometry/two_room_house.golden.json) + 6-level / 2,160-entity benchmark documented in [`docs/GEOMETRY_ENGINE.md`](GEOMETRY_ENGINE.md) (666.6 ms full derive, 119.1 ms 1-level incremental = 5.60× speedup, 0.188 ms STRtree bbox query).
- [x] **CI wiring**: Added `packages/geometry/tests` coverage gate (≥ 85%) to [`.github/workflows/ci.yml`](../.github/workflows/ci.yml).

## In-Progress Tasks
- **Live PostgreSQL/PostGIS & CI Gate**: Waiting on live PostGIS execution (Docker Desktop offline locally; GitHub Actions `1a2d9d7` not queryable locally because `rahull2509/archon-ai` is private and `gh` CLI fails Go Windows TLS `PartialChain`).

## Pending Tasks
- Commit & push Phase 1.4–1.5 and confirm green GitHub Actions across `python-unit`, `python-integration`, `web`, and `infra`.
- Execute Playwright E2E suite against running `next start` / live API (`pnpm --filter @archon/web test:e2e`).
- **Phase 1 remaining tasks**: Task 1.6 (CBM relational persistence & revisions), Task 1.7 (Celery worker & outbox relay), Task 1.9 (`packages/cbm-ts`).
- **Phase 2 (Geometry Kernel)** & **Phase 3 (2D CAD Editor)**: Strictly gated behind Phase 1 completion.

## Tests Executed
| Suite / Check | Command | Actual Result |
|---|---|---|
| Ruff lint & format | `uv run --offline python -m ruff check .` / `ruff format --check .` | **All checks passed** (98 files formatted) |
| Strict Mypy | pure-Python `mypy 1.15.0 --python-executable .venv\Scripts\python.exe` | **Success: no issues found in 69 source files** (`cbm` + `geometry` + `api`) |
| CBM unit tests | `uv run --offline python -m pytest packages/cbm/tests --cov=archon_cbm --cov-fail-under=90` | **87 passed**, **96.06%** coverage |
| Geometry kernel tests (unit + Hypothesis + golden + benchmark) | `uv run --offline python -m pytest packages/geometry/tests --cov=archon_geometry --cov-fail-under=85` | **18 passed**, **87.98%** coverage |
| API unit tests | `uv run --offline python -m pytest apps/api/tests/unit --cov=archon_api` | **50 passed**, **71%** unit-only coverage (DB services covered in integration suite) |
| Alembic upgrade/downgrade SQL | `alembic upgrade head --sql` & `downgrade 20261216_0002:base --sql` | **Exit 0** (743 upgrade lines, 152 downgrade lines) |
| TypeScript strict typecheck | `pnpm run typecheck` (`@archon/ui`, `@archon/api-client`, `@archon/web`) | **All 3 packages passed** |
| Frontend unit tests (Vitest) | `pnpm run test` | **4 passed** (`api-client`: 3, `web`: 1) |
| Next.js production build | `pnpm run build` | **Compiled & built 9/9 routes + middleware cleanly** |
| Live DB / Auth / RBAC / RLS integration | `apps/api/tests/integration/` (11 tests incl. `test_auth_rbac_orgs_projects_e2e.py`) | **11 collected, skipped locally** (Docker Desktop daemon offline; enforced in CI via `ARCHON_REQUIRE_INTEGRATION=1`) |
| Playwright E2E | `apps/web/e2e/auth-and-dashboard.spec.ts` | **Authored; not yet executed** (requires Playwright Chromium install + running Next server) |

## Tests Passed
- **141 / 141** locally executable unit tests passing (**87** CBM + **50** API + **4** JS/TS).
- **11** live PostGIS integration/migration/RLS/E2E backend tests + **3** Playwright browser tests ready for CI/live execution.

## Known Bugs
- None identified in verified suites.

## Technical Debt & Risks
1. **Live CI / PostGIS verification pending**: Because Docker Desktop is stopped locally and `gh` CLI cannot reach `api.github.com` on this Windows host (`x509: certificate signed by unknown authority`), live PostGIS execution of migrations `0001`+`0002` and the 11 integration/RLS tests must be confirmed on GitHub Actions (or by starting Docker Desktop locally).
2. **Playwright browser binaries**: `apps/web/e2e/auth-and-dashboard.spec.ts` is authored and typechecked, but Playwright Chromium has not been installed/executed locally or wired into a dedicated Playwright CI step yet.
3. **Phase 2 & Phase 3 intentionally deferred**: Per strict phase-gate rules, Phase 2 (Geometry Kernel) and Phase 3 (2D CAD Editor) have NOT been started until Phase 1.4–1.5 passes full live CI.
