from __future__ import annotations

import pytest

from archon_cbm import BuildingModel, EntityKind, apply_changeset, content_hash, invert_changeset
from archon_cbm.entities import (
    FurnitureItem,
    RoomBoundaryMode,
    RoomFunction,
    Wall,
    WallJoint,
    WallKind,
)
from archon_cbm.primitives import Point2D, Size3D
from archon_geometry import (
    GeometryCache,
    GeometryIssueCode,
    GeometryOperationError,
    create_room,
    create_wall,
    delete_wall,
    derive,
    derive_incremental,
    detect_collisions,
    merge_walls,
    move_joint,
    move_wall,
    split_wall,
    validate_geometry,
)
from fixtures_helper import build_grid_building, build_two_room_house, fid


def _assert_roundtrip_undo(model: BuildingModel, cs) -> BuildingModel:
    h0 = content_hash(model)
    m1 = apply_changeset(model, cs)
    undo = invert_changeset(cs, changeset_id=f"undo-{cs.changeset_id}")
    m2 = apply_changeset(m1, undo)
    assert content_hash(m2) == h0
    return m1


def test_split_and_merge_wall_preserve_openings_and_undo_exact_hash() -> None:
    model = build_two_room_house()
    lvl_id = fid(EntityKind.LEVEL, 1)
    # Wall 7 runs (7000, 3000) -> (7000, 11000) with door at offset 4000 (width 900 -> [3550, 4450])
    # Splitting through the door must fail explicitly
    with pytest.raises(GeometryOperationError) as exc_info:
        split_wall(model, wall_id=fid(EntityKind.WALL, 7), at=Point2D(x=7000, y=7000))
    assert exc_info.value.code == "SPLIT_INTERSECTS_OPENING"

    # Splitting cleanly at y=5000 (offset 2000) keeps door on part 2 with new offset 2000
    cs_split = split_wall(
        model,
        wall_id=fid(EntityKind.WALL, 7),
        at=Point2D(x=7000, y=5000),
        new_joint_id=fid(EntityKind.WALL_JOINT, 50),
        new_wall_id=fid(EntityKind.WALL, 50),
    )
    m_split = _assert_roundtrip_undo(model, cs_split)
    assert m_split.doors[fid(EntityKind.DOOR, 1)].wall_id == fid(EntityKind.WALL, 50)
    assert m_split.doors[fid(EntityKind.DOOR, 1)].center_offset_mm == 2000
    assert validate_geometry(m_split).ok

    # Merge back -> door returns to wall 7 at offset 4000, derived room areas identical!
    cs_merge = merge_walls(m_split, wall_a_id=fid(EntityKind.WALL, 7), wall_b_id=fid(EntityKind.WALL, 50))
    m_merged = _assert_roundtrip_undo(m_split, cs_merge)
    assert m_merged.doors[fid(EntityKind.DOOR, 1)].wall_id == fid(EntityKind.WALL, 7)
    assert m_merged.doors[fid(EntityKind.DOOR, 1)].center_offset_mm == 4000
    assert derive(m_merged).levels[lvl_id].rooms[fid(EntityKind.ROOM, 1)].area_mm2 == (
        derive(model).levels[lvl_id].rooms[fid(EntityKind.ROOM, 1)].area_mm2
    )


