# ARCHON AI — Database Schema

> Status: **Core schemas (`identity`, `tenancy`, `project`, `platform`, `audit`) implemented in Alembic migration `20261216_0001`** (`apps/api/alembic/versions/`). `design.*` and `revision.*` migrations land in Task 1.6. Local PostgreSQL/PostGIS + role bootstrap is in [`infra/docker`](../infra/docker).

## 1. Principles

1. **Normalized relational core.** CBM entities map 1:1 onto typed tables with FKs (DECISION_LOG D-005). JSONB only for bounded, type-specific payloads (constraint parameters, entity `properties`, AI traces), never as the system of record for the whole design.
2. **Tenant isolation in depth**: `org_id NOT NULL` on every tenant-scoped row, **composite FKs including `org_id`**, and **PostgreSQL Row-Level Security with `FORCE`**.
3. **Immutable history**: revisions, changesets, snapshots and audit events are append-only (UPDATE/DELETE revoked from the app role; enforced by trigger as well).
4. **Transactional outbox** for every domain event; no dual writes.
5. Primary keys: `uuid` (UUIDv7 generated in the app, time-ordered for index locality). CBM entities keep their CBM id (`wal_…`) as `entity_id text` unique per model.
6. Timestamps `timestamptz`, money `numeric(18,4)` + ISO currency, lengths `bigint` mm, areas `bigint` mm².

## 2. PostgreSQL schemas (namespaces) vs. requested domains

| Requested domain | PG schema | Key tables |
|---|---|---|
| identity | `identity` | `users`, `user_identities` (OIDC subject), `sessions`, `api_keys` |
| organizations | `tenancy` | `organizations`, `memberships`, `roles`, `role_permissions`, `invitations` |
| billing | `billing` | `plans`, `subscriptions`, `entitlements`, `usage_events`, `usage_aggregates`, `invoices` |
| projects | `project` | `projects`, `project_members` |
| sites / plots | `project` | `sites`, `plots` (PostGIS) |
| buildings | `project` | `buildings` |
| design | `design` | `models` (design options), `levels`, `materials`, `wall_assemblies`, `rooms`, `furniture`, `dimensions`, `constraints` |
| geometry | `design` | `wall_joints`, `walls`, `doors`, `windows`, `staircases`, `columns`, `beams`, `slabs`, `roofs` (geometry columns, local SRID 0) |
| revisions | `revision` | `revisions`, `changesets`, `snapshots`, `branches`, `named_versions` |
| ai | `ai` | `runs`, `run_steps`, `tool_invocations`, `proposals`, `memories`, `eval_results` |
| collaboration | `collab` | `comments`, `comment_threads`, `approvals`, `approval_steps` |
| compliance | `compliance` | `rulesets`, `rules`, `evaluations`, `findings` |
| construction | `construction` | `price_books`, `price_items`, `boq`, `boq_lines`, `estimates`, `vendors`, `purchase_orders`, `schedules`, `tasks`, `progress_updates` |
| documents | `document` | `files`, `exports`, `extractions` |
| audit | `audit` | `events` (partitioned monthly) |
| (platform) | `platform` | `outbox`, `jobs`, `idempotency_keys` |

## 3. Tenancy & RLS

```sql
-- Every tenant-scoped table:
org_id uuid NOT NULL REFERENCES tenancy.organizations(id),
...
ALTER TABLE design.walls ENABLE ROW LEVEL SECURITY;
ALTER TABLE design.walls FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON design.walls
  FOR ALL
  USING (org_id = platform.current_org_id())
  WITH CHECK (org_id = platform.current_org_id());
-- where platform.current_org_id() = NULLIF(current_setting('app.org_id', true), '')::uuid
```

