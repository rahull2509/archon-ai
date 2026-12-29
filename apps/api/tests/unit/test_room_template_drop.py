"""Unit tests for atomic room-template placement and shared-wall deduplication."""

from __future__ import annotations

from archon_api.modules.design.command_planner import plan_command
from archon_cbm import BuildingModel, EntityKind, apply_changeset, new_id
from archon_cbm.entities import Building, Level, Plot, Setbacks, Site
from archon_cbm.model import ModelMetadata
from archon_cbm.primitives import Polygon2D


def _blank_model() -> tuple[BuildingModel, str]:
    sit_id = new_id(EntityKind.SITE)
    bld_id = new_id(EntityKind.BUILDING)
    lvl_id = new_id(EntityKind.LEVEL)
    model = BuildingModel(
        model_id=new_id(EntityKind.MODEL),
        project_id="01930000-0000-7000-8000-000000000001",
        revision=0,
        metadata=ModelMetadata(name="Demo Home"),
        site=Site(
            id=sit_id,
            name="Main Site",
            plot=Plot(
                id=new_id(EntityKind.PLOT),
                boundary=Polygon2D.from_coords([(0, 0), (15_000, 0), (15_000, 20_000), (0, 20_000)]),
                setbacks=Setbacks(
                    front_edge_index=0, front_mm=2000, rear_mm=1500, left_mm=1500, right_mm=1500
                ),
            ),
        ),
        buildings={bld_id: Building(id=bld_id, site_id=sit_id, name="Main Home")},
        levels={
            lvl_id: Level(
                id=lvl_id,
                building_id=bld_id,
                name="Ground Floor",
                index=0,
                elevation_mm=0,
                height_mm=3200,
                default_wall_height_mm=3000,
            )
        },
    )
    return model, lvl_id


def test_atomic_room_template_drop_and_shared_wall_deduplication() -> None:
    model, lvl_id = _blank_model()

    # Drop Living Room: 4 walls + 1 named room in a single atomic ChangeSet
    cs1 = plan_command(
        model,
        command_type="create_wall_rectangle",
        payload={
            "level_id": lvl_id,
            "start": {"x": 2000, "y": 2000},
            "end": {"x": 6800, "y": 6000},
            "kind": "exterior",
            "thickness_mm": 200,
            "room_name": "Living Room",
            "room_function": "living",
        },
        command_id="cmd-drop-living-01",
    )
    m1 = apply_changeset(model, cs1)
    assert len(m1.walls) == 4
    assert len(m1.rooms) == 1
    room1 = next(iter(m1.rooms.values()))
    assert room1.name == "Living Room"
    assert room1.function.value == "living"

    # Drop adjoining Bedroom sharing x=6800 wall edge -> adds only 3 new walls (7 total, not 8)
    cs2 = plan_command(
        m1,
        command_type="create_wall_rectangle",
        payload={
            "level_id": lvl_id,
            "start": {"x": 6800, "y": 2000},
            "end": {"x": 10400, "y": 6000},
            "kind": "exterior",
            "thickness_mm": 200,
            "room_name": "Bedroom",
            "room_function": "bedroom",
        },
        command_id="cmd-drop-bed-02",
    )
    m2 = apply_changeset(m1, cs2)
    assert len(m2.walls) == 7
    assert len(m2.rooms) == 2
