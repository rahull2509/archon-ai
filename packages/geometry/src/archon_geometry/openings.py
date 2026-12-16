"""Opening geometry (doors & windows), junction clearance checks, and wall segmentation."""

from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass
from typing import Literal

from shapely.geometry import Polygon as ShapelyPolygon

from archon_cbm import BuildingModel
from archon_cbm.entities import Door, DoorKind, Opening, Side
from archon_geometry.primitives import BBox2D, Vec2D, round_mm, shapely_to_canonical_rings
from archon_geometry.walls import WallGeometry, WallGraph


@dataclass(frozen=True, slots=True)
class OpeningGeometry:
    opening_id: str
    category: Literal["door", "window"]
    wall_id: str
    level_id: str
    start_offset_mm: float
    end_offset_mm: float
    width_mm: int
    height_mm: int
    sill_height_mm: int
    head_height_mm: int
    footprint: ShapelyPolygon
    footprint_rings: tuple[tuple[tuple[float, float], ...], tuple[tuple[tuple[float, float], ...], ...]]
    swing_clearance: ShapelyPolygon | None
    bbox: BBox2D


@dataclass(frozen=True, slots=True)
class WallSpan:
    """Segment along a wall centerline: solid wall or opening cutout."""

    kind: Literal["solid", "door", "window"]
    start_offset_mm: float
    end_offset_mm: float
    opening_id: str | None = None
    sill_height_mm: int = 0
    head_height_mm: int = 0

    @property
    def length_mm(self) -> float:
        return round_mm(self.end_offset_mm - self.start_offset_mm)


@dataclass(frozen=True, slots=True)
class OpeningJunctionCollision:
    opening_id: str
    wall_id: str
    joint_id: str
    required_clearance_mm: float
    actual_clearance_mm: float


def _swing_clearance_polygon(
    door: Door,
    wall_geom: WallGeometry,
    start_offset: float,
    end_offset: float,
) -> ShapelyPolygon | None:
    """Approximate quarter-circle door leaf sweep polygon (16-segment deterministic arc)."""
    if door.kind not in (DoorKind.SINGLE_SWING, DoorKind.DOUBLE_SWING):
        return None
    d = wall_geom.direction
    n_left = wall_geom.normal_left
    origin = Vec2D.from_point(wall_geom.centerline.start)
    half_t = wall_geom.thickness_mm / 2.0
    swing_sign = 1.0 if door.swing_side is Side.LEFT else -1.0
    swing_n = n_left.scale(swing_sign)

    if door.kind is DoorKind.SINGLE_SWING:
        hinge_offset = start_offset if door.hinge_end.value == "start" else end_offset
        leaf_dir = d if door.hinge_end.value == "start" else -d
        radius = float(door.width_mm)
        hinge = origin + d.scale(hinge_offset) + swing_n.scale(half_t)
        pts = [hinge.rounded_tuple()]
        steps = 12
        for k in range(steps + 1):
            theta = (math.pi / 2.0) * (k / steps)
            pt = hinge + leaf_dir.scale(radius * math.cos(theta)) + swing_n.scale(radius * math.sin(theta))
            pts.append(pt.rounded_tuple())
        poly = ShapelyPolygon(pts)
        return poly if poly.is_valid and poly.area > 0.0 else None

    # Double swing: bounding rectangle covering both leaves on swing side
    radius = door.width_mm / 2.0
    p0 = origin + d.scale(start_offset) + swing_n.scale(half_t)
    p1 = origin + d.scale(end_offset) + swing_n.scale(half_t)
    p2 = p1 + swing_n.scale(radius)
    p3 = p0 + swing_n.scale(radius)
    poly = ShapelyPolygon([p0.rounded_tuple(), p1.rounded_tuple(), p2.rounded_tuple(), p3.rounded_tuple()])
    return poly if poly.is_valid and poly.area > 0.0 else None


def _junction_clearance_mm(graph: WallGraph, wall_id: str, joint_id: str) -> float:
    """Minimum distance along centerline from ``joint_id`` occupied by connecting walls' thickness."""
    junction = graph.junctions.get(joint_id)
    if junction is None or junction.degree < 2:
        return 0.0
    other_thicknesses = [graph.walls[wid].thickness_mm for wid in junction.wall_ids_ccw if wid != wall_id]
    return max(other_thicknesses) / 2.0 if other_thicknesses else 0.0


