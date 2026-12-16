from __future__ import annotations

import json
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from shapely.ops import unary_union

from archon_cbm import BuildingModel, EntityKind, apply_changeset, content_hash, invert_changeset
from archon_cbm.primitives import Point2D
from archon_geometry import (
    Transform2D,
    analyze_plot,
    derive,
    merge_walls,
    move_joint,
    split_wall,
    validate_geometry,
)
from fixtures_helper import build_grid_building, build_two_room_house, fid

GOLDEN_PATH = Path(__file__).resolve().parents[3] / "fixtures" / "geometry" / "two_room_house.golden.json"


def _transform_model_exact(model: BuildingModel, fn) -> BuildingModel:
    """Apply an exact integer Point2D transform to all coordinates in ``model``."""
    data = model.model_dump(mode="json")
    plot_outer = [fn(Point2D(**p)).model_dump() for p in data["site"]["plot"]["boundary"]["outer"]]
    data["site"]["plot"]["boundary"]["outer"] = plot_outer
    for j in data["wall_joints"].values():
        j["position"] = fn(Point2D(**j["position"])).model_dump()
    for r in data["rooms"].values():
        if r.get("anchor") is not None:
            r["anchor"] = fn(Point2D(**r["anchor"])).model_dump()
    for f in data["furniture"].values():
        f["position"] = fn(Point2D(**f["position"])).model_dump()
    return BuildingModel.model_validate(data)


@settings(max_examples=25, deadline=None)
@given(
    cols=st.integers(min_value=1, max_value=4),
    rows=st.integers(min_value=1, max_value=4),
    cell_w=st.integers(min_value=2500, max_value=6000),
    cell_h=st.integers(min_value=2500, max_value=6000),
    thickness=st.sampled_from([100, 150, 200, 230]),
)
def test_property_area_conservation_on_randomized_grids(
    cols: int, rows: int, cell_w: int, cell_h: int, thickness: int
) -> None:
    """Invariant 1 & 2: Sum of net room areas + wall footprint union == outer building footprint."""
    model = build_grid_building(
        num_levels=1,
        cols=cols,
        rows=rows,
        cell_w=cell_w,
        cell_h=cell_h,
        wall_thickness=thickness,
        add_furniture=False,
    )
    derived = derive(model)
    dl = derived.levels[fid(EntityKind.LEVEL, 1)]
    assert len(dl.rooms) == cols * rows
    assert validate_geometry(model, derived=derived).ok

    sum_rooms = sum(r.area_mm2 for r in dl.rooms.values())
    walls_union = unary_union([wg.footprint for wg in dl.walls.values()])
    outer_w = cols * cell_w + thickness
    outer_h = rows * cell_h + thickness
    expected_gross = float(outer_w * outer_h)
    assert sum_rooms + walls_union.area == pytest.approx(expected_gross, rel=1e-4, abs=10.0)


@settings(max_examples=20, deadline=None)
@given(
    dx=st.integers(min_value=-50_000, max_value=50_000),
    dy=st.integers(min_value=-50_000, max_value=50_000),
)
def test_property_translation_and_90deg_rotation_invariance(dx: int, dy: int) -> None:
    """Invariants 5 & 6: Translation and exact 90-deg rotation preserve room areas and perimeters."""
    base = build_two_room_house()
    d_base = derive(base)
    lvl_id = fid(EntityKind.LEVEL, 1)

    translated = _transform_model_exact(base, lambda p: Transform2D.translate_point_exact(p, dx, dy))
    d_trans = derive(translated)

    rotated = _transform_model_exact(base, Transform2D.rotate_point_90_ccw)
    d_rot = derive(rotated)

    for rid, rt in d_base.levels[lvl_id].rooms.items():
        assert d_trans.levels[lvl_id].rooms[rid].area_mm2 == pytest.approx(rt.area_mm2, abs=0.5)
        assert d_trans.levels[lvl_id].rooms[rid].perimeter_mm == pytest.approx(rt.perimeter_mm, abs=0.5)
        assert d_rot.levels[lvl_id].rooms[rid].area_mm2 == pytest.approx(rt.area_mm2, abs=0.5)
        assert d_rot.levels[lvl_id].rooms[rid].perimeter_mm == pytest.approx(rt.perimeter_mm, abs=0.5)


