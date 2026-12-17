# ARCHON AI — Implementation Status

> Last verified: 2026-12-17

## Current Phase
**Phase 3 — Professional 2D CAD Editor + Live CBM Command & Revision Persistence implemented & verified locally** (`apps/api/src/archon_api/modules/design`, `packages/cbm-ts`, `apps/web/src/components/studio`, `apps/web/src/app/(app)/studio`).
* Phase 0 committed & pushed: `5e8b0a8` (`origin/main`).
* Phase 1.1–1.3 committed & pushed: `1a2d9d7` (`origin/main`).
* Phase 1.4–1.5 + Phase 2 committed & pushed: `0abe2d6` (`origin/main`).
* Phase 3 implemented and locally verified (uncommitted in working tree; Phase 4 — 3D Engine NOT started pending approval & live CI run).

## Completed Tasks
### Phase 0 (`5e8b0a8`) & Phase 1.1–1.3 (`1a2d9d7`)
- [x] Repository audit, full documentation foundation (16+ docs), `archon-cbm` v1 + JSON Schemas (87 tests, 96.06% cov).
- [x] FastAPI app factory, structured JSON logging with redaction, RFC 9457 errors, `/healthz` & `/readyz`, SQLAlchemy 2 async (`asyncpg`), Alembic (`platform.alembic_version`), role separation (`archon_migrator` vs `archon_app`), 5 core schemas + 18 tables + PostGIS + composite FKs + `FORCE ROW LEVEL SECURITY` on all 13 core tenant tables.

### Phase 1.4–1.5 (`0abe2d6`)
- [x] **Authentication (`modules/identity`)**: Clerk integration behind provider-agnostic `OIDCAuthProvider`/`ClerkAuthProvider`, RS256/ES256/EdDSA JWKS verification with rotation & cache, user provisioning & `(provider, subject)` identity linking, session tracking, `get_current_user` FastAPI dependency, `GET/PATCH /v1/me`, `GET /v1/me/sessions`, proper 401/403/503 errors.
- [x] **Authorization & RBAC (`modules/tenancy/rbac.py`)**: 8-role permission matrix verified against DB seed migrations (`0001` + `0002`), deny-by-default `require_org_permission` & `require_project_permission` dependencies binding verified `TenantContext` (`SET LOCAL app.org_id`).
- [x] **Migration `20261216_0002_phase1_auth_rbac_org_project.py`**: Reversible migration adding `identity.users.default_org_id`, `project.projects.archived_at`/`deleted_at`, granular RBAC permissions, and fail-closed user-scoped discovery RLS policies (Decision D-016).
- [x] **Organization & Project Management (`modules/tenancy`, `modules/projects`)**: Full CRUD, member/invitation lifecycles, archive/restore/safeguarded delete, cursor pagination, search/sort/filter, Redis/local rate limiting, and audit logging.
- [x] **Frontend SaaS Shell (`apps/web`, `packages/api-client`, `packages/ui`)**: pnpm workspace, typed `ArchonApiClient`, Next.js 15 App Router with Clerk auth + fail-closed middleware, dashboard, org/team/project settings, Vitest + Playwright E2E specs.

### Phase 2 — Geometry Kernel (`0abe2d6`)
- [x] **`packages/geometry` (`archon-geometry`)**: Primitives (`Point3D`, `Vec2D/3D`, exact-integer `Segment2D`/`orient2d`/`intersect_segments`, `Ray2D`, `BBox2D`, `Transform2D`), plot analysis & setback envelope (`plot.py`), wall connectivity graph & 6-vertex mitred joint-core solids (`walls.py`), opening footprints/swing clearances/wall spans/junction collisions (`openings.py`), half-edge planar room face extraction & adjacency/door-connectivity graph (`rooms.py`), `STRtree` spatial index & collision detection (`spatial.py`), L4 deterministic geometric validation (`validation.py`), pure CBM ChangeSet mutation planners & measurement APIs (`operations.py`), and `GeometryCache` + `derive_incremental` (`engine.py`).
- [x] **Golden fixture & Benchmarks**: [`fixtures/geometry/two_room_house.golden.json`](../fixtures/geometry/two_room_house.golden.json) + 6-level / 2,160-entity benchmark documented in [`docs/GEOMETRY_ENGINE.md`](GEOMETRY_ENGINE.md) (666.6 ms full derive, 119.1 ms 1-level incremental = 5.60× speedup, 0.188 ms STRtree bbox query).

