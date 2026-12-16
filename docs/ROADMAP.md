# ARCHON AI — Roadmap

> Dependency-aware phase plan. A phase starts only when its predecessors' quality gates pass (TESTING_STRATEGY.md §4). Estimates assume a 4–6 engineer founding team and are indicative.

```mermaid
flowchart LR
  P0["P0 Audit & architecture ✅"] --> P1["P1 Foundation"]
  P1 --> P2["P2 Geometry core"]
  P2 --> P3["P3 2D editor"]
  P2 --> P4["P4 3D engine"]
  P3 --> P5["P5 AI architect"]
  P4 --> P5
  P5 --> P6["P6 Advanced intelligence"]
  P2 --> P7["P7 Construction engine"]
  P3 --> P8["P8 Professional workflows"]
  P1 --> P9["P9 Commercial SaaS"]
  P6 & P7 & P8 & P9 --> P10["P10 Production readiness"]
```

## Phase 0 — Repository & architecture audit ✅ (this deliverable)
**Acceptance criteria**
- [x] Repository and environment audited (PHASE_0_AUDIT.md).
- [x] All 16 required docs + risk register + decision log created.
- [x] CBM v1 specified **and** implemented as an executable contract (`packages/cbm`) with JSON Schema export.
- [x] CBM quality gates: ruff, ruff format, mypy strict, pytest ≥ 90% coverage, schema drift check — passing locally.
- [x] Local infra definition (PostGIS + Redis, least-privilege roles) and CI workflow.
- [ ] CI run on GitHub Actions verified on push/PR to `origin`.
- [ ] `docker compose up` verified (Docker daemon not running on the audit machine).

## Phase 1 — Foundation (≈ 4–5 weeks)
| # | Task | Depends on | Acceptance criteria |
|---|---|---|---|
| 1.1 | Python workspace: `apps/api` (FastAPI app factory, settings, logging, problem+json errors, `/healthz`, `/readyz`) | P0 | tests for health/ready incl. dependency failure → 503 |
| 1.2 | DB layer: SQLAlchemy 2 async, Alembic, unit-of-work with `SET LOCAL app.org_id` | 1.1 | migration up/down on fresh PostGIS in CI |
| 1.3 | Schemas `identity`, `tenancy`, `project`, `platform`, `audit` + RLS + composite FKs | 1.2 | **tenant-isolation suite passes** for every table |
| 1.4 | AuthN (OIDC JWT verification, decision D-010) + `Principal`; RBAC `require_permission` | 1.3 | unit + integration tests for each role/permission matrix row |
| 1.5 | Orgs, memberships, invitations; projects CRUD (+ audit events) | 1.4 | API tests; audit rows asserted |
| 1.6 | `design.models` + CBM persistence (entity tables for v1 collections), `revision.*`, command endpoint for `set_site`/`set_plot`/`create_level` + undo/redo | 1.3, CBM | round-trip: CBM → DB → CBM content hash equal; concurrency 409 test |
| 1.7 | Jobs + outbox relay + Celery worker skeleton with one real job (snapshot writer) | 1.2 | job status/failure exposed; outbox at-least-once test |
| 1.8 | `apps/web`: Next.js + TS strict + Tailwind + shadcn/ui + TanStack Query + Zustand; auth flow; dashboard (orgs, projects) wired to API | 1.5 | Playwright smoke: sign in → create project → see it listed |
| 1.9 | `packages/cbm-ts`: generated TS types + Zod from JSON Schema; TS change engine (apply/invert) with shared golden fixtures | CBM | parity tests vs Python fixtures |
| 1.10 | `packages/ui` tokens + base components; light/dark themes | 1.8 | visual snapshot baseline |
| 1.11 | Docker Compose for api/worker/web; CI jobs for web (lint, typecheck, test, build) and integration tests | all | green CI on PR |

**Gate**: all of the above + OpenAPI drift check + security scans in CI + docs updated.

## Phase 2 — Geometry core (≈ 4 weeks)
Kernel package `archon_geometry`: plot analysis & buildable envelope; wall graph (half-edge), junctions, auto-split; wall solids & mitres; room face extraction; opening placement; L4 validation; areas/perimeters/min-width; `plan_*` command planners (create/move/split/merge walls, add openings, create rooms). **Gate**: Hypothesis invariant suite (GEOMETRY_ENGINE.md §4) + 95% coverage + performance: derive 2,000-element level < 200 ms.

## Phase 3 — 2D editor (≈ 5–6 weeks)
Konva canvas, layers, grid, snapping engine, tools (select, wall, room, door, window, dimension, measure), selection/box select, properties panel, validation panel, undo/redo, autosave (command stream), keyboard shortcuts, WebSocket sync. **Gate**: Playwright scenario suite; 60 fps budget on benchmark plan; no button without a wired command.

## Phase 4 — 3D engine (≈ 4–5 weeks, parallel with P3 after P2)
R3F scene from CBM: wall extrusion with openings, slabs, ceilings, roofs (flat/shed/gable/hip), stairs from parameters, materials, lighting, furniture catalog (glTF), multi-level visibility, orbit/walk cameras, incremental updates, 2D/3D selection sync. **Gate**: mesh-builder unit tests (vertex counts/bounds), visual regression, incremental update < 100 ms.

## Phase 5 — AI architect (≈ 6–8 weeks)
Provider abstraction + router; tool registry; Requirements Agent; CP-SAT layout generator; Geometry conversion; validation & repair loop; Design Review; proposals + approval UI; copilot chat with context. **Gate**: AI_EVALUATION E1–E5 suites passing thresholds; zero invalid commits.

## Phase 6 — Advanced intelligence
Layout optimization (local search on CP-SAT), daylight (sky-view/window-to-floor + simplified daylight factor), ventilation (opening ratios, cross-ventilation paths), design memory, multimodal plan extraction (image/PDF → manual-mode rooms/walls with confidence + human confirmation), what-if branches, advisory rule packs (first jurisdiction).

## Phase 7 — Construction engine
QTO from kernel, BOQ, material database, regional price books (versioned), estimates with assumptions & ranges, budget optimization suggestions, schedule generation (CPM).

## Phase 8 — Professional workflows
Comments pinned to entities, approvals, version compare (visual diff), PDF sheets, DXF export, IFC4 export/import (IfcOpenShell), document management, contractor portal.

## Phase 9 — Commercial SaaS
Plans & entitlements, usage metering (AI runs, exports, seats), payment integration + webhooks, admin panel, notifications, enterprise controls (SSO/SAML, SCIM, audit export, data residency).

## Phase 10 — Production readiness
Performance tuning, load tests (k6), security audit + pentest, coverage targets, observability dashboards & alerts, backup/restore drills, runbooks, pilot release with 3–5 design partners.
