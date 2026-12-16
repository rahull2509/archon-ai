from __future__ import annotations

import pytest

from archon_cbm import BuildingModel, EntityKind
from archon_cbm.entities import Door, Room, RoomBoundaryMode, RoomFunction, Wall, WallJoint, WallKind
from archon_cbm.primitives import Point2D, Polygon2D
from archon_geometry import (
    JunctionKind,
    calculate_room_area,
    calculate_room_perimeter,
    derive,
    generate_room_boundaries,
    wall_net_volume_m3,
)
from fixtures_helper import build_two_room_house, fid


def test_two_room_house_wall_graph_openings_and_room_topology() -> None:
    model = build_two_room_house()
    derived = derive(model)
    lvl_id = fid(EntityKind.LEVEL, 1)
    dl = derived.levels[lvl_id]

    # Junction classifications: 4 corners = L, 2 shared partition joints = T
    kinds = {j.kind for j in dl.wall_graph.junctions.values()}
    assert kinds == {JunctionKind.L, JunctionKind.T}
    assert dl.wall_graph.is_connected

    # Exact finish-line areas:
    # Each 5000 x 8000 room bounded by 200mm exterior (100mm inside) and 100mm partition (50mm inside):
    # Inner width = 5000 - 100 - 50 = 4850 mm; Inner height = 8000 - 100 - 100 = 7800 mm
    # Expected net area = 4850 * 7800 = 37,830,000 mm^2 = 37.83 m^2
    living_id = fid(EntityKind.ROOM, 1)
    bedroom_id = fid(EntityKind.ROOM, 2)
    assert calculate_room_area(model, living_id, derived=derived) == pytest.approx(37_830_000.0, abs=1.0)
    assert calculate_room_area(model, bedroom_id, derived=derived) == pytest.approx(37_830_000.0, abs=1.0)
    assert calculate_room_perimeter(model, living_id, derived=derived) == pytest.approx(
        2 * (4850 + 7800), abs=1.0
    )

    # Adjacency & door connectivity
    assert dl.rooms[living_id].adjacent_room_ids == (bedroom_id,)
    assert dl.rooms[living_id].connected_room_ids == (bedroom_id,)
    assert dl.room_adjacency.shared_walls[(living_id, bedroom_id)] == (fid(EntityKind.WALL, 7),)

    # Wall segmentation around the 900mm door centred at 4000mm on 8000mm partition wall
    spans = dl.wall_spans[fid(EntityKind.WALL, 7)]
    assert [(s.kind, s.start_offset_mm, s.end_offset_mm) for s in spans] == [
        ("solid", 0.0, 3550.0),
        ("door", 3550.0, 4450.0),
        ("solid", 4450.0, 8000.0),
    ]
    assert dl.openings[fid(EntityKind.DOOR, 1)].swing_clearance is not None
    assert dl.opening_junction_collisions == ()

    # Net wall volume: 8m x 0.1m x 3m = 2.4 m^3 minus 0.9m x 2.1m x 0.1m = 0.189 m^3 -> 2.211 m^3
    assert wall_net_volume_m3(model, fid(EntityKind.WALL, 7), derived=derived) == pytest.approx(2.211)


