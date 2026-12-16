# ARCHON AI

AI-native architectural design and construction intelligence platform.

> **Current state: Phase 0 complete (architecture foundation).** The Canonical Building Model is implemented and tested; the backend API, web app, geometry kernel and AI system are designed but **not yet implemented**. See [`docs/IMPLEMENTATION_STATUS.md`](docs/IMPLEMENTATION_STATUS.md) for verified status.

## Repository layout (current)
| Path | Contents |
|---|---|
| [`packages/cbm`](packages/cbm) | `archon_cbm` — Canonical Building Model v1 (entities, integrity validation, change sets, JSON Schema) |
| [`infra/docker`](infra/docker) | Local PostGIS + Redis with least-privilege DB roles |
| [`docs`](docs) | PRD, architecture, model spec, DB schema, AI design, roadmap, status, decisions, risks |
| [`.github/workflows`](.github/workflows) | CI |

Full target structure: [`docs/ARCHITECTURE.md` §8](docs/ARCHITECTURE.md).

## Quick start
```powershell
uv sync --all-groups
uv run python -m pytest --cov=archon_cbm
uv run python -m ruff check . ; uv run python -m ruff format --check .
uv run mypy
# local infrastructure (requires Docker):
Copy-Item .env.example .env   # set passwords
docker compose --env-file .env -f infra/docker/docker-compose.yml up -d
```

## Engineering rules
One canonical model; every mutation is a validated, undoable change set; geometry and compliance are never decided by an LLM; tenant isolation via PostgreSQL RLS; no fake UI. Details in [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) and [`docs/DECISION_LOG.md`](docs/DECISION_LOG.md).
