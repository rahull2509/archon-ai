# archon-cbm — Canonical Building Model (schema v1.0.0)

The authoritative, versioned representation of an ARCHON design. Pure Python (Pydantic v2), no I/O.

```python
from archon_cbm import apply_changeset, invert_changeset, make_changeset, validate_integrity, content_hash

report = validate_integrity(model)          # cross-entity checks → ValidationReport (deterministic)
cs = make_changeset(model, candidate, changeset_id="…", summary="AI layout A")
new_model = apply_changeset(model, cs)      # pure; checks base revision + per-entity before-state
undo = invert_changeset(cs, changeset_id="…")
assert content_hash(apply_changeset(new_model, undo)) == content_hash(model)
```

| Module | Contents |
|---|---|
| `ids` | `<kind>_<ULID>` ids, `EntityKind` prefixes |
| `primitives` | integer-mm `Point2D`, `Polygon2D` (CCW outer / CW holes), `Polyline2D`, unit-typed scalars |
| `entities` | Site, Plot, Building, Level, WallJoint, Wall, WallAssembly, Door, Window, Staircase, Column, Beam, Slab, Roof, Room, FurnitureItem, Material, Dimension, Constraints |
| `model` | `BuildingModel` root document, canonical collection order |
| `validation` | `validate_integrity` (references, levels, wall graph, openings, stairs, constraints) |
| `changes` | `EntityOp`, `ChangeSet`, `apply_changeset`, `invert_changeset`, `diff_models`, `make_changeset` |
| `serialization` | canonical JSON, `content_hash` |
| `schema_export` | JSON Schema generation / drift check (`python -m archon_cbm.schema_export --out packages/cbm/schema [--check]`) |

Specification: [`docs/BUILDING_MODEL.md`](../../docs/BUILDING_MODEL.md).
