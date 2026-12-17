"""Deterministic AutoCAD DXF (AC1015 / R2000+ ASCII) floor-plan exporter.

Uses canonical millimeter coordinates directly (INSUNITS=4, millimeters) with
standard AIA-inspired architectural layers so any CAD suite (AutoCAD, LibreCAD,
QCAD, BricsCAD) opens the drawing at exact 1:1 scale.
"""

from __future__ import annotations

import math

from archon_cbm import BuildingModel
from archon_cbm.entities import WallKind
from archon_geometry import DerivedModel, derive

_LAYERS: tuple[tuple[str, int], ...] = (
    ("A-PLOT", 8),
    ("A-WALL-EXT", 7),
    ("A-WALL-INT", 252),
    ("A-DOOR", 30),
    ("A-WIND", 4),
    ("A-ROOM", 3),
    ("A-ANNO-DIMS", 5),
    ("A-STAIR", 6),
    ("A-COLS", 1),
)


def _pair(code: int, value: str | int | float) -> str:
    if isinstance(value, float):
        return f"  {code}\n{value:.3f}\n"
    return f"  {code}\n{value}\n"


def _dxf_line(layer: str, x1: float, y1: float, x2: float, y2: float) -> str:
    return (
        _pair(0, "LINE")
        + _pair(8, layer)
        + _pair(10, x1)
        + _pair(20, y1)
        + _pair(30, 0.0)
        + _pair(11, x2)
        + _pair(21, y2)
        + _pair(31, 0.0)
    )


def _dxf_polyline(layer: str, points: list[tuple[float, float]], *, closed: bool = True) -> str:
    if len(points) < 2:
        return ""
    out = [
        _pair(0, "LWPOLYLINE"),
        _pair(8, layer),
        _pair(90, len(points)),
        _pair(70, 1 if closed else 0),
    ]
    for x, y in points:
        out.append(_pair(10, x))
        out.append(_pair(20, y))
    return "".join(out)


def _dxf_text(layer: str, x: float, y: float, text: str, *, height: float = 220.0) -> str:
    safe = text.replace("\n", " ").replace("\r", " ")
    return (
        _pair(0, "TEXT")
        + _pair(8, layer)
        + _pair(10, x)
        + _pair(20, y)
        + _pair(30, 0.0)
        + _pair(40, height)
        + _pair(1, safe)
    )


def _dxf_arc(
    layer: str,
    cx: float,
    cy: float,
    *,
    radius: float,
    start_deg: float,
    end_deg: float,
) -> str:
    return (
        _pair(0, "ARC")
        + _pair(8, layer)
        + _pair(10, cx)
        + _pair(20, cy)
        + _pair(30, 0.0)
        + _pair(40, radius)
        + _pair(50, start_deg % 360.0)
        + _pair(51, end_deg % 360.0)
    )


def _header_and_tables() -> str:
    parts = [
        _pair(0, "SECTION"),
        _pair(2, "HEADER"),
        _pair(9, "$ACADVER"),
        _pair(1, "AC1015"),
        _pair(9, "$INSUNITS"),
        _pair(70, 4),
        _pair(0, "ENDSEC"),
        _pair(0, "SECTION"),
        _pair(2, "TABLES"),
        _pair(0, "TABLE"),
        _pair(2, "LAYER"),
        _pair(70, len(_LAYERS)),
    ]
    for name, color in _LAYERS:
        parts.extend(
            [
                _pair(0, "LAYER"),
                _pair(2, name),
                _pair(70, 0),
                _pair(62, color),
                _pair(6, "CONTINUOUS"),
            ]
        )
    parts.extend([_pair(0, "ENDTAB"), _pair(0, "ENDSEC")])
    return "".join(parts)


