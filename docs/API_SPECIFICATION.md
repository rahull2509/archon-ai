# ARCHON AI — API Specification

> Status: **Design** (Phase 0). The OpenAPI 3.1 document will be generated from FastAPI and committed at `apps/api/openapi.json` with a CI drift check (Phase 1). This file defines conventions and the v1 resource map.

## 1. Conventions
* Base path `/v1`. JSON only. `snake_case` fields. Lengths in **mm** (integers), areas in mm², angles in degrees — units explicit in field names (`width_mm`).
* Auth: `Authorization: Bearer <access token>` (OIDC) or `X-API-Key` (org-scoped, hashed at rest).
* Tenancy: org resolved from the resource; org-scoped collections under `/v1/orgs/{org_id}/…`.
* Errors: RFC 9457 `application/problem+json` with `code` (stable machine code), `issues[]` (validation), `request_id`.
* Pagination: cursor-based `?limit=50&cursor=…` → `{items, next_cursor}`.
* Idempotency: `Idempotency-Key` header on POSTs creating resources; commands use `command_id`.
* Concurrency: commands carry `base_revision`; resources carry `ETag`; updates require `If-Match`.
* Versioning: additive changes within v1; breaking changes → `/v2`; deprecations announced via `Deprecation`/`Sunset` headers.

## 2. Resource map (v1)

| Area | Endpoints | Phase |
|---|---|---|
| Health | `GET /healthz` (liveness), `GET /readyz` (DB+Redis) | 1 ✅ |
| Identity | `GET /v1/me`, `PATCH /v1/me`, `GET /v1/me/sessions` | 1 ✅ |
| Orgs & RBAC | `POST /v1/orgs`, `GET /v1/orgs`, `GET/PATCH /v1/orgs/{org_id}`, `POST /v1/orgs/{org_id}/switch`, `GET/PATCH/DELETE /v1/orgs/{org_id}/members/{uid}`, `POST/GET/DELETE /v1/orgs/{org_id}/invitations`, `POST /v1/invitations/accept` | 1 ✅ |
| Projects | `GET/POST /v1/orgs/{org_id}/projects` (cursor pagination, `q`, `status`, `sort_by`, `sort_order`), `GET/PATCH/DELETE /v1/orgs/{org_id}/projects/{project_id}`, `POST .../archive`, `POST .../restore`, `GET/POST/PATCH/DELETE .../members` | 1 ✅ |
| Models (design options) | `POST /v1/orgs/{org_id}/projects/{project_id}/models`, `GET .../models`, `GET .../models/{model_id}` (CBM JSON + derived geometry + L3/L4 validation issues) | 3 ✅ |
| Commands | `POST /v1/orgs/{org_id}/projects/{project_id}/models/{model_id}/commands`, `POST .../undo`, `POST .../redo` | 3 ✅ |
| Revisions | `GET /v1/orgs/{org_id}/projects/{project_id}/models/{model_id}/revisions`, `POST .../named-versions` | 3 ✅ |
| Validation | `POST /v1/models/{id}/validate` → report (integrity + geometry) | 2 |
| AI | `POST/GET /v1/orgs/{org_id}/projects/{project_id}/models/{model_id}/ai/runs`, `POST .../ai/proposals/{proposal_id}/accept`, `POST .../ai/proposals/{proposal_id}/reject` | 5 ✅ |
| Analysis | `POST /v1/models/{id}/analyses` (daylight/ventilation/energy) → job | 6 |
| Construction | `POST /v1/models/{id}/boq`, `POST /v1/models/{id}/estimates`, price books | 7 |
| Collaboration | comments, approvals | 8 |
| Documents | `POST /v1/files` (presign), exports PDF/DXF/IFC → job | 8 |
| Billing | plans, subscription, usage, webhooks `/v1/webhooks/{provider}` (signature-verified) | 9 |
| Jobs | `GET /v1/jobs/{id}` → `{status, progress, error_code, error_message, result}` | 1 |
| Realtime | `GET /v1/ws` (WebSocket) | 3 |

## 3. Example — command
```http
POST /v1/models/7a1e…/commands
Content-Type: application/json

{ "command_id": "01JF8Q…", "type": "add_door", "base_revision": 12,
  "payload": { "wall_id": "wal_01JF…", "center_offset_mm": 4000, "width_mm": 900, "height_mm": 2100 } }
```
`200 OK` → `{ "revision": 13, "changeset": { …ChangeSet… }, "issues": [] }`
`409` → `{ "code": "REVISION_CONFLICT", "conflicting_ids": ["wal_…"], "head_revision": 14 }`
`422` → `{ "code": "MODEL_INVALID", "issues": [{ "code": "OPENING_OVERLAP", "entity_id": "dor_…", "severity": "error", "message": "…" }] }`

## 4. Schema sources of truth
* CBM & ChangeSet: `packages/cbm/schema/*.schema.json` (generated from `archon_cbm`).
* API DTOs: Pydantic models in each module's `schemas.py` → OpenAPI → generated TS client (`packages/api-client`, via openapi-typescript) for the web app.
