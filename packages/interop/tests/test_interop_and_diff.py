"""Comprehensive unit tests for Phase 8 Interoperability (DXF, IFC4, PDF Sheet) & Visual Diff."""

from __future__ import annotations

import pytest

from archon_cbm import (
    BuildingModel,
    EntityKind,
    ModelMetadata,
    apply_changeset,
    content_hash,
    invert_changeset,
    new_id,
)
from archon_cbm.entities import (
    Building,
    BuildingUse,
    Door,
    DoorKind,
    Level,
    Plot,
    Point2D,
    Room,
    RoomBoundaryMode,
    RoomFunction,
    Site,
    Staircase,
    StairKind,
    Wall,
    WallJoint,
    WallKind,
    Window,
    WindowKind,
)
from archon_cbm.primitives import Polygon2D, Polyline2D
from archon_interop import (
    compute_visual_diff,
    export_model_to_dxf,
    export_model_to_ifc4,
    export_model_to_pdf_sheet,
    import_ifc4_to_changeset,
)


def _sample_model() -> tuple[BuildingModel, str]:
    site_id = new_id(EntityKind.SITE)
    plot_id = new_id(EntityKind.PLOT)
    bld_id = new_id(EntityKind.BUILDING)
    lv0_id = new_id(EntityKind.LEVEL)
    lv1_id = new_id(EntityKind.LEVEL)

    j0 = WallJoint(id=new_id(EntityKind.WALL_JOINT), level_id=lv0_id, position=Point2D(x=0, y=0))
    j1 = WallJoint(id=new_id(EntityKind.WALL_JOINT), level_id=lv0_id, position=Point2D(x=8000, y=0))
    j2 = WallJoint(id=new_id(EntityKind.WALL_JOINT), level_id=lv0_id, position=Point2D(x=8000, y=6000))
    j3 = WallJoint(id=new_id(EntityKind.WALL_JOINT), level_id=lv0_id, position=Point2D(x=0, y=6000))

    w0 = Wall(
        id=new_id(EntityKind.WALL),
        level_id=lv0_id,
        start_joint_id=j0.id,
        end_joint_id=j1.id,
        kind=WallKind.EXTERIOR,
        thickness_mm=250,
    )
    w1 = Wall(
        id=new_id(EntityKind.WALL),
        level_id=lv0_id,
        start_joint_id=j1.id,
        end_joint_id=j2.id,
        kind=WallKind.EXTERIOR,
        thickness_mm=250,
    )
    w2 = Wall(
        id=new_id(EntityKind.WALL),
        level_id=lv0_id,
        start_joint_id=j2.id,
        end_joint_id=j3.id,
        kind=WallKind.EXTERIOR,
        thickness_mm=250,
    )
    w3 = Wall(
        id=new_id(EntityKind.WALL),
        level_id=lv0_id,
        start_joint_id=j3.id,
        end_joint_id=j0.id,
        kind=WallKind.EXTERIOR,
        thickness_mm=250,
    )

    d0 = Door(
        id=new_id(EntityKind.DOOR),
        wall_id=w0.id,
        center_offset_mm=2000,
        width_mm=1000,
        height_mm=2100,
        kind=DoorKind.SINGLE_SWING,
    )
    win0 = Window(
        id=new_id(EntityKind.WINDOW),
        wall_id=w1.id,
        center_offset_mm=3000,
        width_mm=1800,
        height_mm=1400,
        kind=WindowKind.CASEMENT,
    )
    room0 = Room(
        id=new_id(EntityKind.ROOM),
        level_id=lv0_id,
        name="Main Studio",
        function=RoomFunction.LIVING,
        boundary_mode=RoomBoundaryMode.WALLS,
        anchor=Point2D(x=4000, y=3000),
    )
    stair0 = Staircase(
        id=new_id(EntityKind.STAIRCASE),
        base_level_id=lv0_id,
        top_level_id=lv1_id,
        kind=StairKind.STRAIGHT,
        walkline=Polyline2D(points=[Point2D(x=1000, y=1000), Point2D(x=3500, y=1000)]),
        width_mm=1000,
        riser_count=15,
        tread_depth_mm=280,
    )

    model = BuildingModel(
        model_id=new_id(EntityKind.MODEL),
        project_id="prj_interop_test",
        revision=1,
        metadata=ModelMetadata(name="Atelier Loft"),
        site=Site(
            id=site_id,
            name="Urban Site",
            plot=Plot(
                id=plot_id,
                boundary=Polygon2D(
                    outer=[
                        Point2D(x=-1000, y=-1000),
                        Point2D(x=10000, y=-1000),
                        Point2D(x=10000, y=8000),
                        Point2D(x=-1000, y=8000),
                    ]
                ),
            ),
        ),
        buildings={bld_id: Building(id=bld_id, site_id=site_id, name="Main", use=BuildingUse.RESIDENTIAL)},
        levels={
            lv0_id: Level(
                id=lv0_id,
                building_id=bld_id,
                name="Ground Floor",
                index=0,
                elevation_mm=0,
                height_mm=3200,
                default_wall_height_mm=3000,
            ),
            lv1_id: Level(
                id=lv1_id,
                building_id=bld_id,
                name="Upper Floor",
                index=1,
                elevation_mm=3200,
                height_mm=3000,
                default_wall_height_mm=2800,
            ),
        },
        wall_joints={j.id: j for j in (j0, j1, j2, j3)},
        walls={w.id: w for w in (w0, w1, w2, w3)},
        doors={d0.id: d0},
        windows={win0.id: win0},
        rooms={room0.id: room0},
        staircases={stair0.id: stair0},
    )
    return model, lv0_id