def derive_openings(
    model: BuildingModel,
    level_id: str,
    graph: WallGraph,
    wall_geoms: dict[str, WallGeometry],
) -> tuple[
    dict[str, OpeningGeometry],
    dict[str, tuple[WallSpan, ...]],
    list[OpeningJunctionCollision],
]:
    """Compute opening 2D footprints, wall segmentation spans, and junction collision issues."""
    by_wall: dict[str, list[tuple[Literal["door", "window"], Opening]]] = defaultdict(list)
    for door in model.doors.values():
        if door.wall_id in wall_geoms:
            by_wall[door.wall_id].append(("door", door))
    for win in model.windows.values():
        if win.wall_id in wall_geoms:
            by_wall[win.wall_id].append(("window", win))

    opening_geoms: dict[str, OpeningGeometry] = {}
    wall_spans: dict[str, tuple[WallSpan, ...]] = {}
    junction_collisions: list[OpeningJunctionCollision] = []

    for wall_id in sorted(wall_geoms):
        wg = wall_geoms[wall_id]
        wall = graph.walls[wall_id]
        origin = Vec2D.from_point(wg.centerline.start)
        d = wg.direction
        n_left = wg.normal_left
        half_t = wg.thickness_mm / 2.0

        start_clear = _junction_clearance_mm(graph, wall_id, wall.start_joint_id)
        end_clear = _junction_clearance_mm(graph, wall_id, wall.end_joint_id)

        wall_ops = sorted(
            by_wall.get(wall_id, []),
            key=lambda item: (item[1].center_offset_mm - item[1].width_mm / 2.0, item[1].id),
        )

        spans: list[WallSpan] = []
        cursor = 0.0

        for cat, op in wall_ops:
            s_off = round_mm(op.center_offset_mm - op.width_mm / 2.0)
            e_off = round_mm(op.center_offset_mm + op.width_mm / 2.0)

            # Check encroachment into junction thickness zone (when opening itself is within wall length)
            if 0.0 <= s_off < start_clear - 1e-6:
                junction_collisions.append(
                    OpeningJunctionCollision(
                        opening_id=op.id,
                        wall_id=wall_id,
                        joint_id=wall.start_joint_id,
                        required_clearance_mm=round_mm(start_clear),
                        actual_clearance_mm=s_off,
                    )
                )
            dist_to_end = round_mm(wg.length_mm - e_off)
            if 0.0 <= dist_to_end < end_clear - 1e-6:
                junction_collisions.append(
                    OpeningJunctionCollision(
                        opening_id=op.id,
                        wall_id=wall_id,
                        joint_id=wall.end_joint_id,
                        required_clearance_mm=round_mm(end_clear),
                        actual_clearance_mm=dist_to_end,
                    )
                )

            p0 = origin + d.scale(s_off) - n_left.scale(half_t)
            p1 = origin + d.scale(e_off) - n_left.scale(half_t)
            p2 = origin + d.scale(e_off) + n_left.scale(half_t)
            p3 = origin + d.scale(s_off) + n_left.scale(half_t)
            fp = ShapelyPolygon(
                [p0.rounded_tuple(), p1.rounded_tuple(), p2.rounded_tuple(), p3.rounded_tuple()]
            )
            rings = shapely_to_canonical_rings(fp)
            swing = _swing_clearance_polygon(op, wg, s_off, e_off) if isinstance(op, Door) else None

            opening_geoms[op.id] = OpeningGeometry(
                opening_id=op.id,
                category=cat,
                wall_id=wall_id,
                level_id=level_id,
                start_offset_mm=s_off,
                end_offset_mm=e_off,
                width_mm=op.width_mm,
                height_mm=op.height_mm,
                sill_height_mm=op.sill_height_mm,
                head_height_mm=op.sill_height_mm + op.height_mm,
                footprint=fp,
                footprint_rings=rings,
                swing_clearance=swing,
                bbox=BBox2D.from_points(rings[0]),
            )

            # Segment wall into solid / opening spans
            clamped_s = max(0.0, min(wg.length_mm, s_off))
            clamped_e = max(0.0, min(wg.length_mm, e_off))
            if clamped_s > cursor + 1e-6:
                spans.append(
                    WallSpan(
                        kind="solid",
                        start_offset_mm=round_mm(cursor),
                        end_offset_mm=round_mm(clamped_s),
                        sill_height_mm=0,
                        head_height_mm=wg.effective_height_mm,
                    )
                )
            if clamped_e > clamped_s:
                spans.append(
                    WallSpan(
                        kind=cat,
                        start_offset_mm=round_mm(clamped_s),
                        end_offset_mm=round_mm(clamped_e),
                        opening_id=op.id,
                        sill_height_mm=op.sill_height_mm,
                        head_height_mm=op.sill_height_mm + op.height_mm,
                    )
                )
            cursor = max(cursor, clamped_e)

        if cursor < wg.length_mm - 1e-6:
            spans.append(
                WallSpan(
                    kind="solid",
                    start_offset_mm=round_mm(cursor),
                    end_offset_mm=wg.length_mm,
                    sill_height_mm=0,
                    head_height_mm=wg.effective_height_mm,
                )
            )
        wall_spans[wall_id] = tuple(spans)

    junction_collisions.sort(key=lambda c: (c.opening_id, c.wall_id, c.joint_id))
    return opening_geoms, wall_spans, junction_collisions
