# ARCHON AI

**AI-Native Drag-and-Drop Home Builder, 2D/3D Architectural Studio & Construction Intelligence Platform**

ARCHON AI enables homeowners, interior designers, architects, engineers, and builders to go from an empty plot to a complete 2D/3D home design, engineering analysis, Bill of Quantities (BOQ), construction schedule, and CAD/BIM exports — all backed by **one authoritative Canonical Building Model (CBM)** and deterministic computational geometry.

> **Status:** Core Platform **Phases 0–10 Complete** + **Home Builder UX Transformation (Milestone 1 Complete)** — see [`docs/IMPLEMENTATION_STATUS.md`](docs/IMPLEMENTATION_STATUS.md) and [`docs/HOME_BUILDER_UX_PLAN.md`](docs/HOME_BUILDER_UX_PLAN.md).

---

## Key Capabilities

| Domain | What's Built |
|---|---|
| **Home Builder Studio (Simple & Pro Modes)** | Beginner-friendly **Simple Mode** (default) with 12 visual drag-and-drop categories (16 room templates, walls, 8 doors, 8 windows, furniture, kitchen, bathroom, lighting, ceiling fans & electrical, decor, stairs, outdoor), live snapped ghost previews, plain-English validation tips, and `ft / in ↔ m` units. One-click toggle to **Pro Mode** unlocks precision CAD tools, layers, raw millimeter inputs, and engineering drawers. |
| **Canonical Building Model (CBM v1)** | Single source of truth in integer millimeters (`packages/cbm` + `packages/cbm-ts`), atomic `ChangeSet` mutations, content-hashed immutable revision history, exact undo/redo, and optimistic concurrency (`409 REVISION_CONFLICT`). |
| **Deterministic Geometry Kernel** | Pure-Python + Shapely geometry engine (`packages/geometry`) with mitred wall solids, half-edge room extraction, STRtree spatial indexing, opening bounds & collision validation, and shared-wall deduplication. |
| **Real-Time 2D & 3D Engine** | Konva 2D interactive floor-plan canvas + Three.js / React Three Fiber 3D building viewer (`packages/engine-3d`) with incremental mesh caching, PBR materials, solar arc lighting, Orbit & Walkthrough cameras, and **2D / 3D / Split** synchronization. |
| **Multi-Agent AI Architect** | `ARCHON_ORCHESTRATOR` with 10 specialized agents, 19 typed RBAC-checked audited tools, Google Gemini / OpenAI / deterministic routing, OR-Tools CP-SAT floor-plan solver, candidate comparison, and mandatory human approval before any model write. |
| **Engineering & Performance Intelligence** | Daylight factor, natural ventilation, envelope energy estimation, advisory building-code checks (`advisory_only=True`), What-If simulator, local-search envelope optimizer, Project Design Memory, and SVG plan import. |
| **Construction Engine** | Material catalog, 6 regional + custom org price books, Quantity Takeoff (QTO) & BOQ generation, CSV export, Budget Value Engineering, and Critical Path Method (CPM) Gantt scheduling (`packages/construction`). |
| **Professional Collaboration & Interop** | Entity-pinned comment threads, RBAC design approvals, revision visual diff, Document Vault, Contractor RFQs & site progress, plus **DXF**, **IFC4** (export & import), **SVG**, **PNG**, and **A3 PDF** drawing sheets (`packages/interop`). |
| **Enterprise Multi-Tenant SaaS & Production Readiness** | Clerk OIDC/JWKS auth (+ dev-only signed Demo Auth), 8-role RBAC, **42** PostgreSQL `FORCE ROW LEVEL SECURITY` tables, subscriptions/usage metering/HMAC-verified Stripe webhooks, notifications, Prometheus `/metrics`, OpenTelemetry/Sentry hooks, hardened CSP/HSTS headers, k6 load tests, PostgreSQL DR scripts, Dockerfiles, and 3-AZ AWS Terraform blueprint. |

---

## Project Flow

### 1. End-to-End User Journey