def test_dxf_export_contains_cad_layers_and_scaled_entities() -> None:
    model, lv0 = _sample_model()
    dxf_a = export_model_to_dxf(model, level_id=lv0)
    dxf_b = export_model_to_dxf(model, level_id=lv0)
    assert dxf_a == dxf_b
    assert "AC1015" in dxf_a
    assert "$INSUNITS" in dxf_a
    for layer in ("A-PLOT", "A-WALL-EXT", "A-DOOR", "A-WIND", "A-ROOM", "A-STAIR"):
        assert layer in dxf_a
    assert "LWPOLYLINE" in dxf_a
    assert "ARC" in dxf_a
    assert "Main Studio" in dxf_a
    assert "44.6 m2" in dxf_a
    assert dxf_a.strip().endswith("EOF")


def test_ifc4_export_and_roundtrip_import_with_exact_undo() -> None:
    src_model, lv0 = _sample_model()
    ifc_text = export_model_to_ifc4(src_model)
    assert ifc_text.startswith("ISO-10303-21;")
    assert "FILE_SCHEMA(('IFC4'));" in ifc_text
    assert "IFCWALLSTANDARDCASE(" in ifc_text
    assert "IFCDOOR(" in ifc_text
    assert "IFCWINDOW(" in ifc_text
    assert "IFCSPACE(" in ifc_text
    assert "END-ISO-10303-21;" in ifc_text

    # Re-import into empty target model on the same level
    empty_target = src_model.model_copy(
        update={"wall_joints": {}, "walls": {}, "doors": {}, "windows": {}, "rooms": {}, "staircases": {}}
    )
    before_hash = content_hash(empty_target)
    imp = import_ifc4_to_changeset(empty_target, ifc_text=ifc_text, level_id=lv0)
    assert imp.imported_walls == 4
    assert imp.imported_doors == 1
    assert imp.imported_windows == 1
    assert imp.imported_rooms == 1

    applied = apply_changeset(empty_target, imp.changeset)
    assert len(applied.walls) == 4
    assert len(applied.doors) == 1
    assert len(applied.windows) == 1
    assert len(applied.rooms) == 1

    # Exact undo via invert_changeset must restore identical content_hash
    inv = invert_changeset(imp.changeset, changeset_id="undo_ifc4")
    restored = apply_changeset(applied, inv)
    assert content_hash(restored) == before_hash

    with pytest.raises(ValueError, match="ISO-10303-21"):
        import_ifc4_to_changeset(empty_target, ifc_text="NOT AN IFC FILE", level_id=lv0)


def test_pdf_architectural_sheet_contains_valid_pdf14_and_title_block() -> None:
    model, lv0 = _sample_model()
    pdf_bytes = export_model_to_pdf_sheet(
        model,
        level_id=lv0,
        project_name="Skyline Residence",
        approval_status="APPROVED (SCHEMATIC)",
    )
    assert pdf_bytes.startswith(b"%PDF-1.4\n")
    assert b"xref\n" in pdf_bytes
    assert pdf_bytes.endswith(b"%%EOF\n")
    assert b"Skyline Residence" in pdf_bytes
    assert b"APPROVED \\(SCHEMATIC\\)" in pdf_bytes
    assert b"ROOM AREA SCHEDULE" in pdf_bytes
    assert b"Main Studio" in pdf_bytes


def test_visual_diff_tracks_added_modified_removed_and_area_delta() -> None:
    before, lv0 = _sample_model()
    # Modify wall thickness, add a new interior partition wall, and rename room
    wall_id = next(iter(before.walls))
    mod_wall = before.walls[wall_id].model_copy(update={"thickness_mm": 300})
    room_id = next(iter(before.rooms))
    mod_room = before.rooms[room_id].model_copy(update={"name": "Great Room"})

    j_a = WallJoint(id=new_id(EntityKind.WALL_JOINT), level_id=lv0, position=Point2D(x=4000, y=0))
    j_b = WallJoint(id=new_id(EntityKind.WALL_JOINT), level_id=lv0, position=Point2D(x=4000, y=6000))
    w_new = Wall(
        id=new_id(EntityKind.WALL),
        level_id=lv0,
        start_joint_id=j_a.id,
        end_joint_id=j_b.id,
        kind=WallKind.INTERIOR,
        thickness_mm=120,
    )

    after = before.model_copy(
        update={
            "revision": 2,
            "wall_joints": {**before.wall_joints, j_a.id: j_a, j_b.id: j_b},
            "walls": {**before.walls, wall_id: mod_wall, w_new.id: w_new},
            "rooms": {room_id: mod_room},
            "doors": {},  # remove door
        }
    )

    diff = compute_visual_diff(before, after)
    assert diff.from_revision == 1
    assert diff.to_revision == 2
    assert diff.added_count >= 3  # 2 joints + 1 wall
    assert diff.removed_count == 1  # 1 door removed
    assert diff.modified_count == 2  # 1 wall + 1 room modified
    assert diff.wall_count_delta == 1
    added_wall_item = next(i for i in diff.items if i.entity_id == w_new.id)
    assert added_wall_item.geometry_hint["kind"] == "segment"
    assert added_wall_item.geometry_hint["x1"] == 4000
