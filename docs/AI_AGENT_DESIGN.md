# ARCHON AI — AI Agent Design

> Status: **Design** (Phase 0). Implementation begins in Phase 5, after the geometry kernel (Phase 2) and command engine exist. Hard rule: AI never becomes the authority for geometry, structure or compliance.

## 1. Principles

1. **LLMs reason; deterministic engines decide.** Coordinates, areas, quantities, clearances and rule checks come from the geometry kernel, OR-Tools optimizer and rule engine.
2. **Tools are the only hands.** Agents mutate nothing directly. Every action is a call to a registered, typed, permission-checked, logged tool.
3. **Proposals, not overwrites.** AI-generated mutations land on a *proposal branch* and require explicit human acceptance before merging into the main revision line (single small edits from the copilot can be auto-applied only when the user enables "apply directly"; still undoable and audited).
4. **Explainability.** Every proposal carries: the normalized brief, constraints satisfied/violated (computed, not claimed), metric deltas, and the agent's rationale clearly labelled as rationale.
5. **Fail loudly.** Tool errors are returned to the agent as typed errors; after bounded repair attempts the run fails with a visible reason. No silent fallback to fabricated results.

## 2. Topology

```mermaid
flowchart TB
  U["User message + editor context\n(project, level, selection)"] --> O["ARCHON_ORCHESTRATOR\nintent → plan (DAG) → execute → verify → present"]
  O --> RQ["Requirements Agent"]
  O --> SA["Site Analysis Agent"]
  O --> AR["Architect Agent"]
  O --> GE["Geometry Agent"]
  O --> OP["Optimization Agent"]
  O --> CO["Compliance Agent"]
  O --> CE["Cost Estimation Agent"]
  O --> PE["Performance Agent"]
  O --> DR["Design Review Agent"]
  O --> DO["Documentation Agent"]
  RQ & SA & AR & GE & OP & CO & CE & PE & DR & DO --> TR["Shared Tool Registry\n(typed, permissioned, audited)"]
  TR --> SVC["Application services\ncommand engine · geometry kernel · CP-SAT · rule engine · cost engine · exporters"]
```

| Agent | Responsibility | LLM role | Authoritative engine |
|---|---|---|---|
| Requirements | Turn free text / uploads into a typed `DesignBrief` (rooms, sizes, adjacencies, budget, style, constraints) with explicit unknowns | extraction, clarification questions | Pydantic schema validation |
| Site Analysis | Plot area, buildable envelope from declared setbacks, orientation, road edges | summarising | `analyze_plot` (kernel) |
| Architect | Program & adjacency graph, zoning strategy, design intent | design reasoning | — (output is constraints, not geometry) |
| Geometry | Convert solver output / user intent into CBM commands | choosing tools & args | kernel + command engine |
| Optimization | Configure and run layout generation and improvement | objective weighting | OR-Tools CP-SAT |
| Compliance | Run rulesets, explain findings, **always advisory** | explanation | rule engine |
| Cost Estimation | Quantities → BOQ → estimate with assumptions | explanation | QTO + price book |
| Performance | Daylight / ventilation / energy indicators | explanation | analysis engines |
| Design Review | Compare candidates, critique, suggest improvements | critique | computed metrics |
| Documentation | Drawing sets, reports, change summaries | writing | exporters |

## 3. Orchestrator lifecycle

1. **Intent classification** (small/fast model): `question | edit | generate | analyze | estimate | document`.
2. **Context assembly**: project summary, current revision hash, selection, relevant design memory (retrieved), user role/permissions. Context is *descriptive*; large geometry is summarised by the kernel (`describe_level`), not dumped raw.
3. **Plan**: a typed DAG of steps `{agent, tool?, inputs, depends_on, success_criteria}` (structured output, validated). Plans exceeding budgets (steps, tokens, cost, wall-clock) are rejected.
4. **Execute** steps; each tool call: schema-validate args → `require_permission` → idempotency key → run → typed result/error → log `ai.tool_invocations`.
5. **Verify**: run `validate_geometry` + `evaluate_constraints` on every candidate. If errors: **repair loop** (max 3 iterations) giving the agent the exact issue list; then fail or present with issues flagged.
6. **Present**: proposals with computed metrics and diffs; wait for human approval (`create_revision` with `approved_by`).

