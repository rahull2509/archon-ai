"""Deterministic CBM fixtures for tests.

``make_two_room_house`` builds a small but complete single-storey house:

    (0,8000) j6 ---------- j5 (5000,8000) ---------- j4 (10000,8000)
       |                     |                          |
       |      Living         |  door        Bedroom     |
       |                     |                          |
    (0,0)   j1 ---------- j2 (5000,0)   ----------  j3 (10000,0)

offset by (2000, 3000) inside a 15 m x 20 m plot. All ids are deterministic.
"""

from __future__ import annotations

from archon_cbm import BuildingModel, EntityKind, new_id
from archon_cbm.entities import (
    AssemblyLayer,
    Building,
    Door,
    LayerFunction,
    Level,
    Material,
    MaterialCategory,
    Plot,
    Room,
    RoomAreaConstraint,
    RoomBoundaryMode,
    RoomFunction,
    Setbacks,
    Site,
    Slab,
    Wall,
    WallAssembly,
    WallJoint,
    WallKind,
    Window,
)
from archon_cbm.model import ModelMetadata
from archon_cbm.primitives import Point2D, Polygon2D

OX, OY = 2000, 3000


def fid(kind: EntityKind, n: int) -> str:
    """Deterministic id: fixed timestamp, counter as randomness."""
    return new_id(kind, timestamp_ms=1_700_000_000_000, randomness=n.to_bytes(10, "big"))


IDS = {
    "model": fid(EntityKind.MODEL, 1),
    "site": fid(EntityKind.SITE, 1),
    "plot": fid(EntityKind.PLOT, 1),
    "building": fid(EntityKind.BUILDING, 1),
    "ground": fid(EntityKind.LEVEL, 0),
    "brick": fid(EntityKind.MATERIAL, 1),
    "plaster": fid(EntityKind.MATERIAL, 2),
    "concrete": fid(EntityKind.MATERIAL, 3),
    "ext_asm": fid(EntityKind.WALL_ASSEMBLY, 1),
    "living": fid(EntityKind.ROOM, 1),
    "bedroom": fid(EntityKind.ROOM, 2),
    "door": fid(EntityKind.DOOR, 1),
    "window": fid(EntityKind.WINDOW, 1),
    "slab": fid(EntityKind.SLAB, 1),
    "cst_bed_area": fid(EntityKind.CONSTRAINT, 1),
}

JOINT_POS = {
    1: (0, 0),
    2: (5000, 0),
    3: (10000, 0),
    4: (10000, 8000),
    5: (5000, 8000),
    6: (0, 8000),
}
# wall number -> (start joint, end joint, kind)
WALLS = {
    1: (1, 2, WallKind.EXTERIOR),
    2: (2, 3, WallKind.EXTERIOR),
    3: (3, 4, WallKind.EXTERIOR),
    4: (4, 5, WallKind.EXTERIOR),
    5: (5, 6, WallKind.EXTERIOR),
    6: (6, 1, WallKind.EXTERIOR),
    7: (2, 5, WallKind.INTERIOR),
}


def jid(n: int) -> str:
    return fid(EntityKind.WALL_JOINT, n)


def wid(n: int) -> str:
    return fid(EntityKind.WALL, n)


def pt(x: int, y: int) -> Point2D:
    return Point2D(x=OX + x, y=OY + y)


def make_empty_plot_model() -> BuildingModel:
    plot = Plot(
        id=IDS["plot"],
        boundary=Polygon2D.from_coords([(0, 0), (15000, 0), (15000, 20000), (0, 20000)]),
        setbacks=Setbacks(front_edge_index=0, front_mm=3000, rear_mm=1500, left_mm=1000, right_mm=1000),
        road_edge_indices=[0],
    )
    return BuildingModel(
        model_id=IDS["model"],
        project_id="00000000-0000-7000-8000-000000000001",
        revision=0,
        metadata=ModelMetadata(name="Two-room house"),
        site=Site(id=IDS["site"], name="Test site", true_north_deg=0.0, plot=plot),
    )


