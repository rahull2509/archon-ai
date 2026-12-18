# ARCHON AI — Production Operational Runbooks

> Targets: **RPO ≤ 5 min** (RDS Multi-AZ PITR), **RTO ≤ 60 min** (pilot), **0 cross-tenant leaks**.

---

## 1. Blue/Green Deployment & Rollback
1. Verify green GitHub Actions CI (`python-unit`, `python-integration`, `web`, `infra`) on the release SHA.
2. Run Alembic expand-only migrations as `archon_migrator` (never `archon_app`):
   ```bash
   ARCHON_MIGRATOR_DATABASE_URL="$MIGRATOR_URL" uv run alembic -c apps/api/alembic.ini upgrade head
   ```
3. Deploy new immutable ECR SHA image to ECS Green target group; verify `/readyz` returns `200` and `/metrics` scrapes cleanly.
4. Shift ALB traffic to Green. Monitor CloudWatch `api-5xx-rate` alarm (`>10 5xx/min` triggers automatic rollback).
5. **Rollback**: Shift ALB listener back to Blue target group; do **not** run destructive DB downgrades unless verified expand/contract safe.

## 2. PostgreSQL / PostGIS Failover & Recovery
- **Automatic Multi-AZ Failover**: RDS promotes standby within ~60–120 s. FastAPI `asyncpg` pool (`pool_pre_ping=True`) reconnects automatically. Monitor `/readyz` (`postgres.status == "ok"`).
- **Point-In-Time Restore (PITR)**:
  1. Restore RDS snapshot/PITR to a new DB instance.
  2. Run `infra/scripts/pg_restore_verify.sh` to verify Alembic head and all **42** `FORCE ROW LEVEL SECURITY` tables.
  3. Update Secrets Manager `ARCHON_DATABASE_URL`, recycle ECS tasks, verify `/readyz`.

## 3. Redis Outage Degradation
- `/readyz` transitions to `503` (`redis.status == "error"`).
- Rate limiter falls back gracefully to in-process sliding window; core CBM reads/writes and deterministic geometry remain available against PostgreSQL.
- Restore ElastiCache primary/replica and confirm `redis.status == "ok"` on `/readyz`.

## 4. Stuck Background Jobs & Outbox Relay
- Inspect `platform.jobs WHERE status IN ('queued', 'running') AND updated_at < now() - interval '15 minutes'`.
- Inspect unpublished outbox rows (`platform.outbox WHERE published_at IS NULL`).
- Restart worker ECS task; outbox relay uses `FOR UPDATE SKIP LOCKED` for idempotent at-least-once recovery.

## 5. External LLM Provider Outage
- `packages/ai/src/archon_ai/providers.py` routes around provider timeouts/5xx errors automatically and falls back to `DeterministicRuleProvider` + deterministic OR-Tools CP-SAT solver so users never lose floor-plan generation.
- Verify fallback status via structured logs (`provider_fallback_triggered`) and `/metrics`.

## 6. Tenant Data Export & Offboarding (GDPR)
1. Export tenant audit log via `GET /v1/orgs/{org_id}/audit/export.csv` (`AUDIT_VIEW`).
2. Export CBM JSON snapshots, DXF/IFC4/PDF sheets, and Document Vault files scoped strictly to `app.org_id`.
3. Confirm deletion authorization with Org Owner, revoke API keys/sessions, and cascade-delete org record via migrator maintenance procedure while preserving legally required billing invoices.

## 7. Security Incident Response
1. **Contain**: Rotate compromised JWT signing keys / Clerk session revocations / Stripe webhook signing secret (`ARCHON_STRIPE_WEBHOOK_SECRET`) / `ARCHON_METRICS_TOKEN`.
2. **Investigate**: Query `audit.events` by `org_id`, `actor_user_id`, and `request_id` (correlation ID).
3. **Verify Isolation**: Re-run `pytest apps/api/tests/integration/test_tenant_isolation.py` against staging/replica to confirm zero RLS policy regressions across all 42 tables.
4. **Quarterly DR Drill**: Execute `infra/scripts/pg_backup.sh` followed by `infra/scripts/pg_restore_verify.sh` on an isolated scratch PostGIS instance and log achieved RTO/RPO.