* The API/worker connect as **`archon_app`** (NOSUPERUSER, NOBYPASSRLS, not table owner). Tables are owned by **`archon_migrator`**, used only by Alembic (`platform.alembic_version`). Both roles are created by `infra/docker/postgres/init/01-roles-and-extensions.sh`.
* Each request/job opens a transaction and binds `app.org_id` (and `app.user_id`) locally via parameterized `set_config(..., true)` (identical to `SET LOCAL`, implemented in `archon_api.core.db.tenancy`). If unset or reset to `''`, `platform.current_org_id()` returns `NULL` → policies match nothing (fail closed).
* **Composite FKs** prevent cross-tenant references even for buggy code: e.g. `design.walls (org_id, model_id) REFERENCES design.models (org_id, id)`; every parent has `UNIQUE (org_id, id)`.
* Cross-tenant platform tables (`billing.plans`, global price books, rulesets marked public) have no `org_id` and are read-only to `archon_app`.
* **Tenant-isolation test suite** (required gate for SaaS phases): for every RLS table, insert as org A, assert invisible/unwritable as org B and with no org set.

## 4. Design tables (CBM mapping)

```mermaid
erDiagram
  PROJECT ||--o{ SITE : has
  SITE ||--|| PLOT : has
  PROJECT ||--o{ MODEL : "design options"
  MODEL ||--o{ BUILDING : contains
  BUILDING ||--o{ LEVEL : has
  LEVEL ||--o{ WALL_JOINT : has
  LEVEL ||--o{ WALL : has
  WALL_JOINT ||--o{ WALL : "start/end"
  WALL ||--o{ DOOR : hosts
  WALL ||--o{ WINDOW : hosts
  LEVEL ||--o{ ROOM : has
  LEVEL ||--o{ SLAB : has
  MODEL ||--o{ MATERIAL : defines
  MODEL ||--o{ REVISION : history
  REVISION ||--|| CHANGESET : records
  REVISION ||--o| SNAPSHOT : "every 50 / named"
```

Common columns on every `design.*` entity table:

```sql
id            uuid PRIMARY KEY,
org_id        uuid NOT NULL,
model_id      uuid NOT NULL,
entity_id     text NOT NULL CHECK (entity_id ~ '^[a-z]{3}_[0-9A-HJKMNP-TV-Z]{26}$'),
tags          text[] NOT NULL DEFAULT '{}',
properties    jsonb NOT NULL DEFAULT '{}'::jsonb,
created_rev   integer NOT NULL,
updated_rev   integer NOT NULL,
UNIQUE (model_id, entity_id),
UNIQUE (org_id, id),
FOREIGN KEY (org_id, model_id) REFERENCES design.models (org_id, id) ON DELETE CASCADE
```

Representative type-specific columns:

| Table | Columns | Indexes |
|---|---|---|
| `design.models` | `project_id`, `name`, `schema_version`, `head_revision`, `status (draft/active/archived)`, `origin_kind`, `origin_ref` | `(org_id, project_id)` |
| `design.levels` | `building_id`, `idx smallint`, `elevation_mm bigint`, `height_mm`, `default_wall_height_mm` | `UNIQUE (building_id, idx)` |
| `design.wall_joints` | `level_id`, `x_mm bigint`, `y_mm bigint`, `geom geometry(Point,0)` | `UNIQUE (level_id, x_mm, y_mm)`, GiST(geom) |
| `design.walls` | `level_id`, `start_joint_id`, `end_joint_id`, `kind`, `thickness_mm`, `height_mm NULL`, `base_offset_mm`, `assembly_id NULL`, `is_load_bearing`, `centerline geometry(LineString,0)` | `(org_id, model_id, level_id)`, GiST(centerline), `CHECK (start_joint_id <> end_joint_id)` |
| `design.doors`/`windows` | `wall_id`, `center_offset_mm`, `width_mm`, `height_mm`, `sill_height_mm`, `kind`, … | `(wall_id)` |
| `design.rooms` | `level_id`, `name`, `function`, `boundary_mode`, `anchor geometry(Point,0) NULL`, `boundary geometry(Polygon,0) NULL`, finishes | GiST(boundary), `CHECK` mode/fields |
| `design.constraints` | `kind`, `strength`, `weight`, `source`, `params jsonb` (validated by Pydantic discriminated union), `target_ids text[]` | GIN(target_ids) |

Geometry columns are **projections** of the integer columns (maintained by the repository on write) for spatial queries (hit-testing on server, clash queries, analytics). `SRID 0` = local engineering CRS in mm. Georeferenced data (`project.sites.location geography(Point,4326)`, `project.plots.boundary_geo geography(Polygon,4326)`) enables map search.

