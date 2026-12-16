"""Deterministic building model builders for geometry kernel tests and benchmarks."""

from __future__ import annotations

from archon_cbm import BuildingModel, EntityKind, new_id
from archon_cbm.entities import (
    Building,
    Door,
    FurnitureItem,
    Level,
    Plot,
    Room,
    RoomBoundaryMode,
    RoomFunction,
    Setbacks,
    Site,
    Wall,
    WallJoint,
    WallKind,
    Window,
)
from archon_cbm.model import ModelMetadata
from archon_cbm.primitives import Point2D, Polygon2D, Size3D


def fid(kind: EntityKind, n: int) -> str:
    return new_id(kind, timestamp_ms=1_700_000_000_000, randomness=n.to_bytes(10, "big"))


def build_two_room_house(*, true_north_deg: float = 0.0) -> BuildingModel:
    """Two-room single-storey house (Living 5m x 8m + Bedroom 5m x 8m) on a 15m x 20m plot.

    Exterior walls: 200 mm thick. Shared interior partition: 100 mm thick with a 900 mm door.
    Offset by (2000, 3000) inside the plot.
    """
    ox, oy = 2000, 3000
    pts = {
        1: Point2D(x=ox, y=oy),
        2: Point2D(x=ox + 5000, y=oy),
        3: Point2D(x=ox + 10000, y=oy),
        4: Point2D(x=ox + 10000, y=oy + 8000),
        5: Point2D(x=ox + 5000, y=oy + 8000),
        6: Point2D(x=ox, y=oy + 8000),
    }
    site_id = fid(EntityKind.SITE, 1)
    plot_id = fid(EntityKind.PLOT, 1)
    bld_id = fid(EntityKind.BUILDING, 1)
    lvl_id = fid(EntityKind.LEVEL, 1)

    plot = Plot(
        id=plot_id,
        boundary=Polygon2D.from_coords([(0, 0), (15000, 0), (15000, 20000), (0, 20000)]),
        setbacks=Setbacks(front_edge_index=0, front_mm=3000, rear_mm=1500, left_mm=1000, right_mm=1000),
        road_edge_indices=[0],
    )
    joints = {
        fid(EntityKind.WALL_JOINT, i): WallJoint(
            id=fid(EntityKind.WALL_JOINT, i), level_id=lvl_id, position=p
        )
        for i, p in pts.items()
    }
    wall_specs = [
        (1, 1, 2, WallKind.EXTERIOR, 200),
        (2, 2, 3, WallKind.EXTERIOR, 200),
        (3, 3, 4, WallKind.EXTERIOR, 200),
        (4, 4, 5, WallKind.EXTERIOR, 200),
        (5, 5, 6, WallKind.EXTERIOR, 200),
        (6, 6, 1, WallKind.EXTERIOR, 200),
        (7, 2, 5, WallKind.INTERIOR, 100),
    ]
    walls = {
        fid(EntityKind.WALL, n): Wall(
            id=fid(EntityKind.WALL, n),
            level_id=lvl_id,
            start_joint_id=fid(EntityKind.WALL_JOINT, s),
            end_joint_id=fid(EntityKind.WALL_JOINT, e),
            kind=k,
            thickness_mm=t,
        )
        for n, s, e, k, t in wall_specs
    }
    door = Door(
        id=fid(EntityKind.DOOR, 1),
        wall_id=fid(EntityKind.WALL, 7),
        center_offset_mm=4000,
        width_mm=900,
        height_mm=2100,
    )
    win = Window(
        id=fid(EntityKind.WINDOW, 1),
        wall_id=fid(EntityKind.WALL, 2),
        center_offset_mm=2500,
        width_mm=1500,
        height_mm=1200,
    )
    rooms = {
        fid(EntityKind.ROOM, 1): Room(
            id=fid(EntityKind.ROOM, 1),
            level_id=lvl_id,
            name="Living",
            function=RoomFunction.LIVING,
            boundary_mode=RoomBoundaryMode.WALLS,
            anchor=Point2D(x=ox + 2500, y=oy + 4000),
        ),
        fid(EntityKind.ROOM, 2): Room(
            id=fid(EntityKind.ROOM, 2),
            level_id=lvl_id,
            name="Bedroom",
            function=RoomFunction.BEDROOM,
            boundary_mode=RoomBoundaryMode.WALLS,
            anchor=Point2D(x=ox + 7500, y=oy + 4000),
        ),
    }

    return BuildingModel(
        model_id=fid(EntityKind.MODEL, 1),
        project_id="00000000-0000-7000-8000-000000000002",
        revision=0,
        metadata=ModelMetadata(name="Golden two-room house"),
        site=Site(id=site_id, name="Test Site", true_north_deg=true_north_deg, plot=plot),
        buildings={bld_id: Building(id=bld_id, site_id=site_id, name="Main House")},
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
        wall_joints=joints,
        walls=walls,
        doors={door.id: door},
        windows={win.id: win},
        rooms=rooms,
    )