def _append_walls_and_openings(model: BuildingModel, target_level: str, entities: list[str]) -> None:
    for wall in model.walls.values():
        if wall.level_id != target_level:
            continue
        ja = model.wall_joints.get(wall.start_joint_id)
        jb = model.wall_joints.get(wall.end_joint_id)
        if not (ja and jb):
            continue
        x1, y1 = float(ja.position.x), float(ja.position.y)
        x2, y2 = float(jb.position.x), float(jb.position.y)
        length = math.hypot(x2 - x1, y2 - y1)
        if length <= 1e-6:
            continue
        nx, ny = -(y2 - y1) / length, (x2 - x1) / length
        half_t = wall.thickness_mm / 2.0
        layer = "A-WALL-EXT" if wall.kind is WallKind.EXTERIOR else "A-WALL-INT"
        corners = [
            (x1 + nx * half_t, y1 + ny * half_t),
            (x2 + nx * half_t, y2 + ny * half_t),
            (x2 - nx * half_t, y2 - ny * half_t),
            (x1 - nx * half_t, y1 - ny * half_t),
        ]
        entities.append(_dxf_polyline(layer, corners, closed=True))

    for door in model.doors.values():
        host = model.walls.get(door.wall_id)
        if not host or host.level_id != target_level:
            continue
        ja = model.wall_joints.get(host.start_joint_id)
        jb = model.wall_joints.get(host.end_joint_id)
        if not (ja and jb):
            continue
        dx, dy = float(jb.position.x - ja.position.x), float(jb.position.y - ja.position.y)
        length = math.hypot(dx, dy)
        if length <= 1e-6:
            continue
        ux, uy = dx / length, dy / length
        hinge_dist = door.center_offset_mm - door.width_mm / 2.0
        hx, hy = ja.position.x + ux * hinge_dist, ja.position.y + uy * hinge_dist
        entities.append(_dxf_line("A-DOOR", hx, hy, hx - uy * door.width_mm, hy + ux * door.width_mm))
        base_angle = math.degrees(math.atan2(uy, ux))
        entities.append(
            _dxf_arc(
                "A-DOOR",
                hx,
                hy,
                radius=float(door.width_mm),
                start_deg=base_angle,
                end_deg=base_angle + 90.0,
            )
        )

    for win in model.windows.values():
        host = model.walls.get(win.wall_id)
        if not host or host.level_id != target_level:
            continue
        ja = model.wall_joints.get(host.start_joint_id)
        jb = model.wall_joints.get(host.end_joint_id)
        if not (ja and jb):
            continue
        dx, dy = float(jb.position.x - ja.position.x), float(jb.position.y - ja.position.y)
        length = math.hypot(dx, dy)
        if length <= 1e-6:
            continue
        ux, uy = dx / length, dy / length
        s_d = win.center_offset_mm - win.width_mm / 2.0
        e_d = win.center_offset_mm + win.width_mm / 2.0
        entities.append(
            _dxf_line(
                "A-WIND",
                ja.position.x + ux * s_d,
                ja.position.y + uy * s_d,
                ja.position.x + ux * e_d,
                ja.position.y + uy * e_d,
            )
        )


def _append_rooms_and_stairs(
    model: BuildingModel, dm: DerivedModel, target_level: str, entities: list[str]
) -> None:
    dl = dm.levels.get(target_level)
    for room in model.rooms.values():
        if room.level_id != target_level:
            continue
        area_m2 = dl.rooms[room.id].area_m2 if (dl and room.id in dl.rooms) else 0.0
        if room.anchor is not None:
            cx, cy = float(room.anchor.x), float(room.anchor.y)
        elif room.boundary is not None and room.boundary.outer:
            pts = room.boundary.outer
            cx = sum(p.x for p in pts) / len(pts)
            cy = sum(p.y for p in pts) / len(pts)
        else:
            continue
        entities.append(_dxf_text("A-ROOM", cx - 500.0, cy + 120.0, room.name, height=240.0))
        entities.append(_dxf_text("A-ROOM", cx - 500.0, cy - 180.0, f"{area_m2:.1f} m2", height=180.0))

    for stair in model.staircases.values():
        if stair.base_level_id != target_level:
            continue
        s_pts = [(float(p.x), float(p.y)) for p in stair.walkline.points]
        entities.append(_dxf_polyline("A-STAIR", s_pts, closed=False))


def export_model_to_dxf(
    model: BuildingModel,
    *,
    level_id: str | None = None,
    derived: DerivedModel | None = None,
) -> str:
    """Export a CBM level (or lowest level by default) to ASCII DXF in millimeters."""
    dm = derived or derive(model)
    sorted_levels = sorted(model.levels.values(), key=lambda lv: lv.index)
    target_level = level_id or (sorted_levels[0].id if sorted_levels else None)

    entities: list[str] = []
    plot_pts = [(float(p.x), float(p.y)) for p in model.site.plot.boundary.outer]
    if len(plot_pts) >= 3:
        entities.append(_dxf_polyline("A-PLOT", plot_pts, closed=True))

    if target_level is not None:
        _append_walls_and_openings(model, target_level, entities)
        _append_rooms_and_stairs(model, dm, target_level, entities)

    return (
        _header_and_tables()
        + _pair(0, "SECTION")
        + _pair(2, "ENTITIES")
        + "".join(entities)
        + _pair(0, "ENDSEC")
        + _pair(0, "EOF")
    )