**Load path:** `load_model(model_id)` = 1 query per table filtered by `(model_id)` (17 indexed range scans) → assembled into `BuildingModel` → cached in Redis by `(model_id, head_revision, content_hash)`.
**Write path:** ChangeSet ops → `INSERT/UPDATE/DELETE` per entity row + `revision.revisions` + `revision.changesets` + outbox + audit, in **one transaction** with `SELECT … FOR UPDATE` on `design.models` row (serializes writers per model; `head_revision` must equal `base_revision`).

## 5. Revisions

| Table | Columns | Notes |
|---|---|---|
| `revision.revisions` | `id, org_id, model_id, number int, parent_number, branch_id, author_user_id, author_kind (user/ai/system), ai_run_id NULL, command_type, summary, content_hash, created_at` | `UNIQUE (model_id, branch_id, number)` |
| `revision.changesets` | `revision_id PK/FK, ops jsonb, op_count, touched_ids text[]` | GIN(touched_ids) for "history of entity X" |
| `revision.snapshots` | `revision_id, storage (inline/s3), document jsonb NULL, s3_key NULL, content_hash, size_bytes` | inline ≤ 1 MB, else S3 (SSE-KMS) |
| `revision.branches` | `id, model_id, name, base_revision, kind (main/proposal/what_if), status` | AI candidates = proposal branches |
| `revision.named_versions` | `revision_id, label, approved_by, approved_at` | approvals pin a snapshot |

Append-only: `REVOKE UPDATE, DELETE` from `archon_app`; `BEFORE UPDATE OR DELETE` trigger raises.

## 6. AI, jobs, outbox, audit

* `ai.runs (id, org_id, project_id, model_id, user_id, kind, status, plan jsonb, model_routing jsonb, token_usage, cost_usd, started_at, finished_at, error_code, error_message)`
* `ai.tool_invocations (id, run_id, step_id, tool_name, tool_version, args jsonb, result_summary jsonb, status, permission_decision, latency_ms, created_at)` — every tool call, success or failure.
* `ai.proposals (id, run_id, branch_id, changeset_id, score jsonb, explanation, status: pending/accepted/rejected)`
* `platform.jobs (id, org_id, kind, status: queued/running/succeeded/failed/cancelled, progress 0–100, attempts, error_code, error_message, result_ref, created_by, timestamps)`
* `platform.outbox (id bigserial, org_id, aggregate_type, aggregate_id, event_type, payload jsonb, created_at, published_at NULL)` + partial index `WHERE published_at IS NULL`. Relay uses `FOR UPDATE SKIP LOCKED`.
* `audit.events (id, org_id, actor_user_id, actor_kind, action, resource_type, resource_id, request_id, ip, user_agent, details jsonb, created_at)` — range-partitioned by month, append-only, retained ≥ 1 year (configurable per plan).

## 7. Indexing strategy (summary)
* Every tenant table: leading `org_id` on composite indexes used by list endpoints, e.g. `(org_id, project_id, updated_at DESC)`.
* All FKs indexed. GiST on every geometry column. GIN on `touched_ids`, `target_ids`, `tags`.
* Partial indexes for hot states (`jobs WHERE status IN ('queued','running')`, unpublished outbox).

## 8. Migrations
* **Alembic** in `apps/api/alembic`, run as `archon_migrator` in a dedicated CI/CD step before deploy. One migration per PR touching models; autogenerate + mandatory manual review.
* Expand → migrate → contract for breaking changes (zero-downtime). RLS policies, grants and triggers are created in migrations (never manually).
* CI: `alembic upgrade head` on a fresh PostGIS container, `alembic downgrade -1` smoke, then the tenant-isolation suite.

## 9. Transactions & consistency
* Unit of work per request/job; `READ COMMITTED` default; per-model writer serialization via row lock on `design.models`.
* Long jobs never hold transactions open; they read a snapshot by revision and commit results as a new ChangeSet against the then-current head (rebase or conflict).

## 10. Backup & recovery
* RDS automated backups (PITR, 35 days) + daily snapshot copied cross-region; S3 versioning + lifecycle for snapshots/exports.
* Targets: **RPO ≤ 5 min, RTO ≤ 1 h** (pilot); quarterly restore drills documented in DEPLOYMENT.md.
* Logical per-tenant export (CBM JSON + documents) for portability and tenant offboarding.