```mermaid
flowchart LR
    A["1. Sign In & Workspace<br/>(Clerk OIDC or Dev Demo Auth)"] --> B["2. Create Project & Plot<br/>(Plot Dimensions & Setbacks)"]
    B --> C{"3. Design Mode"}
    C -->|"Drag & Drop"| D["Simple Home Builder<br/>Rooms, Walls, Doors, Windows,<br/>Furniture, Lights & Fans"]
    C -->|"Natural Language"| E["AI Architect Copilot<br/>Gemini / CP-SAT Solver<br/>3 Candidate Layouts"]
    C -->|"Precision CAD"| F["Pro CAD Mode<br/>Layers, Ortho, OSnap,<br/>Exact mm Drafting"]
    E -->|"Human Approval"| G["Canonical Building Model<br/>(Atomic Revision & Undo/Redo)"]
    D --> G
    F --> G
    G --> H["4. Live 2D & 3D Sync<br/>Konva 2D + Three.js 3D<br/>Walkthrough & Sun Study"]
    H --> I["5. Engineering & Cost<br/>Daylight, Ventilation, Energy,<br/>BOQ, Regional Cost & CPM Schedule"]
    I --> J["6. Collaborate & Export<br/>Comments, Approvals,<br/>PNG, SVG, PDF, DXF & IFC4"]
```

### 2. Authoritative 2D / 3D Mutation & Tenant-Isolation Flow

Every edit in 2D, 3D, or AI flows through one deterministic pipeline — neither the frontend nor an LLM ever mutates raw database geometry directly.

```mermaid
sequenceDiagram
    actor User
    participant Web as Next.js Studio (Konva 2D + R3F 3D)
    participant API as FastAPI Modular Monolith
    participant Geom as archon_geometry + CBM Kernel
    participant DB as PostgreSQL + PostGIS (FORCE RLS)

    User->>Web: Drag Room / Place Door / Move Wall / Add Light
    Web->>Web: Render live snapped ghost preview (resolveCatalogDrop)
    Web->>API: POST /v1/orgs/{org}/projects/{proj}/models/{id}/commands
    API->>API: Verify JWT + RBAC Permission (design.edit)
    API->>DB: BEGIN + SET LOCAL app.org_id = org_id
    API->>Geom: Plan typed command -> Validate L4 Geometry -> Build ChangeSet
    alt Geometry Invalid or Stale Revision
        Geom-->>Web: 422 Friendly Validation Error / 409 Conflict
    else Valid ChangeSet
        API->>DB: Append Revision + ChangeSet + Update Spatial Projections + Audit Event
        DB-->>API: COMMIT (New Revision + Content Hash)
        API-->>Web: Updated CBM Document + Derived Room Areas + Validation Report
        Web->>Web: Hydrate Zustand Store -> Sync 2D Canvas & Incremental 3D Meshes
    end
```

### 3. Multi-Agent AI Architect Flow

```mermaid
flowchart TD
    P["User Prompt<br/>e.g. '3 bedroom modern home with study'"] --> O["ARCHON_ORCHESTRATOR"]
    O --> R["ModelRouter<br/>Gemini (ARCHON_GEMINI_API_KEY) / OpenAI / Deterministic Fallback"]
    R --> REQ["Requirements & Site Agents<br/>Extract Brief + Plot Setbacks"]
    REQ --> SOLVE["OR-Tools CP-SAT Layout Solver<br/>Deterministic Non-Overlapping Room Packing"]
    SOLVE --> TOOLS["Typed Audited Tool Registry (19 Tools)<br/>Geometry Validation + Cost + Advisory Review"]
    TOOLS --> PROP["Persisted Candidate Proposals (DB)<br/>Side-by-Side Comparison Metrics"]
    PROP -->|"Explicit User Click: Approve"| COMMIT["Transactional CBM Revision<br/>(Full Undo/Redo Supported)"]
```

---

## Monorepo Architecture

