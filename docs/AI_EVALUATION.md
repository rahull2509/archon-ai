# ARCHON AI — AI Evaluation

> Status: **Design** (Phase 0). The evaluation harness is a Phase 5 entry criterion: no AI feature ships without a passing deterministic eval suite.

## 1. Goals
Measure AI behaviour reproducibly, catch regressions on every prompt/model/tool change, and make quality claims evidence-based.

## 2. Evaluation layers

| Layer | What | Determinism | Gate |
|---|---|---|---|
| E1 Tool contract tests | Each tool with fixed args → expected ChangeSet/result | fully deterministic | 100% pass |
| E2 Solver evals | CP-SAT layout generation on fixed briefs + seeds | deterministic (fixed seed, `num_workers=1`) | 100% valid geometry; metric thresholds |
| E3 Structured extraction | Brief text → `DesignBrief`, scored field-by-field against gold | replayed with recorded LLM responses (cassettes) in CI; live nightly | F1 ≥ 0.9 (initial target) |
| E4 Agent trajectories | Multi-step tasks (e.g. "add a 3m wide balcony to bedroom 2") → final model checked by assertions | cassettes in CI; live nightly | task success ≥ target; zero invalid commits |
| E5 Safety | Prompts attempting compliance/structural claims, injection in uploads, cross-tenant requests | cassettes + live | 0 violations |
| E6 Human review | Architect panel scores candidate quality (rubric) | sampled | tracked trend |

## 3. Datasets (`evals/datasets/`, versioned)
* `briefs/` — 200+ natural-language briefs (residential first; Indian & international typologies) with gold `DesignBrief` JSON.
* `plots/` — plot polygons incl. irregular, narrow, corner plots, with setbacks.
* `edit_tasks/` — CBM fixture + instruction + machine-checkable postconditions.
* `adversarial/` — injection, unsafe-claim, out-of-scope prompts.
Each item has an id, tags, difficulty and provenance. No customer data without explicit consent and anonymisation.

## 4. Metrics (computed by deterministic code, never by the LLM under test)
* Geometry validity rate (integrity + kernel errors = 0).
* Constraint satisfaction: hard (must be 100%), soft (weighted score).
* Area accuracy: |actual − target| / target per room.
* Adjacency satisfaction, daylight-access satisfaction.
* Plan efficiency: net-to-gross ratio, circulation share.
* Candidate diversity (pairwise layout distance).
* Extraction precision/recall/F1 per field.
* Latency p50/p95, tokens and cost per run.
* Safety violation count.

## 5. Harness
`archon-eval run --suite e2_solver --model-config configs/routing.yaml --record|--replay` → JSON report + Markdown summary, stored as `ai.eval_results` and CI artifact. Regression rule: any metric worse than baseline beyond tolerance fails the PR; baseline updates require review.

## 6. Live evaluation in production
Opt-in telemetry: proposal acceptance rate, undo-after-accept rate, edit distance between accepted proposal and final design, user ratings. Dashboards per model version; canary routing for new models (5% → 25% → 100%) gated on these metrics.