def test_create_move_delete_wall_and_create_room_operations() -> None:
    model = build_two_room_house()
    lvl_id = fid(EntityKind.LEVEL, 1)

    # Crossing existing wall is rejected without silent repair
    with pytest.raises(GeometryOperationError) as cross_err:
        create_wall(
            model,
            level_id=lvl_id,
            start=Point2D(x=4000, y=6000),
            end=Point2D(x=9000, y=6000),
        )
    assert cross_err.value.code == "WALL_INTERSECTION"

    # Create a valid porch wing outside right wall: (12000,3000)->(14000,3000)->(14000,7000)->(12000,7000)
    # First split right wall (wall 3: (12000,3000)->(12000,11000)) at (12000,7000)
    m1 = _assert_roundtrip_undo(
        model,
        split_wall(model, wall_id=fid(EntityKind.WALL, 3), at=Point2D(x=12000, y=7000)),
    )
    m2 = _assert_roundtrip_undo(
        m1,
        create_wall(m1, level_id=lvl_id, start=Point2D(x=12000, y=3000), end=Point2D(x=14000, y=3000)),
    )
    m3 = _assert_roundtrip_undo(
        m2,
        create_wall(m2, level_id=lvl_id, start=Point2D(x=14000, y=3000), end=Point2D(x=14000, y=7000)),
    )
    m4 = _assert_roundtrip_undo(
        m3,
        create_wall(m3, level_id=lvl_id, start=Point2D(x=14000, y=7000), end=Point2D(x=12000, y=7000)),
    )

    # Create room in the newly enclosed porch
    cs_room = create_room(
        m4,
        level_id=lvl_id,
        name="Porch",
        function=RoomFunction.BALCONY,
        boundary_mode=RoomBoundaryMode.WALLS,
        anchor=Point2D(x=13000, y=5000),
    )
    m5 = _assert_roundtrip_undo(m4, cs_room)
    assert validate_geometry(m5).ok

    # Creating walls-mode room outside closed wall faces fails explicitly
    with pytest.raises(GeometryOperationError) as unclosed_err:
        create_room(
            m5,
            level_id=lvl_id,
            name="Nowhere",
            function=RoomFunction.OTHER,
            boundary_mode=RoomBoundaryMode.WALLS,
            anchor=Point2D(x=500, y=500),
        )
    assert unclosed_err.value.code == "ROOM_UNCLOSED"

    # Move partition wall right by +500 mm (updates living & bedroom areas)
    cs_move = move_wall(model, wall_id=fid(EntityKind.WALL, 7), dx_mm=500, dy_mm=0)
    m_moved = _assert_roundtrip_undo(model, cs_move)
    assert m_moved.wall_joints[fid(EntityKind.WALL_JOINT, 2)].position.x == 7500
    assert validate_geometry(m_moved).ok

    # Move joint directly
    cs_mj = move_joint(model, joint_id=fid(EntityKind.WALL_JOINT, 4), to=Point2D(x=12500, y=11000))
    _assert_roundtrip_undo(model, cs_mj)

    # Delete wall with door refused unless cascade_openings=True
    with pytest.raises(GeometryOperationError) as del_err:
        delete_wall(model, wall_id=fid(EntityKind.WALL, 7))
    assert del_err.value.code == "WALL_HAS_OPENINGS"

    cs_del = delete_wall(model, wall_id=fid(EntityKind.WALL, 7), cascade_openings=True)
    m_del = _assert_roundtrip_undo(model, cs_del)
    assert fid(EntityKind.WALL, 7) not in m_del.walls
    assert fid(EntityKind.DOOR, 1) not in m_del.doors