### Phase 3 — Professional 2D CAD Editor & Live CBM Persistence (Implemented & Verified Locally)
- [x] **Migration `20261217_0003_design_models_and_revisions.py`**: Reversible migration creating `design` (`models`, `levels`, `walls` with PostGIS `LINESTRING` SRID 0, `rooms`) and `revision` (`revisions`, `changesets`, `snapshots`, `named_versions`) schemas, composite `(org_id, ...)` FKs, `FORCE ROW LEVEL SECURITY` on all 8 tables (21 tenant tables total), append-only immutability trigger on `revision.revisions` & `revision.changesets`, and least-privilege `archon_app` grants.
- [x] **Backend CBM Command & Revision API (`apps/api/src/archon_api/modules/design/`)**:
  - 22 deterministic CAD commands (`create/update/delete_level`, `create_wall`, `create_wall_rectangle`, `move_wall`, `move_joint`, `split_wall`, `merge_walls`, `delete_wall`, `update_wall`, `add/update/delete_door`, `add/update/delete_window`, `create/update/delete_room`, `add/delete_dimension`) delegating all geometry computations to `archon_geometry`.
  - Transactional `SELECT ... FOR UPDATE`, `command_id` idempotency, `base_revision` optimistic concurrency (`409 REVISION_CONFLICT`), L3+L4 geometry validation (`422 MODEL_INVALID`), exact `invert_changeset` undo/redo as append-only revisions restoring original `content_hash`, snapshots every 50 revisions & named versions, plus `platform.outbox` & `audit.events`.
- [x] **TypeScript CBM & 2D Geometry Adapter (`packages/cbm-ts`)**: Strictly typed CBM v1 mirror, priority snapping (`joint > wall > grid` + ortho/angle constraints), wall quad rendering geometry, viewport culling (`isWallVisible`), CAD box/crossing marquee selection (`selectWallsInBox`), client `applyChangeSet`/`invertChangeSet`, scaled dimensioned SVG export (`exportLevelToSvg`), and 2,065-wall 60 FPS frame-budget benchmark (`tests/benchmark.test.ts`).
- [x] **2D CAD Studio (`apps/web/src/components/studio/`, `apps/web/src/app/(app)/studio/[projectId]/[modelId]/page.tsx`)**:
  - 6-layer Konva `<Stage>` (`CadCanvas.tsx`) with viewport culling, grid, plot & setbacks, rooms & derived areas, walls & openings (door swing arcs, windows), dimensions, dynamic preview, snap glyphs, marquee selection, draggable wall joint handles, and right-click context menu.
  - Full workspace chrome: `StudioToolbar` (Undo/Redo, Save Named Version, sync/conflict status, snap/ortho/unit controls, Fit, Dark/Light theme, Export PNG / Scaled SVG / Dimensioned PDF print sheet), `StudioLeftPanel` (11 CAD tools, wall defaults, multi-floor manager + Add Floor, layer toggles), `StudioInspector` (contextual Wall/Door/Window/Room/Dimension property editors, 2-wall collinear merge, live L3/L4 validation issues, Phase 5 AI Copilot context dock), and `StudioBottomBar` (world `(X,Y)` coords, snap indicator, numeric length entry, zoom %, expandable revision history).
  - Full keyboard shortcut map (`studio-shortcuts.ts`), `/projects/[projectId]` Design Models launcher, and fail-closed `/studio(.*)` middleware protection.

## In-Progress Tasks
- **Live PostgreSQL/PostGIS & CI Gate**: Waiting on live PostGIS execution of migrations `0001`–`0003` and all 12 integration/migration/RLS/design E2E tests on GitHub Actions (Docker Desktop Linux daemon is offline on this Windows host).

