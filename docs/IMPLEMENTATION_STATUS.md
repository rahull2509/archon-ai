# ARCHON AI — Implementation Status

> Last verified: 2026-12-16

## Current Phase
**Phase 0 — Repository and Architecture Audit** (complete locally; ready to enter **Phase 1 — Foundation** once open decisions D-010 are confirmed and Docker/CI verification runs).

## Completed Tasks
- [x] **Repository & Environment Audit** ([`docs/PHASE_0_AUDIT.md`](PHASE_0_AUDIT.md)): confirmed greenfield workspace, audited Node 22.18, pnpm 10.32, Python 3.12.2, uv 0.12.0, Git 2.51, Docker CLI (daemon offline), and Windows Application Control constraints.
- [x] **Documentation Foundation (16 required docs + audit & risk register)**:
  - [`docs/PRD.md`](PRD.md), [`docs/ARCHITECTURE.md`](ARCHITECTURE.md), [`docs/SYSTEM_DESIGN.md`](SYSTEM_DESIGN.md)
  - [`docs/BUILDING_MODEL.md`](BUILDING_MODEL.md), [`docs/GEOMETRY_ENGINE.md`](GEOMETRY_ENGINE.md)
  - [`docs/DATABASE_SCHEMA.md`](DATABASE_SCHEMA.md), [`docs/API_SPECIFICATION.md`](API_SPECIFICATION.md)
  - [`docs/AI_AGENT_DESIGN.md`](AI_AGENT_DESIGN.md), [`docs/AI_EVALUATION.md`](AI_EVALUATION.md)
  - [`docs/UI_UX_SPECIFICATION.md`](UI_UX_SPECIFICATION.md), [`docs/SECURITY.md`](SECURITY.md)
  - [`docs/TESTING_STRATEGY.md`](TESTING_STRATEGY.md), [`docs/DEPLOYMENT.md`](DEPLOYMENT.md)
  - [`docs/ROADMAP.md`](ROADMAP.md), [`docs/DECISION_LOG.md`](DECISION_LOG.md), [`docs/RISK_REGISTER.md`](RISK_REGISTER.md), [`docs/IMPLEMENTATION_STATUS.md`](IMPLEMENTATION_STATUS.md)
- [x] **Monorepo & Python Workspace Setup**: [`pyproject.toml`](../pyproject.toml), [`uv.lock`](../uv.lock), [`.gitignore`](../.gitignore), [`.gitattributes`](../.gitattributes), [`.editorconfig`](../.editorconfig), [`.env.example`](../.env.example), [`README.md`](../README.md).
- [x] **Canonical Building Model v1.0.0 (`packages/cbm`, `archon-cbm`)**:
  - Typed entity IDs (`<kind>_<ULID>`), integer-mm primitives (`Point2D`, `Polygon2D`, `Polyline2D`, `Size3D`), all v1 entities (`Site`, `Plot`, `Building`, `Level`, `WallJoint`, `Wall`, `WallAssembly`, `Door`, `Window`, `Staircase`, `Column`, `Beam`, `Slab`, `Roof`, `Room`, `FurnitureItem`, `Material`, `Dimension`, 6 `Constraint` variants).
  - Deterministic cross-entity integrity validator (`validate_integrity`) covering references, levels, wall-graph preconditions, 1-D opening bounds/overlaps, assembly thickness, stairs, dimensions, and constraints.
  - Pure ChangeSet engine (`apply_changeset`, `invert_changeset`, `diff_models`, `make_changeset`) with optimistic revision & before-state checks.
  - Byte-stable canonical JSON serialization (`to_canonical_json`, `from_json`, `content_hash`).
  - Exported JSON Schemas (`packages/cbm/schema/building-model-1.0.0.schema.json`, `changeset-1.0.0.schema.json`) with CLI drift check.
- [x] **Local Infrastructure & CI Definitions**:
  - [`infra/docker/docker-compose.yml`](../infra/docker/docker-compose.yml) (PostGIS 16-3.4, Redis 7.4) + [`infra/docker/postgres/init/01-roles-and-extensions.sh`](../infra/docker/postgres/init/01-roles-and-extensions.sh) (`archon_migrator` vs `archon_app` with `NOBYPASSRLS`).
  - [`.github/workflows/ci.yml`](../.github/workflows/ci.yml) (ruff lint/format, strict mypy, pytest ≥ 90% coverage, CBM JSON Schema drift check, compose config validation).

## In-Progress Tasks
- None (Phase 0 deliverables completed; awaiting user approval to begin Phase 1 or push/verify CI).