```text
archon-ai/
├── apps/
│   ├── api/                      # FastAPI modular monolith, SQLAlchemy 2 async, Alembic (0001–0008)
│   │   ├── alembic/versions/     # 8 reversible migrations + 42 FORCE RLS tenant-isolated tables
│   │   └── src/archon_api/
│   │       ├── core/             # Config, Auth (Clerk/OIDC/Dev Demo), DB Tenancy, Middleware, Metrics
│   │       └── modules/          # identity, tenancy, projects, design, ai, construction, workflows, billing, audit, health
│   └── web/                      # Next.js 15 App Router, React 19, Tailwind, Konva 2D, R3F 3D
│       └── src/
│           ├── app/              # Landing, Sign-In, Dashboard, Onboarding, Studio, Settings, Admin
│           ├── components/studio/# HomeBuilderLeftPanel, HomeBuilderRightPanel, CadCanvas, Viewport3D, Copilot, BOQ, Workflows
│           └── lib/              # studio-store, home-builder-catalog, friendly-messages, auth, api
├── packages/
│   ├── cbm/                      # Python Canonical Building Model v1 + JSON Schema generator
│   ├── cbm-ts/                   # TypeScript CBM types, snapping, viewport culling, SVG export
│   ├── geometry/                 # Deterministic computational geometry kernel (Shapely + STRtree)
│   ├── engine-3d/                # Parametric Three.js mesh builders & incremental 3D scene cache
│   ├── ai/                       # ARCHON_ORCHESTRATOR, 10 agents, 19 tools, Gemini/OpenAI/Deterministic router, CP-SAT solver
│   ├── construction/             # Material DB, regional price books, QTO/BOQ, VE & CPM scheduler
│   ├── interop/                  # DXF, IFC4 export/import, A3 PDF drawing sheets, visual revision diff
│   ├── api-client/               # Typed REST client for apps/web
│   └── ui/                       # Shared design system components & tokens
├── infra/
│   ├── docker/                   # docker-compose.yml, non-root Dockerfile.api & Dockerfile.web
│   ├── loadtest/                 # k6 smoke & authenticated studio/BOQ load suite
│   ├── scripts/                  # pg_backup.sh & pg_restore_verify.sh (DR + RLS verification)
│   └── terraform/                # 3-AZ AWS VPC, Multi-AZ RDS, Redis, S3 KMS, ECS Fargate, HTTPS ALB
└── docs/                         # 18 architecture, schema, UX, API, security, runbook & status docs
```

---

## Quick Start

