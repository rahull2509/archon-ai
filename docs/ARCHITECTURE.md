# ARCHON AI — Architecture

> Status: **Target architecture** (Phase 0). Implemented parts are marked ✅; everything else is planned. See IMPLEMENTATION_STATUS.md for verified state.

## 1. Architectural style

**Modular monolith + independent workers**, one repository (DECISION_LOG D-001, D-002).

* One FastAPI application (`apps/api`) composed of domain modules with explicit public interfaces. Modules communicate via in-process service interfaces and domain events through a **transactional outbox**, never via each other's tables.
* Celery workers (`apps/api` codebase, separate process/entrypoint) run long or heavy jobs: layout generation, optimization, analyses, exports, AI runs.
* One Next.js application (`apps/web`) for marketing site, dashboard and studio.
* Pure, framework-free libraries (`packages/*`) hold the domain core: CBM ✅, geometry kernel, rule engine, cost engine. They have no I/O and are unit-testable in isolation.

Services are extracted only when a module has a distinct scaling profile or team ownership that justifies it. First candidates (not before Phase 10): geometry/optimization workers on compute-optimized nodes, export/rendering service.

## 2. System context

```mermaid
flowchart TB
  user["Users: homeowners, architects,\nengineers, contractors"] --> web["apps/web\nNext.js (marketing, dashboard, studio)"]
  web -->|HTTPS JSON / WebSocket| api["apps/api\nFastAPI modular monolith"]
  api --> pg[("PostgreSQL 16 + PostGIS\nRLS tenant isolation")]
  api --> redis[("Redis\nbroker, cache, rate limits, pub/sub")]
  api --> s3[("S3\nsnapshots, uploads, exports")]
  api -->|enqueue| worker["Celery workers\ngeometry, optimization, AI, exports"]
  worker --> pg
  worker --> s3
  worker --> llm["LLM providers\n(provider-agnostic gateway)"]
  api --> idp["Identity provider\n(OIDC)"]
  api --> billing["Payment provider\n(Stripe / Razorpay)"]
  api & worker --> otel["OpenTelemetry → traces/metrics/logs\nSentry → errors"]
```

## 3. Layering inside the backend

```text
HTTP / WS routers  (FastAPI; auth, request schemas, error mapping)
        │
Application services  (use cases; transactions; permission checks; audit; outbox)
        │
Domain core  (packages/: archon_cbm ✅, archon_geometry, archon_rules, archon_cost) – pure, deterministic
        │
Infrastructure adapters  (SQLAlchemy repositories, S3, Redis, LLM gateway, payment, email)
```

Dependency rule: arrows point downward only. Domain core never imports infrastructure. AI agents sit at the application-service layer and act **only** through the tool registry, which wraps application services.

## 4. Backend module boundaries (`apps/api/src/archon_api/modules/`)

| Module | Owns (tables / schema) | Public interface (examples) | Depends on |
|---|---|---|---|
| `identity` | `identity.*` | `get_current_principal`, sessions, API keys | — |
| `tenancy` | `tenancy.*` (orgs, memberships, roles) | `require_permission(principal, perm, resource)` | identity |
| `billing` | `billing.*` | `check_entitlement`, `record_usage` | tenancy |
| `projects` | `project.*` (projects, sites, plots, buildings) | `create_project`, `get_project` | tenancy |
| `design` | `design.*` (CBM entity tables) | `load_model(model_id, revision?)`, `execute_command` | projects, geometry, revisions |
| `geometry` | none (stateless; wraps `archon_geometry`) | `derive(model)`, `validate(model)`, `area(room)` | — |
| `revisions` | `revision.*` | `commit_changeset`, `undo`, `redo`, `snapshot`, `branch` | design |
| `ai` | `ai.*` | `start_run`, tool registry, provider gateway | design, geometry, compliance, construction |
| `compliance` | `compliance.*` | `evaluate(model, ruleset)` — advisory | geometry |
| `analysis` | `analysis.*` | daylight, ventilation, energy jobs | geometry |
| `construction` | `construction.*` | BOQ, cost estimate, schedule | geometry |
| `collaboration` | `collab.*` | comments, approvals, presence | design, tenancy |
| `documents` | `document.*` | uploads, exports (PDF/DXF/IFC) | design |
| `notifications` | `notify.*` | in-app/email notifications | tenancy |
| `audit` | `audit.*` | `record(event)` (append-only) | — |
| `platform` | `platform.*` (outbox, jobs, idempotency) | `enqueue`, `job_status` | — |

Enforcement: an import-linter contract (Phase 1) forbids importing another module's `repository`/`models` internals; only `modules/<x>/api.py` (public interface) is importable.

## 5. Core flows

### 5.1 Design edit (2D/3D)
Client builds a typed command → optimistic local apply (TS change engine) → `POST /v1/models/{id}/commands` → server authorizes, plans ChangeSet with the geometry kernel, applies (pure), validates, persists revision + outbox + audit in one transaction → broadcasts ChangeSet over WebSocket → clients reconcile (ack or rollback). See BUILDING_MODEL.md §8.

### 5.2 AI layout generation
User brief → `ai` module starts an **AI run** (job) → orchestrator: Requirements Agent normalises a typed `DesignBrief` → Site Analysis (deterministic) → Architect Agent proposes a program/adjacency graph → **Optimization (OR-Tools CP-SAT) generates candidate layouts deterministically** → Geometry Agent converts to CBM via kernel → validation + repair loop → Design Review Agent explains trade-offs → candidates stored as **proposal branches** → human picks/approves → merged as a ChangeSet into main. The LLM never computes coordinates that are accepted without kernel validation.

