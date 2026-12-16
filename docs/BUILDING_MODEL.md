# Canonical Building Model (CBM) — Specification v1.0.0

> **Status:** v1.0.0 contract implemented and tested in [`packages/cbm`](../packages/cbm/src/archon_cbm).
> JSON Schemas (generated, CI-checked for drift): [`packages/cbm/schema/`](../packages/cbm/schema).
> Owner: Geometry & Model team. Changes to this document require a DECISION_LOG entry and a schema version bump.

## 1. Purpose and authority

The CBM is the **single authoritative representation** of a design option. Every consumer derives from it:

```mermaid
flowchart LR
  CBM["Canonical Building Model\n(authored data, revisioned)"]
  CMD["Command engine\n(typed commands → ChangeSets)"] --> CBM
  AI["AI agents\n(via typed tools only)"] --> CMD
  UI["2D / 3D editors"] --> CMD
  CBM --> GK["Geometry kernel\n(derived geometry, validation)"]
  GK --> R2["2D renderer"]
  GK --> R3["3D mesh builder"]
  GK --> QTO["Quantity take-off / BOQ"]
  GK --> AN["Daylight / ventilation / energy"]
  CBM --> EXP["Exports: JSON, DXF, PDF, IFC"]
```

Rules:

1. **2D and 3D are views**, never sources of truth. Neither renderer stores its own geometry.
2. The model holds **authored data only**. Derived data (room faces, areas, wall solids, mitres, meshes, quantities) is recomputed by the geometry kernel and cached by `(model_id, revision)`; it is never written back.
3. The model is mutated **only through ChangeSets** produced by the command engine. No component (including AI) writes model fields directly.
4. Nothing in the model represents an engineering or legal verdict. `Wall.is_load_bearing` and `Plot.setbacks` are *user declarations*.

## 2. Units, coordinates, tolerances

| Concern | Rule |
|---|---|
| Length unit | **millimetres**, `units: "mm"` is a fixed literal |
| Authored coordinates & lengths | **strict integers** (no floats, no numeric strings, no booleans) |
| Coordinate range | ±1,000,000,000 mm (1,000 km) from project origin |
| Element dimension range | 1 mm … 1,000,000 mm |
| Elevations | ±2,000,000 mm, relative to project datum (Z = 0) |
| Angles | `float` degrees in `[0, 360)`; roof slopes in `[0, 75]` |
| Areas (constraints) | integer mm² |
| Frame | right-handed, project-local: +X project east, +Y project north, +Z up |
| True north | `Site.true_north_deg` = clockwise angle from project +Y to true north |
| Geodetic anchor | optional `Site.geo` (WGS84 lat/lon of project origin + optional projected EPSG) |
| Derived-geometry tolerance | 0.5 mm (geometry kernel), never used on authored integers |

**Why integers?** Exact equality, exact orientation tests (integer shoelace), stable hashing and cross-language determinism (Python ↔ TypeScript, all values < 2⁵³). See DECISION_LOG D-004.

## 3. Identity

* Every entity has a stable id `<kind>_<ULID>` (e.g. `wal_01JF3K…`). The 3-letter prefix encodes the type; the ULID is time-sortable and client-generatable for optimistic commands.
* Ids never change and are never reused. Splitting a wall keeps the original id on one part and mints a new id for the other.

| Prefix | Entity | Prefix | Entity |
|---|---|---|---|
| `mdl` | BuildingModel | `str` | Staircase |
| `sit` | Site | `col` | Column |
| `plt` | Plot | `bem` | Beam |
| `bld` | Building | `slb` | Slab |
| `lvl` | Level | `rof` | Roof |
| `jnt` | WallJoint | `rom` | Room |
| `wal` | Wall | `fur` | FurnitureItem |
| `asm` | WallAssembly | `mat` | Material |
| `dor` | Door | `dim` | Dimension |
| `win` | Window | `cst` | Constraint |

