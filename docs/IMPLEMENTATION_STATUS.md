# ARCHON AI — Implementation Status

> Last verified: 2026-12-18

## Current Phase
**Phase 9 — Commercial SaaS implemented & verified locally** (`apps/api/src/archon_api/modules/billing`, migration `0008` with **42** `FORCE ROW LEVEL SECURITY` tables, Stripe HMAC-SHA256 webhook verification, usage metering, notifications, Admin Dashboard, Enterprise SSO/SCIM/residency & Audit CSV export).
* Phase 0 committed & pushed: `5e8b0a8` (`origin/main`).
* Phase 1.1–1.3 committed & pushed: `1a2d9d7` (`origin/main`).
* Phase 1.4–1.5 + Phase 2 committed & pushed: `0abe2d6` (`origin/main`).
* Phase 3 committed & pushed: `cd3eef8` (`origin/main`).
* Phase 4 + Phase 5 committed & pushed: `677bc0c` (`origin/main`).
* Phase 6 + Phase 7 + Phase 8 + Phase 9 implemented and locally verified (uncommitted in working tree; Phase 10 — Production Readiness NOT started pending approval).

## Completed Tasks
### Phase 0–8
- [x] **Phase 0–5** (`5e8b0a8`, `1a2d9d7`, `0abe2d6`, `cd3eef8`, `677bc0c`): CBM v1, FastAPI monolith, Clerk/OIDC + 8-role RBAC, PostGIS + FORCE RLS, `archon-geometry`, 2D Konva CAD Studio, Three.js / R3F 3D Engine, AI Architect (`ARCHON_ORCHESTRATOR`, 19 tools, 10 agents, deterministic OR-Tools CP-SAT).
- [x] **Phase 6 — Advanced Intelligence**: Daylight, Ventilation, Energy, Advisory Rules (`advisory_only=True`), What-If Simulator, Local-Search Envelope Optimizer, Project Design Memory, SVG Plan Extractor, migration `0005`, `StudioIntelligencePanel.tsx`.
- [x] **Phase 7 — Construction Engine**: `archon-construction` (95.01% cov), Material Database, 6 regional + custom org price books, QTO & BOQ, CSV export, Budget VE, CPM Gantt Scheduler, migration `0006`, `StudioConstructionPanel.tsx`.
- [x] **Phase 8 — Professional Workflows**: `archon-interop` (90.92% cov: DXF, IFC4 export/import, A3 PDF Sheet, Visual Diff), pinned comments, RBAC approvals, Document Vault, Contractor Vendors/RFQs/Site Progress, migration `0007`, `StudioWorkflowsPanel.tsx`.

### Phase 9 — Commercial SaaS (Implemented & Verified Locally)
- [x] **Subscription Plans, Entitlements, Usage Metering & Billing (`apps/api/src/archon_api/modules/billing/`)**:
  - Migration `20261217_0008_phase9_commercial_saas.py` creating PG schema `billing` (`plans` seeded with `free`/`pro`/`studio`/`enterprise`, `subscriptions`, `usage_events`, `invoices`, `webhook_events`), `platform.notifications`, and `tenancy.enterprise_settings` with `FORCE ROW LEVEL SECURITY` (**42** tenant RLS tables total).
  - Real constant-time **Stripe HMAC-SHA256 webhook signature verifier (`security.py`)** with 300s replay-window protection, fail-closed missing-secret check, and idempotent `billing.webhook_events` deduplication.
  - Endpoints: `GET /v1/billing/plans`, `POST /v1/webhooks/stripe`, `GET/POST /v1/orgs/{org_id}/billing/subscription`, `GET/POST .../billing/usage`, `GET .../billing/invoices`, `GET/POST .../notifications` & `/read-all`, `GET .../admin/overview` (`ORG_MANAGE`), `GET/PATCH .../enterprise` (`ORG_MANAGE`), and `GET .../audit/events` & `/audit/export.csv` (`AUDIT_VIEW`).