### 5.3 Estimation
Revision → kernel quantity take-off (deterministic) → BOQ lines mapped to a regional price book version → estimate with currency, date, price-book version, assumptions and confidence range. Estimates are reproducible from `(revision, price_book_version, rules_version)`.

## 6. Frontend architecture (`apps/web`) — Phase 1/3

* **Next.js App Router**, TypeScript strict. Route groups: `(marketing)` light theme static/ISR; `(app)` dashboard; `/studio/[projectId]/[modelId]` editor (client-heavy, dark theme default).
* **State**: TanStack Query = server state (projects, revisions, jobs). Zustand = editor state, split into slices: `model` (client CBM replica + pending ops), `selection`, `tool`, `viewport`, `ui`. Selectors keep re-renders scoped.
* **Packages**: `packages/cbm-ts` (generated types + Zod + TS change engine mirroring `apply/invert`), `packages/geometry-ts` (non-authoritative interactive geometry: snapping, hit-testing, preview mitres, mesh building), `packages/ui` (design tokens + shadcn/ui components).
* **2D editor**: Konva (react-konva) with layered stages: grid, plot, slabs, walls, openings, rooms, dimensions, annotations, selection/handles, tool preview. Spatial index (RBush) for hit-testing. Tools are finite-state machines emitting commands.
* **3D engine**: React Three Fiber + Drei. Mesh builders are pure functions `(entity, context) → BufferGeometry`, memoised per entity id + revision; only entities touched by a ChangeSet are rebuilt (incremental). Instanced meshes for furniture/repeated items.
* **Parity**: TS geometry used for display must match the Python kernel on shared golden fixtures (`fixtures/geometry/*.json`), enforced in CI.

## 7. Cross-cutting concerns

| Concern | Approach |
|---|---|
| Tenancy | `org_id` on every tenant table + PostgreSQL RLS (FORCE) + composite FKs; request-scoped `SET LOCAL app.org_id` |
| AuthZ | RBAC (org roles) + project-level grants; single `require_permission` entry point; AI tools carry the invoking user's principal |
| Audit | append-only `audit.events` written in the same transaction as the change |
| Async jobs | `platform.jobs` row per job (status, progress, error code/message, attempts) + Celery; exposed via `GET /v1/jobs/{id}` and WS |
| Events | transactional outbox → relay → Redis pub/sub / Celery; at-least-once with idempotent consumers |
| Idempotency | `Idempotency-Key` header on mutating endpoints; stored 24 h |
| Observability | OpenTelemetry traces (FastAPI, SQLAlchemy, Celery, httpx, LLM spans), structured JSON logs with trace ids, Sentry |
| External calls | httpx with explicit timeouts, retries with jitter for idempotent calls, circuit breakers on LLM/payment |
| Config & secrets | pydantic-settings; secrets from AWS Secrets Manager; nothing in repo |

## 8. Monorepo structure

Directories are created only when they contain real code (✅ = exists now).

```text
/
├── apps/
│   ├── api/                      FastAPI modular monolith + Celery worker entrypoints (Phase 1)
│   │   ├── src/archon_api/
│   │   │   ├── core/             settings, logging, db/session (RLS), security, errors, telemetry
│   │   │   ├── modules/<module>/ api.py (public interface) · router.py · schemas.py · service.py · repository.py · models.py
│   │   │   ├── ai/               orchestrator, agents, tool registry, provider gateway (Phase 5)
│   │   │   └── worker/           celery app, task routing
│   │   ├── alembic/              migrations (run as archon_migrator)
│   │   └── tests/                unit · integration (testcontainers) · tenancy
│   └── web/                      Next.js app (Phase 1)
│       └── src/app/(marketing) · (app) · studio/[projectId]/[modelId]
├── packages/
│   ├── cbm/ ✅                   archon_cbm — Canonical Building Model (Python, authoritative)
│   │   ├── src/archon_cbm/ ✅    ids · primitives · entities · model · validation · changes · serialization · schema_export
│   │   ├── schema/ ✅            generated JSON Schemas (CI drift-checked)
│   │   └── tests/ ✅
│   ├── geometry/                 archon_geometry — kernel (Phase 2)
│   ├── rules/                    archon_rules — advisory rule engine (Phase 6)
│   ├── cost/                     archon_cost — QTO/BOQ/estimation (Phase 7)
│   ├── cbm-ts/                   generated TS types + Zod + TS change engine (Phase 1)
│   ├── geometry-ts/              display geometry, snapping, mesh builders (Phase 3–4)
│   ├── api-client/               generated OpenAPI client (Phase 1)
│   └── ui/                       design tokens + components (Phase 1)
├── fixtures/                     shared golden fixtures (Py ↔ TS parity) (Phase 1)
├── evals/                        AI evaluation datasets + harness (Phase 5)
├── infra/
│   ├── docker/ ✅                docker-compose (PostGIS, Redis) + postgres init
│   └── terraform/                AWS IaC (Phase 1/10)
├── docs/ ✅                      architecture & status documents
├── .github/workflows/ ✅         CI
└── pyproject.toml ✅ · uv.lock ✅ · pnpm-workspace.yaml (Phase 1)
```

## 9. Deployment topology (AWS) — see DEPLOYMENT.md
ECS Fargate (api, worker, web or Vercel-equivalent), RDS PostgreSQL + PostGIS (Multi-AZ), ElastiCache Redis, S3 + CloudFront, Secrets Manager, CloudWatch + OTel collector, Terraform IaC.