## Pending Tasks
- Commit & push Phase 3 and confirm green GitHub Actions across `python-unit`, `python-integration`, `web`, and `infra`.
- Execute Playwright E2E suite (`apps/web/e2e/auth-and-dashboard.spec.ts`, `apps/web/e2e/studio.spec.ts`) against running Next server with Chromium installed.
- **Phase 4 — 3D Engine (Three.js / React Three Fiber)**: Strictly gated behind Phase 3 approval and green CI.

## Tests Executed
| Suite / Check | Command | Actual Result |
|---|---|---|
| Ruff lint & format | `uv run --offline python -m ruff check .` / `ruff format --check .` | **All checks passed** (108 files formatted) |
| Strict Mypy | pure-Python `mypy 1.15.0 --python-executable .venv\Scripts\python.exe` | **Success: no issues found in 77 source files** (`cbm` + `geometry` + `api` + `test_design_e2e.py`) |
| Python unit suites (CBM + Geometry + API) | `uv run --offline python -m pytest -p no:cacheprovider packages/cbm/tests packages/geometry/tests apps/api/tests/unit -q` | **156 passed** (87 CBM + 18 Geometry + 51 API; 1 non-blocking PyJWT short-key warning in unit test) |
| CBM JSON Schema drift check | `uv run --offline python -m archon_cbm.schema_export --out packages/cbm/schema --check` | **Exit 0** (no schema drift) |
| Alembic upgrade/downgrade SQL | `alembic upgrade head --sql` & `downgrade 20261217_0003:base --sql` | **Exit 0** (1,000 upgrade lines, 178 downgrade lines, **21** `FORCE ROW LEVEL SECURITY` statements) |
| TypeScript strict typecheck | `pnpm run typecheck` (`@archon/cbm-ts`, `@archon/ui`, `@archon/api-client`, `@archon/web`) | **All 4 packages passed** |
| Frontend unit & benchmark tests (Vitest) | `pnpm run test` | **12 passed** (`@archon/cbm-ts`: 4 incl. 2,065-wall 60 FPS culling+snap benchmark in 49 ms total / < 2.5 ms per frame, `@archon/api-client`: 3, `@archon/web`: 5) |
| Next.js production build | `pnpm run build` | **Compiled & built cleanly in 11.7s** (all routes incl. `/studio/[projectId]/[modelId]` at 15 kB / 186 kB First Load JS + Middleware 85.6 kB) |
| Live DB / Auth / RBAC / RLS / Design E2E | `apps/api/tests/integration/` (12 tests incl. `test_tenant_isolation.py` across all 21 RLS tables & `test_design_e2e.py`) | **Skipped locally** (Docker Desktop offline; enforced in CI via `ARCHON_REQUIRE_INTEGRATION=1`) |
| Playwright E2E | `apps/web/e2e/auth-and-dashboard.spec.ts` & `apps/web/e2e/studio.spec.ts` | **Authored; not yet executed locally** (requires Playwright Chromium install + running Next server) |

## Tests Passed
- **168 / 168** locally executable automated tests passing (**87** CBM + **18** Geometry + **51** API + **12** JS/TS).
- **12** live PostGIS integration/migration/RLS/E2E backend tests + **4** Playwright browser tests ready for CI/live execution.

## Known Bugs
- None identified in verified suites.

## Technical Debt & Risks
1. **Live CI / PostGIS verification pending**: Because Docker Desktop is stopped locally and `gh` CLI fails TLS verification on this Windows host, live PostGIS execution of migrations `0001`–`0003` and the 12 integration/RLS tests must be confirmed on GitHub Actions (or after starting Docker Desktop).
2. **Playwright browser execution**: E2E specs are authored for `/dashboard`, `/settings/*`, and `/studio/*` route protection, but Chromium browser runs are not yet wired into GitHub Actions.
3. **Phase 3 real-time WebSocket multi-user broadcast**: Optimistic concurrency (`base_revision` + `409 REVISION_CONFLICT` + stable ULID entity IDs) and `platform.outbox` events are implemented for collaboration readiness; live WebSocket fan-out (`GET /v1/ws`) is deferred to Phase 8 (Collaboration) or an incremental follow-up once Redis pub/sub worker is enabled.
