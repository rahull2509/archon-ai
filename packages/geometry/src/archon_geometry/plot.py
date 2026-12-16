"""Deterministic site and plot analysis (area, edge orientations, buildable envelope)."""

from __future__ import annotations

from dataclasses import dataclass

from shapely.geometry import Polygon as ShapelyPolygon

from archon_cbm import BuildingModel
from archon_cbm.entities import CompassDirection, Setbacks
from archon_cbm.primitives import Point2D
from archon_geometry.primitives import (
    BBox2D,
    Segment2D,
    Vec2D,
    polygon_area_mm2,
    polygon_perimeter_mm,
    polygon_to_shapely,
    round_mm,
    shapely_to_canonical_rings,
    validate_polygon_simple,
)

_COMPASS_SECTORS: tuple[CompassDirection, ...] = (
    CompassDirection.N,
    CompassDirection.NE,
    CompassDirection.E,
    CompassDirection.SE,
    CompassDirection.S,
    CompassDirection.SW,
    CompassDirection.W,
    CompassDirection.NW,
)


def azimuth_to_compass(azimuth_deg: float) -> CompassDirection:
    """Map clockwise bearing from True North [0, 360) to 8-point compass sector."""
    idx = int(((azimuth_deg % 360.0) + 22.5) // 45.0) % 8
    return _COMPASS_SECTORS[idx]


@dataclass(frozen=True, slots=True)
class PlotEdgeInfo:
    index: int
    start: Point2D
    end: Point2D
    length_mm: float
    outward_azimuth_deg: float
    compass_direction: CompassDirection
    is_road_edge: bool


@dataclass(frozen=True, slots=True)
class PlotAnalysis:
    plot_id: str
    area_mm2: float
    area_m2: float
    perimeter_mm: float
    bbox: BBox2D
    is_valid_simple: bool
    validation_error: str | None
    edges: tuple[PlotEdgeInfo, ...]
    buildable_envelope: ShapelyPolygon | None
    buildable_rings: tuple[tuple[tuple[float, float], ...], tuple[tuple[tuple[float, float], ...], ...]]
    buildable_area_mm2: float
    buildable_area_m2: float


def _edge_setback_mm(
    edge_index: int, n_edges: int, setbacks: Setbacks, edge_outward: Vec2D, front_outward: Vec2D
) -> int:
    """Resolve setback distance for an arbitrary plot edge relative to ``front_edge_index``."""
    if edge_index == setbacks.front_edge_index:
        return setbacks.front_mm
    if n_edges == 4:
        rel = (edge_index - setbacks.front_edge_index) % 4
        # CCW outer ring: front=0, right=1, rear=2, left=3
        return {1: setbacks.right_mm, 2: setbacks.rear_mm, 3: setbacks.left_mm}[rel]
    # General polygon: classify edge outward normal relative to front outward normal
    dot = edge_outward.dot(front_outward)
    cross = front_outward.cross(edge_outward)
    if dot > 0.5:
        return setbacks.front_mm
    if dot < -0.5:
        return setbacks.rear_mm
    return setbacks.right_mm if cross > 0 else setbacks.left_mm


def _compute_buildable_envelope(
    plot_poly: ShapelyPolygon, outer: list[Point2D], setbacks: Setbacks
) -> ShapelyPolygon | None:
    """Clip the plot polygon by inward half-planes for each edge's declared setback."""
    n = len(outer)
    minx, miny, maxx, maxy = plot_poly.bounds
    span = max(maxx - minx, maxy - miny, 1.0) * 4.0

    front_seg = Segment2D(outer[setbacks.front_edge_index], outer[(setbacks.front_edge_index + 1) % n])
    front_outward = front_seg.direction.perp_right()  # CCW outer ring -> right is outward

    envelope: ShapelyPolygon = plot_poly
    for i in range(n):
        seg = Segment2D(outer[i], outer[(i + 1) % n])
        d = seg.direction
        inward = d.perp_left()
        outward = d.perp_right()
        sb = _edge_setback_mm(i, n, setbacks, outward, front_outward)
        if sb <= 0:
            continue
        # Half-plane polygon covering everything >= sb inward from edge i
        anchor = Vec2D.from_point(seg.start) + inward.scale(float(sb))
        p0 = anchor - d.scale(span)
        p1 = anchor + d.scale(span)
        p2 = p1 + inward.scale(span)
        p3 = p0 + inward.scale(span)
        half_plane = ShapelyPolygon([(p0.x, p0.y), (p1.x, p1.y), (p2.x, p2.y), (p3.x, p3.y)])
        clipped = envelope.intersection(half_plane)
        if clipped.is_empty or not isinstance(clipped, ShapelyPolygon) or clipped.area <= 0.0:
            return None
        envelope = clipped
    return envelope


def analyze_plot(model: BuildingModel) -> PlotAnalysis:
    """Compute deterministic plot measurements, orientations, and buildable envelope."""
    plot = model.site.plot
    outer = plot.boundary.outer
    n = len(outer)
    road_set = set(plot.road_edge_indices)
    true_north_deg = model.site.true_north_deg

    is_simple, err = validate_polygon_simple(plot.boundary)
    sp = polygon_to_shapely(plot.boundary)
    area_mm2 = polygon_area_mm2(plot.boundary)
    perimeter_mm = polygon_perimeter_mm(plot.boundary)
    bbox = BBox2D.from_points(outer)

    edges: list[PlotEdgeInfo] = []
    for i in range(n):
        a, b = outer[i], outer[(i + 1) % n]
        seg = Segment2D(a, b)
        # CCW outer ring -> outward normal is perp_right
        outward = seg.direction.perp_right()
        # Project-north (+Y) clockwise bearing = (90 - angle_ccw_from_+X) % 360
        proj_cw_from_y = (90.0 - outward.angle_deg()) % 360.0
        # True north is true_north_deg clockwise from project +Y, so bearing from true north is:
        azimuth = round_mm((proj_cw_from_y - true_north_deg) % 360.0)
        edges.append(
            PlotEdgeInfo(
                index=i,
                start=a,
                end=b,
                length_mm=round_mm(seg.length),
                outward_azimuth_deg=azimuth,
                compass_direction=azimuth_to_compass(azimuth),
                is_road_edge=i in road_set,
            )
        )

    buildable: ShapelyPolygon | None = None
    if is_simple:
        buildable = _compute_buildable_envelope(sp, outer, plot.setbacks) if plot.setbacks is not None else sp

    buildable_area_mm2 = round_mm(buildable.area) if buildable is not None else 0.0
    buildable_rings = shapely_to_canonical_rings(buildable) if buildable is not None else ((), ())

    return PlotAnalysis(
        plot_id=plot.id,
        area_mm2=round_mm(area_mm2),
        area_m2=round(area_mm2 / 1_000_000.0, 4),
        perimeter_mm=perimeter_mm,
        bbox=bbox,
        is_valid_simple=is_simple,
        validation_error=err,
        edges=tuple(edges),
        buildable_envelope=buildable,
        buildable_rings=buildable_rings,
        buildable_area_mm2=buildable_area_mm2,
        buildable_area_m2=round(buildable_area_mm2 / 1_000_000.0, 4),
    )
