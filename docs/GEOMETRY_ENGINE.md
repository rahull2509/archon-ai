# ARCHON AI — Geometry Engine

> Status: **Model-level invariants implemented** (`archon_cbm.primitives`, `archon_cbm.validation`). Kernel (`packages/geometry`, `archon_geometry`) is **Phase 2**.

## 1. Responsibilities
The geometry kernel is the **only authority** for computed geometry:

* Wall graph topology: node degree, junction classification (L, T, X, end), wall crossing detection, auto-split on intersection.
* Wall solids: offset centrelines by thickness, mitre/butt joins at junctions, opening cut-outs (2D footprints + 3D extrusion parameters).
* Room faces: planar-graph face extraction (half-edge traversal) → room boundary at wall faces (finish line); `walls`-mode rooms resolved by anchor point-in-face.
* Measurements: room area (net, at finish line), perimeter, min width (via inscribed rectangle / rotating calipers on rectilinear rooms), wall lengths (centreline, inner, outer), opening areas.
* Validation (L4): polygon simplicity, hole containment, wall crossings, rooms unresolved / ambiguous, openings colliding with junctions, furniture overlaps, elements outside plot / buildable envelope.
* Site: plot area, buildable envelope = plot minus per-edge setbacks (edge-wise inward offsets), orientation of edges w.r.t. true north.
* Quantity take-off primitives: wall net volumes and face areas per assembly layer, slab volumes, opening counts — consumed by the construction engine.

## 2. Libraries
* **Shapely 2 (GEOS)** for robust polygon ops (buffer, union, difference, validity).
* **NumPy** for vectorised batch measurements.
* Custom code for the half-edge wall graph, junction mitres and deterministic ordering.
* **OR-Tools CP-SAT** used by the optimization module (not the kernel) — integer model on a grid.

## 3. Numerics & determinism
* Authored inputs are integer mm → exact predicates where possible (orientation, segment intersection on integers via 128-bit-safe Python ints).
* Derived floats rounded to 0.01 mm at the kernel boundary; tolerance `EPS = 0.5 mm` for coincidence in derived geometry.
* All outputs sorted canonically (by entity id, then vertex order starting from lowest-(y, x) vertex, CCW) so results are byte-identical across runs/platforms.
* Pure functions: `derive(model) -> DerivedModel`, memoised by `(model content hash)`; incremental re-derivation by touched ids + their graph neighbourhood.

## 4. Invariant catalogue (property-based tests with Hypothesis)
1. Sum of room areas on a level ≤ footprint area − wall area (equality for fully partitioned plans).
2. Room faces of a closed wall graph partition the interior: no overlaps, union = interior.
3. Moving a joint and moving it back yields the identical derived model.
4. Splitting a wall then merging it yields the original wall (ids aside) and identical derived model.
5. Translating the whole model translates all derived geometry; areas unchanged.
6. Rotating by 90° preserves areas/lengths exactly.
7. Openings never extend past wall ends or overlap (already L3).
8. Python kernel vs TypeScript display geometry agree on shared golden fixtures within 0.5 mm.

## 5. Interfaces (planned)
```python
def derive(model: BuildingModel) -> DerivedModel
def validate_geometry(model: BuildingModel, derived: DerivedModel | None = None) -> ValidationReport
def plan_split_wall(model, wall_id, at: Point2D) -> ChangeSet
def plan_move_joint(model, joint_id, to: Point2D) -> ChangeSet
def plan_merge_walls(model, wall_a, wall_b) -> ChangeSet
def analyze_plot(model) -> PlotAnalysis
def quantities(model, derived) -> QuantitySet
```
All `plan_*` functions return ChangeSets (never mutate), so the command engine handles concurrency, validation and persistence uniformly.
