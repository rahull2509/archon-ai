# ARCHON AI — Production & Pilot Release Readiness Checklist

> Target: Pilot launch with 3–5 architectural & construction design partners.

## 1. Architecture & Determinism Gates
- [x] Single authoritative Canonical Building Model (`archon-cbm` v1, integer mm, immutable revisions, ChangeSets, JSON Schema drift check).
- [x] Deterministic Geometry Kernel (`archon-geometry`, mitred wall solids, half-edge rooms, STRtree index, L3/L4 validation, 2,160-entity benchmark).
- [x] 2D CAD Studio (Konva) & 3D Engine (Three.js / R3F) synchronized to the same CBM state with exact Undo/Redo and optimistic concurrency (`409 REVISION_CONFLICT`).
- [x] AI Architect (`ARCHON_ORCHESTRATOR`, 10 agents, 19 typed audited tools, deterministic OR-Tools CP-SAT with `max_deterministic_time`, E1–E5 evals, human approval gate, zero fabricated legal/structural claims).
- [x] Phase 6 Advanced Intelligence (Daylight, Ventilation, Energy, Advisory Rules, What-If, Local-Search Optimizer, Project Memory, SVG Plan Extraction).
- [x] Phase 7 Construction Engine (Geometry-driven QTO/BOQ, Material DB, 6 regional + custom org price books, CSV export, Budget VE, CPM Gantt Scheduler).
- [x] Phase 8 Professional Workflows (Pinned comments, RBAC approvals, Revision Visual Diff, DXF/IFC4/PDF Sheet interop, Document Vault, Vendors/RFQs/Site Progress).
- [x] Phase 9 Commercial SaaS (4 subscription tiers, usage metering, HMAC-SHA256 verified Stripe webhooks, Notifications, Admin Dashboard, Enterprise SSO/SCIM/residency & Audit CSV).

## 2. Security & Multi-Tenant Isolation Gates
- [x] Least-privilege runtime DB role (`archon_app`, `NOSUPERUSER`, `NOBYPASSRLS`) separated from `archon_migrator`.
- [x] All **42** tenant tables enforce PostgreSQL `ENABLE + FORCE ROW LEVEL SECURITY` with composite `(org_id, ...)` foreign keys and fail-closed `SET LOCAL app.org_id`.
- [x] Deny-by-default server-side RBAC across 8 roles and 18 permissions (`require_org_permission` / `require_project_permission`).
- [x] Hardened HTTP Security Headers (`HSTS`, `CSP`, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Permissions-Policy`, `Cross-Origin-Opener-Policy`) on both FastAPI and Next.js.
- [x] OpenAPI `/docs` and `/openapi.json` automatically disabled when `ARCHON_ENVIRONMENT=production`.
- [x] Zero hardcoded secrets; `SecretStr` masking & structured log redaction verified by unit tests.
- [x] Constant-time Stripe HMAC-SHA256 webhook verification with 300s replay protection.

## 3. Observability, Infrastructure & DR Gates
- [x] Liveness (`/healthz`), dependency-checked Readiness (`/readyz`), and Prometheus `/metrics` (`0.0.4` text format with UUID path normalization & optional Bearer auth token).
- [x] Optional OpenTelemetry OTLP & Sentry SDK initialization hooks (`init_observability`).
- [x] Production multi-stage non-root Dockerfiles (`Dockerfile.api`, `Dockerfile.web`).
- [x] AWS 3-AZ Production Terraform Blueprint (`infra/terraform/`: VPC, KMS, Multi-AZ RDS PostGIS w/ 35d PITR, Redis TLS, S3 SSE-KMS, ECS Cluster, HTTPS ALB, CloudWatch 5xx alarm).
- [x] k6 Load Test suite (`infra/loadtest/k6_smoke_and_load.js`) with explicit SLO thresholds.
- [x] Automated PostgreSQL backup & scratch-restore RLS verification scripts (`infra/scripts/pg_backup.sh`, `pg_restore_verify.sh`) and operational runbooks (`docs/RUNBOOKS.md`).

## 4. Pre-Launch Partner Onboarding Actions (Runtime Environment)
- [ ] Provision staging & production AWS stacks via `terraform apply` with remote S3/DynamoDB state.
- [ ] Populate AWS Secrets Manager (`ARCHON_DATABASE_URL`, `ARCHON_MIGRATOR_DATABASE_URL`, `ARCHON_REDIS_URL`, `ARCHON_OIDC_ISSUER`, `ARCHON_STRIPE_WEBHOOK_SECRET`, `ARCHON_METRICS_TOKEN`, `ARCHON_SENTRY_DSN`).
- [ ] Execute `k6 run infra/loadtest/k6_smoke_and_load.js` against staging and archive latency baseline.
- [ ] Execute initial DR backup/restore drill (`pg_backup.sh` + `pg_restore_verify.sh`) on staging and record RTO.