## Pending Tasks
- **Phase 0 external verification (blocked on environment)**:
  - Verify `docker compose up -d` and Postgres role bootstrap once Docker Desktop/daemon is running.
  - Verify GitHub Actions CI run on push/PR to `origin`.
- **Open product/architecture decisions needed before Phase 6 / Phase 9**:
  - **D-010 (Accepted 2026-12-16)**: Clerk behind an OIDC/JWKS provider abstraction.
  - **D-011**: Payment provider (Stripe / Razorpay / both) — needed for Phase 9.
  - **D-012**: Launch jurisdiction for advisory rule packs and regional price books — needed for Phases 6–7.
- **Phase 1 — Foundation** (Tasks 1.1–1.11 in [`docs/ROADMAP.md`](ROADMAP.md)): FastAPI modular monolith, SQLAlchemy/Alembic + RLS + tenant-isolation test suite, OIDC auth + RBAC, orgs/projects, CBM relational persistence & revisions, Celery + outbox worker, Next.js `apps/web`, `packages/cbm-ts`, `packages/ui`, Docker & CI integration.
- **Phases 2–10**: Geometry core, 2D editor, 3D engine, AI architect, advanced intelligence, construction engine, professional workflows, commercial SaaS, production readiness.

## Tests Executed
| Check | Command | Result |
|---|---|---|
| Unit tests & coverage | `uv run --offline python -m pytest -q -p no:cacheprovider --cov=archon_cbm --cov-fail-under=90` | **87 passed**, **96.06%** line coverage (990 stmts, 39 missed) |
| Linting | `uv run --offline python -m ruff check .` | **All checks passed** |
| Formatting | `uv run --offline python -m ruff format --check .` | **15 files already formatted** |
| Strict type checking | pure-Python `mypy 1.15.0` against root `pyproject.toml` (see D-015) | **Success: no issues found in 9 source files** |
| JSON Schema drift | `uv run --offline python -m archon_cbm.schema_export --out packages/cbm/schema --check` | **Exit 0** (in sync) |
| Lockfile consistency | `uv lock --check --offline` | **Resolved 21 packages** (in sync) |
| Docker Compose validation | `docker compose -f infra/docker/docker-compose.yml config --quiet` | **Not verified** (`docker compose` plugin / daemon unavailable on host) |

## Tests Passed
- **87 / 87** automated pytest tests passing (`test_ids.py`, `test_primitives.py`, `test_model_and_integrity.py`, `test_entities_extended.py`, `test_changes_and_serialization.py`).
- Static analysis: Ruff lint, Ruff format, strict Mypy, JSON Schema drift check all passing.

## Known Bugs
- None in implemented code (`archon_cbm`).

## Technical Debt & Environment Constraints
1. **WDAC local friction (D-015)**: Windows Application Control on the audit workstation blocks mypyc-compiled `mypy` DLLs and `pytest.exe` shim. Workaround is `python -m pytest` and a pure-Python `mypy` venv; Linux CI is unaffected.
2. **Unverified Docker Compose**: `infra/docker/docker-compose.yml` and `01-roles-and-extensions.sh` are written and reviewed but have not been booted locally because the Docker daemon and `docker compose` CLI plugin are not active on this host.
3. **`schema_export.py` test coverage (82%)**: The CLI write branch and stale-exit branch are not covered by unit tests (the `--check` happy path is covered). Minor; can add a `tmp_path` test in Phase 1.
4. **Uncommitted working tree changes**: Documentation files (`README.md`, `docs/*`, `packages/cbm/README.md`) and test/typing refinements (`packages/cbm/src/archon_cbm/model.py`, `validation.py`, `test_entities_extended.py`, `pyproject.toml`) are staged nowhere and uncommitted per rule §10.14 (commit only when requested).

## Next Recommended Tasks
1. **Confirm D-010** (Identity provider choice) and optionally start Docker Desktop so `docker compose` + Postgres RLS tests can run locally.
2. **Begin Phase 1 — Foundation** in vertical slices:
   - Task 1.1–1.3: Scaffold `apps/api` (FastAPI + settings + problem+json + `/healthz`/`/readyz`), SQLAlchemy 2 async + Alembic, core schemas (`identity`, `tenancy`, `project`, `platform`, `audit`) with RLS `FORCE` and the automated tenant-isolation test suite.
   - Task 1.6 & 1.9: CBM relational persistence + revision engine in `apps/api`, and `packages/cbm-ts` (generated TypeScript types + Zod + TS ChangeSet engine with golden parity fixtures).
   - Task 1.8 & 1.10: `apps/web` (Next.js strict + Tailwind + shadcn/ui + TanStack Query + Zustand) and `packages/ui`.
