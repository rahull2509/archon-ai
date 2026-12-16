"""Performance benchmarks for large multi-floor models (2,000+ entities) and incremental updates."""

from __future__ import annotations

import time

from archon_cbm import EntityKind
from archon_cbm.primitives import Point2D
from archon_geometry import (
    BBox2D,
    derive,
    derive_incremental,
    move_joint,
    validate_geometry,
)
from fixtures_helper import build_grid_building, fid


def test_benchmark_large_multifloor_model_and_incremental_recompute() -> None:
    # 6 levels x (8x7 grid: 56 rooms, 127 walls, 72 joints, 49 doors, 56 furniture) = 2,160+ entities
    model = build_grid_building(num_levels=6, cols=8, rows=7, add_furniture=True)
    total_entities = (
        len(model.wall_joints) + len(model.walls) + len(model.rooms) + len(model.doors) + len(model.furniture)
    )
    assert total_entities >= 2_000

    t0 = time.perf_counter()
    derived = derive(model)
    full_derive_ms = (time.perf_counter() - t0) * 1000.0

    t1 = time.perf_counter()
    report = validate_geometry(model, derived=derived)
    validate_ms = (time.perf_counter() - t1) * 1000.0
    assert report.ok

    # STRtree spatial query latency on level 0
    lvl0 = fid(EntityKind.LEVEL, 1)
    t2 = time.perf_counter()
    hits = derived.levels[lvl0].spatial_index.query_bbox(BBox2D(2000.0, 2000.0, 10000.0, 10000.0))
    query_ms = (time.perf_counter() - t2) * 1000.0
    assert len(hits) > 0

    # Incremental recomputation touching ONLY level 0 (6x less work than full model)
    corner_j = next(
        j for j in model.wall_joints.values() if j.level_id == lvl0 and j.position == Point2D(x=2000, y=2000)
    )
    cs = move_joint(model, joint_id=corner_j.id, to=Point2D(x=1900, y=1900))
    t3 = time.perf_counter()
    _m1, d1, recomputed = derive_incremental(model, derived, cs)
    inc_ms = (time.perf_counter() - t3) * 1000.0

    assert recomputed == {lvl0}
    assert len(d1.levels) == 6
    # Generous CI-safe upper bounds while proving fast deterministic performance
    assert full_derive_ms < 5_000.0, f"Full derive took {full_derive_ms:.1f} ms"
    assert validate_ms < 2_000.0, f"Validation took {validate_ms:.1f} ms"
    assert query_ms < 50.0, f"STRtree query took {query_ms:.2f} ms"
    assert inc_ms < full_derive_ms, (
        f"Incremental ({inc_ms:.1f} ms) should beat full ({full_derive_ms:.1f} ms)"
    )