def make_two_room_house() -> BuildingModel:
    base = make_empty_plot_model()
    materials = {
        IDS["brick"]: Material(id=IDS["brick"], name="Fired clay brick", category=MaterialCategory.MASONRY),
        IDS["plaster"]: Material(id=IDS["plaster"], name="Cement plaster", category=MaterialCategory.PLASTER),
        IDS["concrete"]: Material(id=IDS["concrete"], name="RCC M20", category=MaterialCategory.CONCRETE),
    }
    asm = WallAssembly(
        id=IDS["ext_asm"],
        name="230 brick + plaster",
        layers=[
            AssemblyLayer(
                material_id=IDS["plaster"], thickness_mm=15, function=LayerFunction.FINISH_EXTERIOR
            ),
            AssemblyLayer(material_id=IDS["brick"], thickness_mm=200, function=LayerFunction.STRUCTURE),
            AssemblyLayer(
                material_id=IDS["plaster"], thickness_mm=15, function=LayerFunction.FINISH_INTERIOR
            ),
        ],
    )
    building = Building(id=IDS["building"], site_id=IDS["site"], name="House")
    ground = Level(
        id=IDS["ground"],
        building_id=IDS["building"],
        name="Ground",
        index=0,
        elevation_mm=0,
        height_mm=3200,
        default_wall_height_mm=3000,
    )
    joints = {
        jid(n): WallJoint(id=jid(n), level_id=IDS["ground"], position=pt(*xy)) for n, xy in JOINT_POS.items()
    }
    walls = {}
    for n, (s, e, kind) in WALLS.items():
        exterior = kind is WallKind.EXTERIOR
        walls[wid(n)] = Wall(
            id=wid(n),
            level_id=IDS["ground"],
            start_joint_id=jid(s),
            end_joint_id=jid(e),
            kind=kind,
            thickness_mm=230 if exterior else 115,
            assembly_id=IDS["ext_asm"] if exterior else None,
            is_load_bearing=exterior,
        )
    door = Door(id=IDS["door"], wall_id=wid(7), center_offset_mm=4000, width_mm=900, height_mm=2100)
    window = Window(id=IDS["window"], wall_id=wid(2), center_offset_mm=2500, width_mm=1500, height_mm=1200)
    rooms = {
        IDS["living"]: Room(
            id=IDS["living"],
            level_id=IDS["ground"],
            name="Living",
            function=RoomFunction.LIVING,
            boundary_mode=RoomBoundaryMode.WALLS,
            anchor=pt(2500, 4000),
        ),
        IDS["bedroom"]: Room(
            id=IDS["bedroom"],
            level_id=IDS["ground"],
            name="Bedroom",
            function=RoomFunction.BEDROOM,
            boundary_mode=RoomBoundaryMode.WALLS,
            anchor=pt(7500, 4000),
        ),
    }
    slab = Slab(
        id=IDS["slab"],
        level_id=IDS["ground"],
        boundary=Polygon2D(outer=[pt(0, 0), pt(10000, 0), pt(10000, 8000), pt(0, 8000)]),
        thickness_mm=150,
        material_id=IDS["concrete"],
    )
    cst = RoomAreaConstraint(id=IDS["cst_bed_area"], room_id=IDS["bedroom"], min_mm2=9_500_000)
    candidate = base.model_copy(
        update={
            "materials": materials,
            "wall_assemblies": {asm.id: asm},
            "buildings": {building.id: building},
            "levels": {ground.id: ground},
            "wall_joints": joints,
            "walls": walls,
            "doors": {door.id: door},
            "windows": {window.id: window},
            "rooms": rooms,
            "slabs": {slab.id: slab},
            "constraints": {cst.id: cst},
        }
    )
    # model_copy(update=...) skips validation; round-trip to enforce every invariant.
    return BuildingModel.model_validate(candidate.model_dump(mode="json"))


def rebuild(model: BuildingModel, **sections: object) -> BuildingModel:
    """Re-validate a model with replaced sections (model_copy skips validation)."""
    data = model.model_dump(mode="json")
    for key, value in sections.items():
        data[key] = value
    return BuildingModel.model_validate(data)