### Prerequisites
* **Python 3.12+** with [`uv`](https://docs.astral.sh/uv/)
* **Node.js 22+** with **`pnpm 10+`**
* **PostgreSQL 16+ with PostGIS** (either local Docker, native PostgreSQL, or cloud PostgreSQL such as **Neon**)

### Option A — Run Locally Without Docker (Fastest with Neon / Native Postgres)

1. **Install dependencies:**
   ```powershell
   uv sync --all-groups
   pnpm install
   ```

2. **Configure backend `.env`** (copy from [`.env.example`](.env.example); never commit `.env`):
   ```env
   ARCHON_ENVIRONMENT=development
   ARCHON_LOG_FORMAT=text
   ARCHON_DATABASE_URL=postgresql+asyncpg://archon_app:<APP_PASSWORD>@<HOST>/<DB>?ssl=require
   ARCHON_MIGRATOR_DATABASE_URL=postgresql+asyncpg://archon_migrator:<MIGRATOR_PASSWORD>@<HOST>/<DB>?ssl=require
   ARCHON_REDIS_URL=redis://127.0.0.1:6379/0
   ARCHON_REDIS_SOCKET_TIMEOUT_S=0.1

   # Optional: Google Gemini API key for AI Architect LLM routing
   ARCHON_GEMINI_API_KEY=your_gemini_api_key
   ARCHON_GEMINI_MODEL=gemini-2.5-flash

   # Dev-only Demo Credentials Auth (when Clerk is disabled; strictly forbidden in staging/prod)
   ARCHON_AUTH_PROVIDER=demo
   ARCHON_DEMO_AUTH_ENABLED=true
   ARCHON_DEMO_JWT_SECRET=<random-32-char-secret>
   ARCHON_DEMO_EMAIL=architect@archon.demo
   ARCHON_DEMO_PASSWORD=ArchonDemo!2026
   ```

3. **Configure frontend `apps/web/.env.local`** (gitignored):
   ```env
   NEXT_PUBLIC_API_URL=http://127.0.0.1:8000
   NEXT_PUBLIC_DEMO_AUTH_ENABLED=true
   # Or set NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY & CLERK_SECRET_KEY to enable Clerk OIDC
   ```

4. **Apply database migrations (`0001`–`0008`):**
   ```powershell
   # Ensure extensions (postgis, pgcrypto, citext, btree_gist) & roles (archon_migrator, archon_app) exist
   uv run python -m alembic -c apps/api/alembic.ini upgrade head
   ```

5. **Start Backend & Frontend:**
   ```powershell
   # Terminal 1 — FastAPI Backend (http://127.0.0.1:8000 | Docs: /docs | Metrics: /metrics)
   uv run python -m uvicorn archon_api.main:app --host 127.0.0.1 --port 8000

   # Terminal 2 — Next.js Frontend (http://localhost:3000 | Demo Sign-In: /sign-in)
   pnpm --filter @archon/web dev
   ```

### Option B — Run Infrastructure with Docker Compose

```powershell
Copy-Item .env.example .env   # Fill POSTGRES / REDIS / ROLE passwords
docker compose --env-file .env -f infra/docker/docker-compose.yml up -d
uv run python -m alembic -c apps/api/alembic.ini upgrade head
pnpm --filter @archon/web dev
```

---

## Testing & Verification

```powershell
# Python lint, formatting & strict typing
uv run python -m ruff check .
uv run python -m ruff format --check .

# Python automated test suites (CBM, Geometry, AI, Construction, Interop, API Unit)
uv run python -m pytest packages/cbm/tests packages/geometry/tests packages/construction/tests packages/interop/tests apps/api/tests/unit -q

# Live PostgreSQL + PostGIS + 42-table FORCE RLS integration suite (requires live DB URLs)
uv run python -m pytest apps/api/tests/integration -q

# TypeScript strict typecheck, Vitest suites & Next.js production build
pnpm run typecheck
pnpm run test
pnpm run build
```

---

## Engineering & Safety Principles

1. **One Canonical Model**: 2D Konva and 3D Three.js are projections of a single millimeter-exact `BuildingModel`; never independent sources of truth.
2. **Deterministic Geometry Authority**: LLMs never compute coordinates, areas, or legal compliance — all spatial math runs through `archon_geometry` and validated typed `ChangeSet`s.
3. **Human-in-the-Loop AI**: AI proposals are persisted separately and committed only after explicit user approval, with full undo/redo.
4. **Advisory Boundaries**: Daylight, ventilation, energy, code checks, cost estimates, and electrical placement tips are explicitly labeled **advisory planning aids** and never replace licensed structural, electrical, or architectural review.
5. **Defense-in-Depth Multi-Tenancy**: Every tenant table enforces PostgreSQL `ENABLE + FORCE ROW LEVEL SECURITY` with `SET LOCAL app.org_id` under the least-privilege `archon_app` (`NOBYPASSRLS`) role.

---

## Documentation Index

| Document | Contents |
|---|---|
| [`docs/PRD.md`](docs/PRD.md) | Product vision, target personas & functional scope |
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | Modular monolith boundaries, sync & scaling strategy |
| [`docs/BUILDING_MODEL.md`](docs/BUILDING_MODEL.md) | Canonical Building Model (CBM v1) contract & invariants |
| [`docs/GEOMETRY_ENGINE.md`](docs/GEOMETRY_ENGINE.md) | Computational geometry kernel specification & benchmarks |
| [`docs/DATABASE_SCHEMA.md`](docs/DATABASE_SCHEMA.md) | Schemas, composite FKs, PostGIS & FORCE RLS design |
| [`docs/AI_AGENT_DESIGN.md`](docs/AI_AGENT_DESIGN.md) | `ARCHON_ORCHESTRATOR`, 10 agents & 19-tool registry |
| [`docs/HOME_BUILDER_UX_PLAN.md`](docs/HOME_BUILDER_UX_PLAN.md) | Simple Mode UX audit & 7-milestone Home Builder roadmap |
| [`docs/API_SPECIFICATION.md`](docs/API_SPECIFICATION.md) | REST endpoints, pagination, errors, headers & `/metrics` |
| [`docs/SECURITY.md`](docs/SECURITY.md) | Auth, 8-role RBAC matrix, RLS, CSP/HSTS & secrets handling |
| [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md) & [`docs/RUNBOOKS.md`](docs/RUNBOOKS.md) | Docker, AWS Terraform blueprint, backups & 7 operational runbooks |
| [`docs/PILOT_READINESS_CHECKLIST.md`](docs/PILOT_READINESS_CHECKLIST.md) | Pre-launch pilot checklist & SLO targets |
| [`docs/IMPLEMENTATION_STATUS.md`](docs/IMPLEMENTATION_STATUS.md) | Verified phase status & test execution log |
