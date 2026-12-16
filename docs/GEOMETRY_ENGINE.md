# ARCHON AI — Geometry Engine

> Status: **Phase 2 Implemented & Verified** in [`packages/geometry`](../packages/geometry/src/archon_geometry) (`archon-geometry`).
> Golden fixture: [`fixtures/geometry/two_room_house.golden.json`](../fixtures/geometry/two_room_house.golden.json).

## 1. Responsibilities
The geometry kernel is the **sole deterministic authority** for computed geometry (zero LLM dependency, no silent repair):

* **Primitives** (`primitives.py`): `Point3D`, `Vec2D`, `Vec3D`, `Segment2D` (exact arbitrary-precision integer `orient2d` & 5-way `intersect_segments`), `Ray2D`, `BBox2D`, `Transform2D` (exact integer translate & 90° rotations), polygon simplicity/area/perimeter/min-width, canonical ring ordering (CCW outer from lowest `(y, x)`, CW holes sorted, 0.01 mm boundary rounding).
* **Site & Plot** (`plot.py`): `analyze_plot` — area, perimeter, edge compass bearings relative to `true_north_deg`, road edges, and edge-wise inward setback clipping for the buildable envelope.
* **Wall Graph & Solids** (`walls.py`): `build_wall_graph` (CCW angle-sorted incidence, junction classification `ORPHAN/END/STRAIGHT/L/T/X/STAR`, connected components), `compute_wall_geometries` (offset faces + mitred corner joins including joint-core vertices so T/X/L junctions tile with zero gaps, capped by `MITRE_LIMIT_FACTOR = 2.5`), `detect_wall_intersections` (`STRtree`-accelerated exact integer checks), `extend_segment_to_line`, `trim_segment_at`.
* **Openings** (`openings.py`): `derive_openings` — 2D footprints, 12-segment deterministic door swing clearance polygons, junction clearance collision detection, and `WallSpan` solid/door/window wall segmentation.
* **Room Topology** (`rooms.py`): `extract_wall_faces` (leaf-pruned half-edge planar face traversal with nested courtyard hole subtraction + wall-footprint subtraction for exact net finish-line boundaries), `derive_rooms_and_adjacency` (resolving `walls`-mode anchors and `manual`-mode polygons, shared-wall adjacency graph, and door-connectivity graph).
* **Spatial Index & Collisions** (`spatial.py`): `LevelSpatialIndex` backed by `shapely.STRtree` + `detect_level_collisions` across walls, rooms, openings, furniture, and columns.
* **Validation (L4)** (`validation.py`): `validate_geometry` combining CBM L3 `validate_integrity` with L4 checks (`PLOT_SELF_INTERSECTING`, `WALL_INTERSECTION`, `WALL_OVERLAP`, `WALL_GRAPH_DISCONNECTED`, `ELEMENT_OUTSIDE_PLOT`, `ROOM_UNCLOSED`, `ROOM_ANCHOR_AMBIGUOUS`, `POLYGON_SELF_INTERSECTING`, `OPENING_JUNCTION_COLLISION`, `GEOMETRY_OVERLAP`).
* **Typed Operations & ChangeSets** (`operations.py`): pure CBM ChangeSet planners (`create_wall`, `move_wall`, `move_joint`, `split_wall`, `merge_walls`, `delete_wall`, `create_room`) + typed query APIs (`calculate_room_area`, `calculate_room_perimeter`, `generate_room_boundaries`, `detect_collisions`, `wall_net_volume_m3`).
* **Caching & Incremental Derivation** (`engine.py`): `derive`, `derive_level`, `derive_incremental` (recomputes only levels touched by a `ChangeSet`), and `GeometryCache` (LRU keyed by `content_hash`).

## 2. Numerics & determinism
* Authored inputs are strict integer mm (from `archon_cbm`); orientation, collinearity, and segment intersections use Python arbitrary-precision integers (zero floating-point drift).
* Derived floats rounded to 0.01 mm (`DERIVED_ROUND_DECIMALS = 2`) at the kernel boundary; `DERIVED_EPS_MM = 0.5 mm`.
* All outputs are canonically sorted by entity id / lowest `(y, x)` vertex so repeated runs produce byte-identical results.

## 3. Verified invariants (Hypothesis property-based suite)
1. **Exact area conservation**: On randomized `cols × rows` grids with arbitrary dimensions and wall thicknesses, `sum(room net areas) + area(union(wall footprints)) == gross building footprint area` (caught and fixed T-junction core notch via 6-vertex joint-core wall footprints!).
2. **Translation invariance**: Arbitrary integer `(dx, dy)` translation preserves all room areas and perimeters.
3. **90° rotation invariance**: Exact integer 90° rotation preserves all room areas and perimeters.
4. **Move-and-undo round-trip**: `apply_changeset(move_joint)` followed by `invert_changeset` restores the exact original `content_hash` and derived room areas.
5. **Split-then-merge equivalence**: Splitting a wall (with opening remapping) then merging it back preserves derived room areas and opening placement.
6. **Golden fixture parity**: [`fixtures/geometry/two_room_house.golden.json`](../fixtures/geometry/two_room_house.golden.json) pins plot, buildable envelope, room net rings, areas, perimeters, min widths, and adjacency for future TypeScript parity.

## 4. Performance benchmarks (measured 2026-12-16)
Hardware: local Windows Python 3.12.2, Shapely 2.2.0 (GEOS), NumPy 2.5.5.
Model: 6-level grid building (**2,160 entities**: 432 joints, 762 walls, 336 rooms, 294 doors, 336 furniture items).

| Operation | Measured Time | Notes |
|---|---|---|
| Full 6-level `derive(model)` | **666.6 ms** | ~111 ms/level (under 200 ms/level budget) |
| Full L3 + L4 `validate_geometry(model)` | **15.8 ms** | 0 errors, all 6 levels checked |
| `STRtree` `query_bbox` (Level 0) | **0.188 ms** | 30 intersecting entities returned |
| Single-level `derive_incremental(cs)` | **119.1 ms** | **5.60× speedup**; 5 untouched levels reused |
