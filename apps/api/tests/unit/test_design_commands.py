from __future__ import annotations

import pytest

from archon_api.core.errors import ValidationProblemError
from archon_api.modules.design.command_planner import plan_command
from archon_cbm import BuildingModel, EntityKind, apply_changeset, content_hash, invert_changeset, new_id
from archon_cbm.entities import Building, Level, Plot, Site
from archon_cbm.model import ModelMetadata
from archon_cbm.primitives import Polygon2D
from archon_geometry import derive, validate_geometry


def _blank_model() -> tuple[BuildingModel, str]:
    site_id = new_id(EntityKind.SITE)
    plot_id = new_id(EntityKind.PLOT)
    bld_id = new_id(EntityKind.BUILDING)
    lvl_id = new_id(EntityKind.LEVEL)
    m = BuildingModel(
        model_id=new_id(EntityKind.MODEL),
        project_id="00000000-0000-7000-8000-000000000010",
        revision=0,
        metadata=ModelMetadata(name="Studio Test"),
        site=Site(
            id=site_id,
            name="Plot",
            true_north_deg=0.0,
            plot=Plot(
                id=plot_id, boundary=Polygon2D.from_coords([(0, 0), (15000, 0), (15000, 20000), (0, 20000)])
            ),
        ),
        buildings={bld_id: Building(id=bld_id, site_id=site_id, name="B1")},
        levels={
            lvl_id: Level(
                id=lvl_id,
                building_id=bld_id,
                name="Ground",
                index=0,
                elevation_mm=0,
                height_mm=3200,
                default_wall_height_mm=3000,
            )
        },
    )
    return m, lvl_id


def test_command_planner_full_cad_workflow_and_exact_undo() -> None:
    m0, lvl_id = _blank_model()

    # 1. Create rectangle room shell (4 walls in one atomic changeset)
    cs1 = plan_command(
        m0,
        command_type="create_wall_rectangle",
        payload={
            "level_id": lvl_id,
            "start": {"x": 2000, "y": 3000},
            "end": {"x": 12000, "y": 11000},
            "thickness_mm": 200,
        },
        command_id="cmd-rect-1",
    )
    m1 = apply_changeset(m0, cs1)
    assert len(m1.walls) == 4
    assert validate_geometry(m1).ok
    assert content_hash(apply_changeset(m1, invert_changeset(cs1, changeset_id="u1"))) == content_hash(m0)

    # 2. Split bottom and top walls at x=7000, then add partition wall
    bottom_wall = next(
        w.id
        for w in m1.walls.values()
        if m1.wall_joints[w.start_joint_id].position.y == 3000
        and m1.wall_joints[w.end_joint_id].position.y == 3000
    )
    top_wall = next(
        w.id
        for w in m1.walls.values()
        if m1.wall_joints[w.start_joint_id].position.y == 11000
        and m1.wall_joints[w.end_joint_id].position.y == 11000
    )
    m2 = apply_changeset(
        m1,
        plan_command(
            m1,
            command_type="split_wall",
            payload={"wall_id": bottom_wall, "at": {"x": 7000, "y": 3000}},
            command_id="cmd-s1",
        ),
    )
    m3 = apply_changeset(
        m2,
        plan_command(
            m2,
            command_type="split_wall",
            payload={"wall_id": top_wall, "at": {"x": 7000, "y": 11000}},
            command_id="cmd-s2",
        ),
    )
    m4 = apply_changeset(
        m3,
        plan_command(
            m3,
            command_type="create_wall",
            payload={
                "level_id": lvl_id,
                "start": {"x": 7000, "y": 3000},
                "end": {"x": 7000, "y": 11000},
                "kind": "interior",
                "thickness_mm": 100,
            },
            command_id="cmd-part",
        ),
    )
    part_wall_id = next(w.id for w in m4.walls.values() if w.thickness_mm == 100)

    # 3. Add door, window, room, dimension, and second level
    m5 = apply_changeset(
        m4,
        plan_command(
            m4,
            command_type="add_door",
            payload={"wall_id": part_wall_id, "center_offset_mm": 4000, "width_mm": 900},
            command_id="cmd-door",
        ),
    )
    m6 = apply_changeset(
        m5,
        plan_command(
            m5,
            command_type="create_room",
            payload={
                "level_id": lvl_id,
                "name": "Living",
                "function": "living",
                "anchor": {"x": 4500, "y": 7000},
            },
            command_id="cmd-room",
        ),
    )
    m7 = apply_changeset(
        m6,
        plan_command(
            m6,
            command_type="add_dimension",
            payload={
                "level_id": lvl_id,
                "start": {"x": 2000, "y": 3000},
                "end": {"x": 12000, "y": 3000},
                "offset_mm": -600,
            },
            command_id="cmd-dim",
        ),
    )
    m8 = apply_changeset(
        m7,
        plan_command(m7, command_type="create_level", payload={"name": "First Floor"}, command_id="cmd-lvl2"),
    )
    assert len(m8.levels) == 2
    assert len(m8.rooms) == 1
    assert len(m8.doors) == 1
    assert len(m8.dimensions) == 1
    assert validate_geometry(m8).ok
    d8 = derive(m8)
    living = next(iter(d8.levels[lvl_id].rooms.values()))
    assert living.area_mm2 == pytest.approx(37_830_000.0, abs=1.0)

    # Invalid crossing wall raises ValidationProblemError (422)
    with pytest.raises(ValidationProblemError):
        plan_command(
            m8,
            command_type="create_wall",
            payload={"level_id": lvl_id, "start": {"x": 4000, "y": 7000}, "end": {"x": 9000, "y": 7000}},
            command_id="cmd-cross",
        )


