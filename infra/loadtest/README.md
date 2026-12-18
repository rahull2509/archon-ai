# ARCHON AI — k6 Load Testing Suite

## SLO Budgets (Pilot & Production)
| Workload | Target `p(95)` | Error Rate |
|---|---|---|
| `/healthz` liveness | `< 120 ms` | `< 0.1%` |
| Public catalog (`/v1/billing/plans`) | `< 250 ms` | `< 1.0%` |
| Authenticated CBM model reads | `< 350 ms` | `< 1.0%` |
| Deterministic QTO / BOQ / DXF / IFC4 | `< 1,200 ms` | `< 1.0%` |

## Running Locally or Against Staging
```bash
# Public health + catalog ramp (50 VUs)
BASE_URL=http://localhost:8000 k6 run infra/loadtest/k6_smoke_and_load.js

# Full authenticated studio + QTO load test
BASE_URL=https://staging-api.archon.ai \
AUTH_TOKEN="<jwt>" \
ORG_ID="<org-uuid>" \
PROJECT_ID="<project-uuid>" \
MODEL_ID="<model-uuid>" \
k6 run infra/loadtest/k6_smoke_and_load.js
```