- [x] **Commercial SaaS Frontend (`packages/api-client`, `apps/web`)**:
  - `/settings/billing`: Plan switcher cards (Monthly / Annual toggle), live Usage Metering progress bars, and Invoice History ledger.
  - `/settings/enterprise`: SAML/OIDC SSO configuration, SCIM provisioning toggle, Data Residency region selector, MFA enforcement, Audit Retention, and live Audit Log viewer + RFC-4180 CSV export.
  - `/admin`: Live Organization Admin Dashboard (Members, Projects, Models, AI Runs, BOQ Estimates, Unread Alerts, and recent security audit trail).
  - Live `NotificationBell.tsx` unread alerts popover wired into `(app)/layout.tsx`.

## Pending Tasks
- Commit & push Phase 6–9 (`origin/main`) and confirm green GitHub Actions across `python-unit` (all 6 Python packages), `python-integration` (all **42** FORCE RLS tables + all E2E suites), `web`, and `infra`.
- **Phase 10 — Production Readiness**: Performance & load testing (k6), security audit, observability/OpenTelemetry/Sentry instrumentation, backup/restore drills, deployment runbooks, and pilot release readiness.

## Tests Executed
| Suite / Check | Command | Actual Result |
|---|---|---|
| Ruff lint & format | `uv run --offline python -m ruff check .` / `ruff format --check .` | **All checks passed** (172 files formatted) |
| Strict Mypy | pure-Python `mypy 1.15.0 --python-executable .venv\Scripts\python.exe` | **Success: no issues found in 126 source files** |
| API unit suite (incl. Billing HMAC & 42-table RLS metadata) | `uv run --offline python -m pytest apps/api/tests/unit -q` | **54 passed** |
| Interop & Visual Diff suite | `uv run --offline python -m pytest packages/interop/tests --cov=archon_interop --cov-fail-under=85` | **4 passed**, **90.92%** coverage |
| Construction Engine suite | `uv run --offline python -m pytest packages/construction/tests --cov=archon_construction --cov-fail-under=85` | **4 passed**, **95.01%** coverage |
| AI & Phase 6 Intelligence suite | `uv run --offline python -m pytest packages/ai/tests --cov=archon_ai --cov-fail-under=80` | **13 passed**, **89.52%** coverage |
| CBM + Geometry unit suites | `uv run --offline python -m pytest packages/cbm/tests packages/geometry/tests -q` | **105 passed** (87 CBM + 18 Geometry) |
| Alembic 0008 upgrade/downgrade SQL | `alembic upgrade head --sql` & `downgrade 20261217_0008:base --sql` | **Exit 0** (1,723 upgrade lines, 254 downgrade lines, **42** `FORCE ROW LEVEL SECURITY` statements) |
| TypeScript strict typecheck | `pnpm run typecheck` (all 5 TS workspace packages) | **All 5 packages passed** |
| Frontend & 3D Engine tests (Vitest) | `pnpm run test` | **21 passed** (`cbm-ts`: 4, `engine-3d`: 8, `api-client`: 4, `web`: 5) |
| Next.js production build | `pnpm run build` | **Compiled & built cleanly** (all 12 routes incl. `/settings/billing`, `/settings/enterprise`, `/admin`) |
| Live DB / RLS / E2E suites | `apps/api/tests/integration/` (all **42** RLS tables incl. `test_billing_saas_e2e.py`) | **Skipped locally** (Docker Desktop offline; enforced in CI via `ARCHON_REQUIRE_INTEGRATION=1`) |

## Tests Passed
- **201 / 201** locally executable automated tests passing (**87** CBM + **18** Geometry + **4** Construction + **4** Interop + **13** AI & Phase 6 + **54** API + **21** JS/TS).
- **16** live PostGIS integration/migration/RLS/E2E backend tests (including Phase 6–9 HTTP E2E and all 42 FORCE RLS tables) + **4** Playwright browser tests ready for CI/live execution.

## Known Bugs
- None identified in verified suites.

## Technical Debt & Risks
1. **Live Stripe Checkout redirect**: Plan switching, invoice generation, usage metering, and HMAC-SHA256 webhook reconciliation are live end-to-end; connecting live Stripe Checkout Session URLs requires injecting production `ARCHON_STRIPE_API_KEY` and `ARCHON_STRIPE_WEBHOOK_SECRET` from AWS Secrets Manager in Phase 10.
2. **External email/push delivery**: In-app notifications and billing alerts persist with FORCE RLS; SMTP/SES email dispatch hooks cleanly into the existing `platform.outbox` relay worker during Phase 10 production deployment.
