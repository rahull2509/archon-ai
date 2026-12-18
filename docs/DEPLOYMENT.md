# ARCHON AI — Deployment

> Status: **Production Blueprint Implemented (Phase 10)**.
> - Local PostGIS/Redis Compose: `infra/docker/docker-compose.yml`
> - Production Non-Root Multi-Stage Dockerfiles: `infra/docker/Dockerfile.api`, `infra/docker/Dockerfile.web`
> - AWS 3-AZ Terraform IaC (VPC, KMS, Multi-AZ RDS PostGIS 16, ElastiCache Redis TLS, S3 SSE-KMS, ECS Cluster, HTTPS ALB, CloudWatch Alarm): `infra/terraform/`
> - k6 Load Tests: `infra/loadtest/k6_smoke_and_load.js`
> - Backup & DR Verification Scripts: `infra/scripts/pg_backup.sh`, `infra/scripts/pg_restore_verify.sh`
> - Operational Runbooks & Pilot Launch Checklist: `docs/RUNBOOKS.md`, `docs/PILOT_READINESS_CHECKLIST.md`

## 1. Environments
| Env | Purpose | Data |
|---|---|---|
| local | developer machines via Docker Compose | synthetic |
| ci | ephemeral containers per job | synthetic |
| staging | production-like, auto-deploy from `main` | synthetic + anonymised fixtures |
| production | customers; manual promotion of staging artifacts | real |

## 2. Local development
```powershell
Copy-Item .env.example .env   # fill in passwords
docker compose --env-file .env -f infra/docker/docker-compose.yml up -d
uv sync --all-groups
```
Phase 1 adds `api`, `worker`, `web` services to compose with hot reload.

## 3. AWS target topology
* **Network**: VPC across 3 AZs; public subnets (ALB, NAT), private subnets (ECS tasks), isolated subnets (RDS, ElastiCache).
* **Compute**: ECS Fargate services — `api` (autoscale on CPU/RPS), `worker-default`, `worker-geometry` (compute-optimised), `worker-ai`, `outbox-relay`, `web` (Next.js standalone server; CloudFront in front). Celery beat as a single-task service.
* **Data**: RDS PostgreSQL 16 + PostGIS, Multi-AZ, PITR 35 days, Performance Insights; ElastiCache Redis (cluster mode off, Multi-AZ); S3 (uploads, snapshots, exports) with versioning, SSE-KMS, lifecycle.
* **Edge**: CloudFront + AWS WAF (managed rules + rate rules), ACM certificates, Route 53.
* **Secrets/config**: Secrets Manager (DB, Redis, LLM, payment keys), SSM Parameter Store for non-secret config.
* **Observability**: OTel collector sidecar → CloudWatch/X-Ray (or Grafana stack), Sentry for errors, CloudWatch alarms → PagerDuty/Slack.
* **IaC**: Terraform in `infra/terraform` (modules per component, workspaces per env), state in S3 + DynamoDB lock.

## 4. CI/CD (GitHub Actions)
1. PR: lint, types, unit, integration (testcontainers), schema drift, security scans, build images.
2. Merge to `main`: build & push images (immutable tags = git SHA) to ECR, sign (cosign), SBOM → deploy staging → migrations (`archon_migrator`) → smoke E2E.
3. Production: manual approval → migrations (expand-only) → blue/green (ECS CodeDeploy) → health checks → automatic rollback on alarm.

## 5. Backup & restore
* RDS PITR + daily cross-region snapshot copy; S3 cross-region replication for snapshots/exports.
* Quarterly restore drill: restore to a scratch instance, run integrity checks (CBM validation over latest snapshots, row counts, RLS tests), record RTO/RPO achieved.

## 6. Runbooks (Phase 10)
Deploy/rollback, DB failover, Redis loss, stuck jobs, LLM provider outage (routing fallback), tenant data export/deletion, incident response.
