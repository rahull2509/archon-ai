# ARCHON AI — Testing Strategy

> Status: Python/CBM layer **active** (87 tests, 96% line coverage, mypy strict, ruff). Other layers are planned per phase.

## 1. Test pyramid

| Layer | Tooling | Scope | Gate |
|---|---|---|---|
| Unit (domain core) | pytest, Hypothesis | CBM, geometry kernel, rule engine, cost engine — pure functions | ≥ 90% line coverage per package (CI `--cov-fail-under=90`) |
| Property-based | Hypothesis / fast-check | geometry invariants (GEOMETRY_ENGINE.md §4), changeset apply/invert round-trips | required for Phase 2 |
| Contract | JSON Schema drift check; OpenAPI drift check; TS↔Py golden fixtures | CBM schema ✅, API schema, geometry parity | CI fail on drift |
| Integration (backend) | pytest + testcontainers (PostGIS, Redis) | repositories, RLS, migrations, outbox, command engine end-to-end | required from Phase 1 |
| Tenant isolation | pytest suite generated over all RLS tables | org A vs org B vs no org | required for any SaaS-touching phase |
| Frontend unit | Vitest + Testing Library | stores, tools state machines, unit parsing, TS change engine | ≥ 80% for `packages/*-ts` |
| E2E | Playwright | auth → project → draw walls → 3D → undo → reload persistence | smoke on every PR, full nightly |
| Visual regression | Playwright screenshots | editor canvas states, design system | review on diff |
| AI evals | archon-eval harness | AI_EVALUATION.md | Phase 5+ |
| Performance | k6 (API), Lighthouse, custom canvas benchmarks | budgets in PRD/UI spec | Phase 10 (tracked earlier) |
| Security | bandit rules, pip-audit, pnpm audit, gitleaks, Trivy, ZAP baseline | — | Phase 1+ |

## 2. Conventions
* Deterministic fixtures: ids via `fid(kind, n)` (fixed ULID timestamp + counter) — see `packages/cbm/tests/factories.py`.
* Golden fixtures stored as canonical JSON under `fixtures/` and shared by Python and TypeScript tests.
* No network in unit tests; LLM calls only via recorded cassettes in CI.
* Every bug fix adds a regression test.

## 3. Commands (current)
```powershell
uv sync --all-groups
uv run python -m pytest --cov=archon_cbm          # tests + coverage
uv run python -m ruff check . ; uv run python -m ruff format --check .
uv run mypy                                       # strict (see note)
uv run python -m archon_cbm.schema_export --out packages/cbm/schema --check
```
> **Local Windows note:** on machines with Windows Application Control (WDAC) enabled, the mypyc-compiled mypy wheel and the `pytest.exe` shim may be blocked. Use `python -m pytest`, and a pure-Python mypy (`uv pip install --no-binary mypy "mypy==1.15.0"` into a separate venv). CI (Linux) runs the standard toolchain.

## 4. Phase quality gates (summary — detail in ROADMAP.md)
A phase is complete only when: acceptance criteria pass, type checks + lint pass, unit + integration tests pass, error handling reviewed, security review done, docs updated, IMPLEMENTATION_STATUS.md updated with evidence. Geometry phases add invariant suites; AI phases add eval suites; SaaS phases add tenant-isolation suites.