def build_grid_building(
    *,
    num_levels: int = 5,
    cols: int = 6,
    rows: int = 5,
    cell_w: int = 4000,
    cell_h: int = 4000,
    wall_thickness: int = 200,
    add_furniture: bool = True,
) -> BuildingModel:
    """Parameterized multi-floor grid building for property tests and performance benchmarks."""
    margin = 2000
    plot_w = cols * cell_w + 2 * margin
    plot_h = rows * cell_h + 2 * margin
    site_id = fid(EntityKind.SITE, 1)
    plot_id = fid(EntityKind.PLOT, 1)
    bld_id = fid(EntityKind.BUILDING, 1)

    levels: dict[str, Level] = {}
    joints: dict[str, WallJoint] = {}
    walls: dict[str, Wall] = {}
    rooms: dict[str, Room] = {}
    doors: dict[str, Door] = {}
    furniture: dict[str, FurnitureItem] = {}

    j_counter = 1
    w_counter = 1
    r_counter = 1
    d_counter = 1
    f_counter = 1

    for lv_idx in range(num_levels):
        lid = fid(EntityKind.LEVEL, lv_idx + 1)
        levels[lid] = Level(
            id=lid,
            building_id=bld_id,
            name=f"Level {lv_idx}",
            index=lv_idx,
            elevation_mm=lv_idx * 3200,
            height_mm=3200,
            default_wall_height_mm=3000,
        )
        grid_j: dict[tuple[int, int], str] = {}
        for r in range(rows + 1):
            for c in range(cols + 1):
                jid = fid(EntityKind.WALL_JOINT, j_counter)
                j_counter += 1
                joints[jid] = WallJoint(
                    id=jid,
                    level_id=lid,
                    position=Point2D(x=margin + c * cell_w, y=margin + r * cell_h),
                )
                grid_j[(c, r)] = jid

        # Horizontal walls
        for r in range(rows + 1):
            for c in range(cols):
                wid = fid(EntityKind.WALL, w_counter)
                w_counter += 1
                is_ext = r in (0, rows)
                walls[wid] = Wall(
                    id=wid,
                    level_id=lid,
                    start_joint_id=grid_j[(c, r)],
                    end_joint_id=grid_j[(c + 1, r)],
                    kind=WallKind.EXTERIOR if is_ext else WallKind.INTERIOR,
                    thickness_mm=wall_thickness,
                )

        # Vertical walls + doors on interior verticals
        for r in range(rows):
            for c in range(cols + 1):
                wid = fid(EntityKind.WALL, w_counter)
                w_counter += 1
                is_ext = c in (0, cols)
                walls[wid] = Wall(
                    id=wid,
                    level_id=lid,
                    start_joint_id=grid_j[(c, r)],
                    end_joint_id=grid_j[(c, r + 1)],
                    kind=WallKind.EXTERIOR if is_ext else WallKind.INTERIOR,
                    thickness_mm=wall_thickness,
                )
                if not is_ext:
                    did = fid(EntityKind.DOOR, d_counter)
                    d_counter += 1
                    doors[did] = Door(
                        id=did,
                        wall_id=wid,
                        center_offset_mm=cell_h // 2,
                        width_mm=900,
                        height_mm=2100,
                    )

        # One room + optional furniture item per cell
        for r in range(rows):
            for c in range(cols):
                rid = fid(EntityKind.ROOM, r_counter)
                r_counter += 1
                cx = margin + c * cell_w + cell_w // 2
                cy = margin + r * cell_h + cell_h // 2
                rooms[rid] = Room(
                    id=rid,
                    level_id=lid,
                    name=f"Room {lv_idx}-{c}-{r}",
                    function=RoomFunction.OFFICE,
                    boundary_mode=RoomBoundaryMode.WALLS,
                    anchor=Point2D(x=cx, y=cy),
                )
                if add_furniture:
                    fur_id = fid(EntityKind.FURNITURE, f_counter)
                    f_counter += 1
                    furniture[fur_id] = FurnitureItem(
                        id=fur_id,
                        level_id=lid,
                        room_id=rid,
                        catalog_key="desk.standard",
                        position=Point2D(x=cx, y=cy),
                        size=Size3D(width_mm=1200, depth_mm=600, height_mm=750),
                    )

    return BuildingModel(
        model_id=fid(EntityKind.MODEL, 99),
        project_id="00000000-0000-7000-8000-000000000099",
        revision=0,
        metadata=ModelMetadata(name="Benchmark Grid Building"),
        site=Site(
            id=site_id,
            name="Large Site",
            true_north_deg=0.0,
            plot=Plot(
                id=plot_id,
                boundary=Polygon2D.from_coords([(0, 0), (plot_w, 0), (plot_w, plot_h), (0, plot_h)]),
            ),
        ),
        buildings={bld_id: Building(id=bld_id, site_id=site_id, name="Tower")},
        levels=levels,
        wall_joints=joints,
        walls=walls,
        doors=doors,
        rooms=rooms,
        furniture=furniture,
    )
