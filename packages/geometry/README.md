# archon-geometry — Deterministic Computational Geometry Kernel

Pure-Python + Shapely 2 (GEOS) + NumPy geometry kernel operating directly over `archon-cbm` (`BuildingModel` & `ChangeSet`). Zero LLM dependencies, zero I/O, zero silent geometry repair.

## Key APIs
- `derive(model)` / `derive_incremental(prev_model, prev_derived, changeset)` / `GeometryCache`
- `analyze_plot(model)`
- `validate_geometry(model)` / `detect_collisions(model)`
- `generate_room_boundaries(model, level_id)` / `calculate_room_area(model, room_id)` / `calculate_room_perimeter(model, room_id)`
- Pure ChangeSet planners: `create_wall`, `move_wall`, `move_joint`, `split_wall`, `merge_walls`, `delete_wall`, `create_room`

See [`docs/GEOMETRY_ENGINE.md`](../../docs/GEOMETRY_ENGINE.md) for invariants and measured benchmarks.