def test_courtyard_donut_and_dangling_stub_wall_room_extraction() -> None:
    model = build_two_room_house()
    lvl_id = fid(EntityKind.LEVEL, 1)
    data = model.model_dump(mode="json")
    # Remove interior partition + door -> single 10m x 8m hall
    del data["walls"][fid(EntityKind.WALL, 7)]
    del data["doors"][fid(EntityKind.DOOR, 1)]
    del data["rooms"][fid(EntityKind.ROOM, 2)]

    # Add a 2m x 2m inner courtyard loop inside the hall + a 1m dangling stub wall
    ox, oy = 2000, 3000
    courtyard_pts = {
        20: (ox + 4000, oy + 3000),
        21: (ox + 6000, oy + 3000),
        22: (ox + 6000, oy + 5000),
        23: (ox + 4000, oy + 5000),
        24: (ox + 2000, oy + 0),  # stub start on bottom? Use interior stub from courtyard corner
        25: (ox + 4000, oy + 2000),
    }
    for n, (x, y) in courtyard_pts.items():
        if n == 24:
            continue
        jid = fid(EntityKind.WALL_JOINT, n)
        data["wall_joints"][jid] = WallJoint(id=jid, level_id=lvl_id, position=Point2D(x=x, y=y)).model_dump(
            mode="json"
        )

    for w_n, (s, e) in [(20, (20, 21)), (21, (21, 22)), (22, (22, 23)), (23, (23, 20)), (24, (20, 25))]:
        wid = fid(EntityKind.WALL, w_n)
        data["walls"][wid] = Wall(
            id=wid,
            level_id=lvl_id,
            start_joint_id=fid(EntityKind.WALL_JOINT, s),
            end_joint_id=fid(EntityKind.WALL_JOINT, e),
            kind=WallKind.INTERIOR,
            thickness_mm=100,
        ).model_dump(mode="json")

    # Add courtyard room + manual zone
    court_id = fid(EntityKind.ROOM, 20)
    data["rooms"][court_id] = Room(
        id=court_id,
        level_id=lvl_id,
        name="Courtyard",
        function=RoomFunction.OTHER,
        boundary_mode=RoomBoundaryMode.WALLS,
        anchor=Point2D(x=ox + 5000, y=oy + 4000),
    ).model_dump(mode="json")
    # Move living anchor clear of courtyard
    data["rooms"][fid(EntityKind.ROOM, 1)]["anchor"] = {"x": ox + 1500, "y": oy + 4000}

    m = BuildingModel.model_validate(data)
    faces = generate_room_boundaries(m, lvl_id)
    assert len(faces) == 2

    derived = derive(m)
    dl = derived.levels[lvl_id]
    # Courtyard inner net area = (2000 - 100) * (2000 - 100) = 3,610,000 mm^2
    assert dl.rooms[court_id].area_mm2 == pytest.approx(3_610_000.0, abs=5.0)
    # Outer hall has 1 hole (the courtyard)
    assert len(dl.rooms[fid(EntityKind.ROOM, 1)].net_rings[1]) == 1


def test_manual_room_topology_and_boundary() -> None:
    model = build_two_room_house()
    lvl_id = fid(EntityKind.LEVEL, 1)
    data = model.model_dump(mode="json")
    manual_id = fid(EntityKind.ROOM, 30)
    data["rooms"][manual_id] = Room(
        id=manual_id,
        level_id=lvl_id,
        name="Patio",
        function=RoomFunction.TERRACE,
        boundary_mode=RoomBoundaryMode.MANUAL,
        boundary=Polygon2D.from_coords([(12500, 3000), (14500, 3000), (14500, 7000), (12500, 7000)]),
    ).model_dump(mode="json")
    m = BuildingModel.model_validate(data)
    assert calculate_room_area(m, manual_id) == pytest.approx(8_000_000.0)
    assert calculate_room_perimeter(m, manual_id) == pytest.approx(12_000.0)


def test_opening_junction_collision_detected() -> None:
    model = build_two_room_house()
    data = model.model_dump(mode="json")
    # Wall 7 starts at joint 2 where exterior walls (200mm thick -> 100mm clearance) connect.
    # Place a 900mm door centred at 470mm -> starts at 20mm (< 100mm junction clearance)!
    data["doors"][fid(EntityKind.DOOR, 1)] = Door(
        id=fid(EntityKind.DOOR, 1),
        wall_id=fid(EntityKind.WALL, 7),
        center_offset_mm=470,
        width_mm=900,
        height_mm=2100,
    ).model_dump(mode="json")
    m = BuildingModel.model_validate(data)
    dl = derive(m).levels[fid(EntityKind.LEVEL, 1)]
    assert len(dl.opening_junction_collisions) == 1
    assert dl.opening_junction_collisions[0].opening_id == fid(EntityKind.DOOR, 1)