## 4. Document structure

```text
BuildingModel
├── schema_version: "1.0.0"
├── model_id: mdl_…           ├── project_id: <db uuid>
├── revision: int ≥ 0          ├── units: "mm"
├── metadata { name, description?, origin { kind: user|ai|import|template, reference? } }
├── site (singleton) { id, name, true_north_deg, geo?, plot { id, boundary, setbacks?, road_edge_indices } }
└── collections — each dict[id → entity], canonical order:
    materials, wall_assemblies, buildings, levels, wall_joints, walls, doors, windows,
    rooms, staircases, columns, beams, slabs, roofs, furniture, dimensions, constraints
```

Collections are flat (normalized) and cross-reference by id. This maps 1:1 onto relational tables (DATABASE_SCHEMA.md), makes ChangeSets per-entity, and keeps lookups O(1).

Timestamps, authorship and tenancy live on **revision records** in the database, not in the document, so `content_hash` depends on design content only.

Every entity also carries `tags: list[str]` (≤ 32, `^[a-z0-9][a-z0-9_.:-]{0,63}$`) and `properties: dict[str, str|int|float|bool]` (≤ 64) for bounded extensibility. Unknown fields are rejected everywhere (`extra="forbid"`).

## 5. Geometry primitives

| Type | Definition | Invariants enforced in the model |
|---|---|---|
| `Point2D` | `{x:int, y:int}` | strict ints, range |
| `Polygon2D` | `{outer: Point2D[≥3], holes: Point2D[][]}` | implicitly closed (first ≠ last), no consecutive duplicates, non-zero area, **outer CCW**, **holes CW** |
| `Polyline2D` | `{points: Point2D[≥2]}` | no consecutive duplicates |
| `Size3D` | `{width_mm, depth_mm, height_mm}` | positive |

Validation never silently reorders vertices. `Polygon2D.from_coords(…, normalize_orientation=True)` is the sanctioned normalisation path for imports and AI output. Polygon **simplicity** and **hole containment** are checked by the geometry kernel (Phase 2).

## 6. Entities

### 6.1 Site & plot
* `Site { name, true_north_deg, geo?, plot }` — one site per model in v1.
* `Plot { boundary: Polygon2D, setbacks?: {front_edge_index, front_mm, rear_mm, left_mm, right_mm}, road_edge_indices[] }`. Edge *i* runs from `outer[i]` to `outer[(i+1) % n]`. Edge indices are range-checked.
* An **empty plot is a valid model** (start of the product journey).

### 6.2 Building & levels
* `Building { site_id, name, use }`. v1 uses a single project coordinate frame; per-building transforms are deferred (DECISION_LOG D-007).
* `Level { building_id, name, index, elevation_mm, height_mm, default_wall_height_mm }`. `index` 0 = ground, negatives = basements; unique per building; elevation must strictly increase with index.

### 6.3 Wall graph (planar graph per level)
* `WallJoint { level_id, position }` — graph node. **One joint per location per level.**
* `Wall { level_id, start_joint_id, end_joint_id, kind, thickness_mm, height_mm?, base_offset_mm, assembly_id?, is_load_bearing }` — graph edge; joints define the **centreline**.
* T-junctions are represented by splitting the host wall at a shared joint, so every junction is a node. Moving a joint moves every connected wall — this is what makes wall editing robust.
* Invariants: distinct joints; joints on the wall's level; non-zero length; at most one wall per unordered joint pair; if `assembly_id` is set, `thickness_mm` equals the assembly's layer total. *(Kernel, Phase 2: no wall crossings except at shared joints.)*
* `WallAssembly { name, layers[{material_id, thickness_mm, function}] }`, layers ordered from the wall's left side (relative to start→end) to its right.
* `height_mm = null` inherits `Level.default_wall_height_mm`.