Run state machine: `queued → planning → executing → verifying → awaiting_approval → completed | failed | cancelled`. Status/progress/errors exposed via `platform.jobs` and WebSocket.

## 4. Tool registry

```python
@tool(name="add_door", version=1, permission="design.edit", mutates=True, idempotent=True)
class AddDoor(ToolSpec):
    class Args(BaseModel):
        model_id: UUID; base_revision: int
        wall_id: EntityId; center_offset_mm: int; width_mm: int = 900; height_mm: int = 2100
        kind: DoorKind = DoorKind.SINGLE_SWING
    class Result(BaseModel):
        revision: int; door_id: EntityId; issues: list[IssueDTO]
    def run(self, ctx: ToolContext, args: Args) -> Result: ...  # → command engine
```

* Args/Result JSON Schemas are generated from Pydantic and exported to providers as tool definitions (provider-agnostic adapter).
* `ToolContext` carries the **invoking user's principal**, org, run id, request id; the AI has no privileges beyond the user's.
* Mutating tools return ChangeSets/revisions; all run on proposal branches by default.

| Tool | Mutates | Backed by |
|---|---|---|
| `analyze_plot` | no | kernel: area, envelope, orientation |
| `generate_layouts` | proposal branches | CP-SAT layout solver → kernel → CBM |
| `create_floor` | yes | command `CreateLevel` |
| `create_room` | yes | command `CreateRoom` |
| `create_wall` / `move_wall` / `split_wall` / `merge_walls` | yes | wall-graph commands |
| `add_door` / `add_window` | yes | opening commands |
| `calculate_room_area` | no | kernel |
| `validate_geometry` | no | integrity + kernel |
| `evaluate_constraints` | no | constraint evaluator |
| `optimize_layout` | proposal | CP-SAT local improvement |
| `estimate_materials` / `estimate_cost` | no (writes estimate record) | QTO + price book |
| `compare_designs` | no | metric diff across revisions/branches |
| `generate_drawing` | no (writes export) | exporters |
| `create_revision` | yes | named version / merge proposal (requires approval permission) |

## 5. Provider abstraction & routing

* `LLMProvider` protocol: `generate(messages, *, tools, response_schema, max_tokens, timeout) -> LLMResult` with adapters (e.g. Gemini, OpenAI, Anthropic, local). Structured outputs validated by Pydantic; invalid output → one constrained retry → typed failure.
* **Router** chooses model per task class (`classify`, `extract`, `plan`, `reason`, `vision`) from config, with fallbacks, per-org allow-lists (enterprise data-residency), budget caps and circuit breakers.
* All calls: timeout, retries with jitter on transient errors, token/cost accounting into `ai.runs` and billing usage events, OTel spans (prompt hashes, not raw PII, by default).

## 6. Layout generation (the core AI feature)

1. Requirements → `DesignBrief` (validated; unknowns asked back to the user).
2. Site Analysis → buildable polygon (plot minus setbacks) — deterministic.
3. Architect → program graph (rooms, target areas, adjacencies, zoning: public/private/service, orientation preferences).
4. Optimization → **CP-SAT rectangular-dissection / grid-packing model**: integer variables per room (x, y, w, h on a 100 mm grid in v1), hard constraints (inside envelope, no overlap, min dims, hard adjacencies via shared-edge length ≥ door width), soft objectives (area deviation, adjacency, orientation, compactness, circulation). Seeds yield **N diverse candidates** (diversity via solution-hamming cuts). Fully reproducible given seed.
5. Geometry → walls from room boundaries (shared edges → single walls), joints, doors on required connections, windows on exterior walls for daylight constraints → CBM ChangeSet.
6. Validation + repair → Review → present top-k with metrics.

## 7. Design memory
Per-project memory of decisions and preferences (`ai.memories`: kind, content, source revision, embedding), retrieved by relevance; user-visible and deletable. Never used across tenants.

## 8. Safety & guardrails
* Output filters forbid claims like "structurally safe", "code compliant", "approved" — replaced with mandated advisory language; responses citing compliance must reference rule-engine findings ids.
* Prompt-injection defense: uploaded documents/user content are passed as data in delimited blocks; tools never take free-form SQL/paths; allow-listed tools only per intent.
* Rate limits and cost budgets per org/plan; kill switch per provider.
* See AI_EVALUATION.md for the quality gates.