@settings(max_examples=20, deadline=None)
@given(
    dx=st.integers(min_value=-800, max_value=800).filter(lambda v: v != 0),
    dy=st.integers(min_value=-800, max_value=800),
)
def test_property_move_joint_and_undo_restores_exact_hash_and_derived(dx: int, dy: int) -> None:
    """Invariant 3: Moving a joint and undoing restores exact content_hash and derived geometry."""
    base = build_two_room_house()
    d0 = derive(base)
    j4_id = fid(EntityKind.WALL_JOINT, 4)
    p0 = base.wall_joints[j4_id].position

    cs = move_joint(base, joint_id=j4_id, to=Point2D(x=p0.x + dx, y=p0.y + dy))
    m1 = apply_changeset(base, cs)
    m2 = apply_changeset(m1, invert_changeset(cs, changeset_id="undo-prop"))

    assert content_hash(m2) == content_hash(base)
    d2 = derive(m2)
    lvl_id = fid(EntityKind.LEVEL, 1)
    assert d2.levels[lvl_id].rooms[fid(EntityKind.ROOM, 2)].area_mm2 == (
        d0.levels[lvl_id].rooms[fid(EntityKind.ROOM, 2)].area_mm2
    )


@settings(max_examples=15, deadline=None)
@given(split_y=st.integers(min_value=3500, max_value=6200))
def test_property_split_then_merge_wall_preserves_derived_model(split_y: int) -> None:
    """Invariant 4: Splitting a wall then merging it yields identical derived areas & perimeters."""
    base = build_two_room_house()
    d0 = derive(base)
    lvl_id = fid(EntityKind.LEVEL, 1)
    w7_id = fid(EntityKind.WALL, 7)

    cs_split = split_wall(
        base,
        wall_id=w7_id,
        at=Point2D(x=7000, y=split_y),
        new_joint_id=fid(EntityKind.WALL_JOINT, 70),
        new_wall_id=fid(EntityKind.WALL, 70),
    )
    m_split = apply_changeset(base, cs_split)
    cs_merge = merge_walls(m_split, wall_a_id=w7_id, wall_b_id=fid(EntityKind.WALL, 70))
    m_merged = apply_changeset(m_split, cs_merge)

    d_merged = derive(m_merged)
    for rid in d0.levels[lvl_id].rooms:
        assert d_merged.levels[lvl_id].rooms[rid].area_mm2 == pytest.approx(
            d0.levels[lvl_id].rooms[rid].area_mm2, abs=0.5
        )


def test_golden_fixture_and_repeated_run_determinism() -> None:
    """Golden geometry fixture contract (shared for future Python <-> TypeScript parity)."""
    model = build_two_room_house()
    d1 = derive(model)
    d2 = derive(model)
    assert d1.content_hash == d2.content_hash

    lvl_id = fid(EntityKind.LEVEL, 1)
    dl = d1.levels[lvl_id]
    plot = analyze_plot(model)

    actual = {
        "schema_version": model.schema_version,
        "content_hash": d1.content_hash,
        "plot": {
            "area_mm2": plot.area_mm2,
            "perimeter_mm": plot.perimeter_mm,
            "buildable_area_mm2": plot.buildable_area_mm2,
            "buildable_outer_ring": [list(p) for p in plot.buildable_rings[0]],
        },
        "rooms": {
            rid: {
                "area_mm2": rt.area_mm2,
                "perimeter_mm": rt.perimeter_mm,
                "min_width_mm": rt.min_width_mm,
                "adjacent_room_ids": list(rt.adjacent_room_ids),
                "connected_room_ids": list(rt.connected_room_ids),
                "net_outer_ring": [list(p) for p in rt.net_rings[0]],
            }
            for rid, rt in sorted(dl.rooms.items())
        },
        "wall_count": len(dl.walls),
        "opening_count": len(dl.openings),
    }

    expected = json.loads(GOLDEN_PATH.read_text(encoding="utf-8"))
    assert actual == expected