### 6.4 Openings
* `Door` / `Window` share `{ wall_id, center_offset_mm, width_mm, height_mm, sill_height_mm }`. `center_offset_mm` is measured along the centreline from the start joint.
* Door: `kind`, `hinge_end: start|end`, `swing_side: left|right` (relative to wall direction). Window: `kind`, default sill 900 mm.
* Invariants: opening lies within the wall length; openings on one wall do not overlap (touching allowed); `sill + height ≤ effective wall height`.

### 6.5 Rooms
* `Room { level_id, name, function, boundary_mode, anchor?, boundary?, floor/wall/ceiling_finish_id? }`.
* `walls` mode: boundary is the wall-graph face containing `anchor` (derived; storing a boundary is rejected).
* `manual` mode: explicit `boundary` (open-plan zones, imported plans before wall reconstruction).
* **Room area is never stored**; it is computed by the kernel from the derived face (finish-line polygon).

### 6.6 Circulation & structure
* `Staircase { base_level_id, top_level_id, kind, walkline, width_mm, riser_count, tread_depth_mm }`. Riser height is derived = Δelevation / riser_count. Levels must be distinct, in the same building, with top above base. Riser/tread acceptability is a **rule-engine** check, not a model invariant.
* `Column { level_id, position, profile: rect{w,d} | circle{d}, rotation_deg, height_mm?, material_id? }`
* `Beam { level_id, start, end, width_mm, depth_mm, top_offset_mm, material_id? }`
* `Slab { level_id, kind: floor|landing|ceiling, boundary, thickness_mm, top_offset_mm, material_id? }`
* `Roof { level_id, kind: flat|shed|gable|hip, boundary, slope_deg, ridge_direction_deg?, overhang_mm, thickness_mm, material_id? }` — flat ≤ 5°, pitched > 0°, gable/shed need a ridge direction.

Structural members are *geometry for coordination and quantities*. ARCHON never certifies them.

### 6.7 Interior, materials, annotations
* `FurnitureItem { level_id, room_id?, catalog_key, position (footprint centre), rotation_deg, size, elevation_offset_mm }`
* `Material { name, category, catalog_key?, density_kg_m3?, thermal_conductivity_w_mk?, appearance{base_color, roughness, metalness, texture_key?} }`. **Prices are not in the model** — they come from the regional price database at estimation time.
* `Dimension { level_id, kind, start, end: point{point} | joint{joint_id}, offset_mm }` — joint-anchored dimensions follow edits.

### 6.8 Constraints (discriminated by `kind`)
Common: `strength: hard|soft`, `weight 0–1000`, `source: user|ai|regulation|import`, `rationale?`.

| kind | fields |
|---|---|
| `room_area` | `room_id`, `min_mm2? max_mm2? target_mm2?` (consistent ordering) |
| `room_min_dimension` | `room_id`, `min_mm` |
| `adjacency` | `room_a_id`, `room_b_id`, `relation: adjacent|connected|separated` |
| `daylight_access` | `room_id`, `min_window_to_floor_ratio` |
| `room_orientation` | `room_id`, `preferred: [N…NW]` |
| `wall_length` | `wall_id`, `length_mm` |

Constraints are inputs for the optimizer and evaluator; evaluation results are derived data.

## 7. Validation layers

| Layer | Where | What | Failure |
|---|---|---|---|
| L1 Shape | Pydantic (`entities.py`, `primitives.py`) | types, ranges, enums, per-entity invariants | reject |
| L2 Document | `BuildingModel` validator | key == id, id prefix == collection | reject |
| L3 Integrity | `validate_integrity()` | references, level/building consistency, graph preconditions, 1-D opening fit, assembly thickness | report (`error` blocks commit, `warning` informs) |
| L4 Geometry | geometry kernel (Phase 2) | polygon simplicity, wall crossings, room faces, clearances, overlaps | report |
| L5 Rules | rule engine (Phase 6) | jurisdiction-specific checks, always labelled *advisory* | report |

