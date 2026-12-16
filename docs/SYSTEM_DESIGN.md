# ARCHON AI — System Design

> Detailed runtime design complementing ARCHITECTURE.md. Status: **Design** (Phase 0).

## 1. Request lifecycle (API)
1. TLS terminates at ALB → FastAPI (uvicorn workers, ECS Fargate).
2. Middleware: request id + trace context (OTel) → structured logging → CORS (allow-list) → body size limits → rate limiting (Redis token bucket per user/org/IP).
3. Auth dependency: verify OIDC/JWT access token (JWKS cached, `aud`/`iss`/`exp` checked) or API key (hashed, scoped) → `Principal`.
4. Tenancy dependency: resolve `org_id` from route/header, verify membership → open DB transaction with `SET LOCAL app.org_id`.
5. Permission check: `require_permission(principal, "design.edit", resource)`.
6. Handler → application service → domain core. Errors mapped to RFC 9457 problem+json (`type`, `title`, `status`, `detail`, `code`, `issues[]`, `request_id`).
7. Commit (entity writes + revision + outbox + audit) → response.

## 2. Command engine (design module)
```text
POST /v1/models/{model_id}/commands
{ "command_id": "<ulid>", "type": "split_wall", "base_revision": 41,
  "payload": { "wall_id": "wal_…", "at": {"x": 5000, "y": 0} } }
```
1. Idempotency: `command_id` unique per model → replay returns the original result.
2. Lock model row; compare `head_revision` with `base_revision`.
   * equal → continue; stale → attempt rebase: re-plan the command on head; if the planned ops touch entities modified since `base_revision` → 409 `REVISION_CONFLICT` with ids.
3. Load model (Redis cache by head hash, else DB) → `plan_*` (kernel) → ChangeSet.
4. `apply_changeset` → `validate_integrity` + kernel validation → errors ⇒ 422 with issues.
5. Persist; publish `design.model.changed {model_id, revision, touched_ids}` via outbox → WS fan-out to collaborators and cache invalidation.

Command catalogue (v1): `create_level, update_level, delete_level, create_wall (polyline), move_joint, move_wall, split_wall, merge_walls, delete_wall, set_wall_props, add_door, add_window, update_opening, delete_opening, create_room, update_room, delete_room, add_furniture, update_furniture, delete_furniture, set_site, set_plot, add_dimension, add_constraint, …, undo, redo, apply_changeset (AI proposals, privileged)`.

## 3. Undo/redo semantics
Per-user, per-model stacks stored server-side (`revision.undo_stacks`): undo = apply inverse of *the user's* latest undoable ChangeSet if its entities are unchanged since; otherwise the server rejects with a clear message (no surprise reverts of collaborators' work). Redo stack cleared on new user command.

## 4. Async jobs
* `platform.jobs` row created in the request transaction; Celery task enqueued via outbox relay (ensures job is never enqueued without a committed row).
* Workers: `default`, `geometry`, `ai`, `export` queues; acks late; visibility timeout > max runtime; retries with exponential backoff only for retryable error classes; poison jobs → `failed` with `error_code`.
* Progress updates to job row (throttled) + Redis pub/sub → WS.
* Cancellation: cooperative flag checked between steps.

## 5. Real-time
WebSocket endpoint `/v1/ws` (auth on connect, per-message authorization on subscribe to `model:{id}`, `job:{id}`, `project:{id}`). Messages: `model.changed`, `job.progress`, `presence`, `comment.created`. Backed by Redis pub/sub so any API task can fan out.

## 6. Caching
* Model documents: Redis `cbm:{model_id}:{revision}` (compressed canonical JSON, TTL 1 h) + in-process LRU.
* Derived geometry: `derived:{content_hash}` (kernel output).
* Never cache across tenants without org in the key; all keys prefixed by `org_id`.

## 7. File handling
Uploads via pre-signed S3 PUT (content-type and size constrained), then `POST /v1/files/{id}/complete` → virus scan (ClamAV Lambda/worker) → extraction job. Downloads via short-lived pre-signed GET. Buckets private, SSE-KMS, per-env.

## 8. Failure handling summary
| Failure | Behaviour |
|---|---|
| DB unavailable | 503 with retry-after; readiness probe fails; no partial writes (single tx) |
| Redis unavailable | rate limiting fails open for reads, closed for AI endpoints; jobs cannot enqueue → 503 |
| LLM timeout/error | retried per policy → run step `failed` with code; user sees failure and can retry |
| Worker crash | task re-delivered (acks late); idempotent steps by job id |
| Stale revision | 409 with conflicting ids; client rebases |