def test_command_planner_3d_entities_furniture_roof_slab_stair_material_and_undo() -> None:
    m0, lvl0 = _blank_model()

    # Add upper level so we can connect a multi-floor staircase
    m1 = apply_changeset(
        m0,
        plan_command(m0, command_type="create_level", payload={"name": "First Floor"}, command_id="cmd-f1"),
    )
    lvl1 = next(lid for lid in m1.levels if lid != lvl0)

    # Add material, furniture, gable roof, floor slab, and multi-floor staircase
    cs_mat = plan_command(
        m1,
        command_type="add_material",
        payload={
            "name": "Walnut Wood",
            "category": "timber",
            "appearance": {"base_color": "#5C4033", "roughness": 0.55, "metalness": 0.0},
        },
        command_id="cmd-mat1",
    )
    m2 = apply_changeset(m1, cs_mat)
    mat_id = next(iter(m2.materials))

    cs_furn = plan_command(
        m2,
        command_type="add_furniture",
        payload={
            "level_id": lvl0,
            "catalog_key": "sofa_3seat",
            "position": {"x": 5000, "y": 5000},
            "rotation_deg": 90,
            "size": {"width_mm": 2200, "depth_mm": 920, "height_mm": 820},
        },
        command_id="cmd-furn1",
    )
    m3 = apply_changeset(m2, cs_furn)
    furn_id = next(iter(m3.furniture))

    m4 = apply_changeset(
        m3,
        plan_command(
            m3,
            command_type="update_furniture",
            payload={"furniture_id": furn_id, "rotation_deg": 180, "position": {"x": 6000, "y": 5000}},
            command_id="cmd-furn2",
        ),
    )
    assert m4.furniture[furn_id].rotation_deg == 180.0

    cs_roof = plan_command(
        m4,
        command_type="add_roof",
        payload={
            "level_id": lvl1,
            "kind": "gable",
            "boundary": [
                {"x": 1000, "y": 1000},
                {"x": 10000, "y": 1000},
                {"x": 10000, "y": 9000},
                {"x": 1000, "y": 9000},
            ],
            "slope_deg": 24,
            "ridge_direction_deg": 0,
            "overhang_mm": 450,
            "thickness_mm": 220,
            "material_id": mat_id,
        },
        command_id="cmd-roof1",
    )
    m5 = apply_changeset(m4, cs_roof)
    assert len(m5.roofs) == 1

    m6 = apply_changeset(
        m5,
        plan_command(
            m5,
            command_type="add_slab",
            payload={
                "level_id": lvl0,
                "kind": "floor",
                "boundary": [
                    {"x": 1000, "y": 1000},
                    {"x": 10000, "y": 1000},
                    {"x": 10000, "y": 9000},
                    {"x": 1000, "y": 9000},
                ],
                "thickness_mm": 200,
            },
            command_id="cmd-slab1",
        ),
    )
    m7 = apply_changeset(
        m6,
        plan_command(
            m6,
            command_type="add_staircase",
            payload={
                "base_level_id": lvl0,
                "top_level_id": lvl1,
                "kind": "straight",
                "walkline": [{"x": 2000, "y": 2000}, {"x": 6000, "y": 2000}],
                "width_mm": 1100,
                "riser_count": 16,
                "tread_depth_mm": 280,
            },
            command_id="cmd-stair1",
        ),
    )
    assert len(m7.slabs) == 1
    assert len(m7.staircases) == 1
    assert validate_geometry(m7).ok

    # Undo roof restores exact m4 content hash
    assert content_hash(
        apply_changeset(m5, invert_changeset(cs_roof, changeset_id="u-roof"))
    ) == content_hash(m4)