Integrity reports are deterministic (sorted by code, entity id, message). Issue codes: `REF_MISSING, LEVEL_MISMATCH, BUILDING_MISMATCH, LEVEL_INDEX_DUPLICATE, LEVEL_ELEVATION_ORDER, JOINT_COINCIDENT, JOINT_ORPHAN (warning), WALL_ZERO_LENGTH, WALL_DUPLICATE, ASSEMBLY_THICKNESS_MISMATCH, OPENING_OUT_OF_BOUNDS, OPENING_OVERLAP, OPENING_TOO_TALL, STAIR_ELEVATION`.

## 8. Change model (commands, ChangeSets, revisions)

```mermaid
sequenceDiagram
  participant C as Client / AI tool
  participant E as Command engine
  participant K as Geometry kernel
  participant DB as PostgreSQL
  C->>E: Command {type, payload, base_revision}
  E->>E: authorize + schema-validate
  E->>K: plan (e.g. split wall at point)
  K-->>E: ChangeSet (whole-entity ops with before/after)
  E->>E: apply_changeset (pure) → candidate model
  E->>E: validate_integrity + kernel checks
  alt errors
    E-->>C: 422 with issues (nothing persisted)
  else ok
    E->>DB: tx: entity rows + revision + changeset + outbox + audit
    E-->>C: new revision, ChangeSet
  end
```

* **ChangeSet** `{changeset_id, base_revision, summary, command_type, ops[]}`; **EntityOp** `{op: add|update|remove, section, id, before?, after?}`. Singletons (`site`, `metadata`) support `update` only.
* EntityOps canonicalise `before/after` through the entity schema on construction (defaults filled, shape validated, `after.id == id`).
* `apply_changeset` is **pure** and checks `base_revision == model.revision` (StaleRevisionError) and `current == before` for every op (ChangeConflictError). Result revision = base + 1.
* **Undo** = `invert_changeset` (reverse order, swap before/after, add↔remove) applied as a *new* revision. History is append-only; `content_hash` (revision-excluded) proves undo restores content exactly.
* **Redo** = re-apply the original ChangeSet's ops on the current head (re-based).
* `diff_models(a, b)` produces a deterministic minimal op list; `make_changeset` turns an AI candidate model into a reviewable ChangeSet against the current head.
* **Snapshots**: full canonical JSON stored every 50 revisions and on every named revision/approval; any revision = nearest snapshot + forward ChangeSets.
* **Concurrency (v1)**: optimistic, per-model linear history. If `base_revision` is stale, the server attempts an automatic rebase when the ops touch disjoint entities; otherwise it returns 409 with the conflicting ids. Real-time co-editing (Phase 8) builds on the same ops.

## 9. Serialization & interchange
* `to_canonical_json`: sorted keys, no whitespace, UTF-8, NaN forbidden → byte-stable.
* `content_hash`: `sha256:<hex>` over canonical JSON (revision excluded by default).
* JSON Schema 2020-12 exported for `BuildingModel` and `ChangeSet`; TypeScript types and Zod schemas are generated from it in Phase 1 (`packages/cbm-ts`), never hand-written.
* Exports (Phase 8): DXF (2D drawings), PDF (sheets), IFC4 (BIM interop). Imports go through `Polygon2D.from_coords` normalisation and full validation.

## 10. Versioning policy
* `schema_version` is SemVer. **Patch**: docs/validation messages. **Minor**: additive optional fields/entities (old documents remain valid). **Major**: breaking.
* Every bump ships a migration function `migrate_vX_to_vY(doc) -> doc`, golden fixtures for both versions, and an Alembic migration where tables change.
* Stored snapshots are migrated lazily on read and re-snapshotted.

## 11. Known v1 limitations (deliberate)
Straight walls only (arcs in v1.1); single site/plot; single coordinate frame; no curtain walls; stair geometry is a walkline + parameters (detailed flight geometry derived in Phase 4); MEP is out of scope until after Phase 10.