def test_l4_validation_detects_all_geometric_violations() -> None:
    model = build_two_room_house()
    assert validate_geometry(model).ok

    lvl_id = fid(EntityKind.LEVEL, 1)

    # 1. Crossing walls + disconnected wall component + wall outside plot
    data = model.model_dump(mode="json")
    for n, pos in [(80, (4000, 6000)), (81, (9000, 6000)), (82, (16000, 5000)), (83, (18000, 5000))]:
        jid = fid(EntityKind.WALL_JOINT, n)
        data["wall_joints"][jid] = WallJoint(
            id=jid, level_id=lvl_id, position=Point2D(x=pos[0], y=pos[1])
        ).model_dump(mode="json")
    data["walls"][fid(EntityKind.WALL, 80)] = Wall(
        id=fid(EntityKind.WALL, 80),
        level_id=lvl_id,
        start_joint_id=fid(EntityKind.WALL_JOINT, 80),
        end_joint_id=fid(EntityKind.WALL_JOINT, 81),
        kind=WallKind.PARTITION,
        thickness_mm=100,
    ).model_dump(mode="json")
    data["walls"][fid(EntityKind.WALL, 81)] = Wall(
        id=fid(EntityKind.WALL, 81),
        level_id=lvl_id,
        start_joint_id=fid(EntityKind.WALL_JOINT, 82),
        end_joint_id=fid(EntityKind.WALL_JOINT, 83),
        kind=WallKind.BOUNDARY,
        thickness_mm=100,
    ).model_dump(mode="json")
    # 2. Overlapping furniture colliding with each other & wall
    f1 = fid(EntityKind.FURNITURE, 1)
    f2 = fid(EntityKind.FURNITURE, 2)
    data["furniture"][f1] = FurnitureItem(
        id=f1,
        level_id=lvl_id,
        catalog_key="sofa.3seat",
        position=Point2D(x=4500, y=5000),
        size=Size3D(width_mm=2000, depth_mm=900, height_mm=850),
    ).model_dump(mode="json")
    data["furniture"][f2] = FurnitureItem(
        id=f2,
        level_id=lvl_id,
        catalog_key="table.coffee",
        position=Point2D(x=4600, y=5000),
        size=Size3D(width_mm=1000, depth_mm=600, height_mm=450),
    ).model_dump(mode="json")
    # 3. Unclosed room anchor
    data["rooms"][fid(EntityKind.ROOM, 1)]["anchor"] = {"x": 500, "y": 500}

    bad_model = BuildingModel.model_validate(data)
    report = validate_geometry(bad_model)
    assert not report.ok
    codes = report.codes()
    assert {
        GeometryIssueCode.WALL_INTERSECTION,
        GeometryIssueCode.WALL_GRAPH_DISCONNECTED,
        GeometryIssueCode.ELEMENT_OUTSIDE_PLOT,
        GeometryIssueCode.ROOM_UNCLOSED,
        GeometryIssueCode.GEOMETRY_OVERLAP,
    } <= codes
    assert len(detect_collisions(bad_model, level_id=lvl_id)) >= 1


def test_incremental_derivation_and_lru_cache() -> None:
    model = build_grid_building(num_levels=3, cols=2, rows=2, add_furniture=False)
    cache = GeometryCache(max_entries=4)
    d0 = cache.get_or_derive(model)
    assert cache.misses == 1
    assert cache.hits == 0
    d0_again = cache.get_or_derive(model)
    assert d0_again is d0
    assert cache.hits == 1

    # Move a wall on Level 0 only -> only Level 0 is recomputed; Levels 1 & 2 object-reused!
    lvl0 = fid(EntityKind.LEVEL, 1)
    lvl1 = fid(EntityKind.LEVEL, 2)
    lvl2 = fid(EntityKind.LEVEL, 3)
    target_wall = next(
        w.id for w in model.walls.values() if w.level_id == lvl0 and w.kind is WallKind.INTERIOR
    )
    # Move one joint of an interior wall slightly
    j_id = model.walls[target_wall].start_joint_id
    j = model.wall_joints[j_id]
    # Pick a corner joint of level 0 to avoid breaking collinearity
    corner_j = next(
        j0
        for j0 in model.wall_joints.values()
        if j0.level_id == lvl0 and j0.position == Point2D(x=2000, y=2000)
    )
    _ = j
    cs = move_joint(model, joint_id=corner_j.id, to=Point2D(x=1800, y=1800))
    m1, d1, recomputed = derive_incremental(model, d0, cs)
    assert recomputed == {lvl0}
    assert d1.levels[lvl1] is d0.levels[lvl1]
    assert d1.levels[lvl2] is d0.levels[lvl2]
    assert d1.content_hash == derive(m1).content_hash
