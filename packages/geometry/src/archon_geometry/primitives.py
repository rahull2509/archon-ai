"""Deterministic 2D/3D geometry primitives, exact integer predicates, and polygon utilities.

Authored coordinates live in strict integer millimetres (reusing ``archon_cbm.primitives``).
Exact predicates (orientation, collinearity, segment intersection) use Python's arbitrary-
precision integers to eliminate floating-point drift. Derived float outputs are rounded at
the kernel boundary to 0.01 mm (``DERIVED_ROUND_DECIMALS = 2``).
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

from shapely.geometry import LinearRing, Point
from shapely.geometry import Polygon as ShapelyPolygon
from shapely.validation import explain_validity

from archon_cbm.primitives import Point2D, Polygon2D

DERIVED_EPS_MM: float = 0.5
DERIVED_ROUND_DECIMALS: int = 2
_PARALLEL_EPS: float = 1e-12


def round_mm(value: float) -> float:
    """Round derived floating-point millimetre coordinates to canonical 0.01 mm precision."""
    rounded = round(value, DERIVED_ROUND_DECIMALS)
    return 0.0 if rounded == 0.0 else rounded


@dataclass(frozen=True, slots=True)
class Point3D:
    """Authored or exact-mm 3D point (+X east, +Y north, +Z up)."""

    x: int
    y: int
    z: int

    def __post_init__(self) -> None:
        for attr in ("x", "y", "z"):
            val = getattr(self, attr)
            if isinstance(val, bool) or not isinstance(val, int):
                raise TypeError(f"Point3D.{attr} must be a strict int, got {type(val).__name__}")

    def to_2d(self) -> Point2D:
        return Point2D(x=self.x, y=self.y)

    def as_tuple(self) -> tuple[int, int, int]:
        return (self.x, self.y, self.z)

    def distance_to(self, other: Point3D) -> float:
        return math.sqrt((other.x - self.x) ** 2 + (other.y - self.y) ** 2 + (other.z - self.z) ** 2)


@dataclass(frozen=True, slots=True)
class Vec2D:
    """Derived 2D vector (floating point, mm or dimensionless unit vector)."""

    x: float
    y: float

    @classmethod
    def from_points(cls, a: Point2D, b: Point2D) -> Vec2D:
        return cls(float(b.x - a.x), float(b.y - a.y))

    @classmethod
    def from_point(cls, p: Point2D) -> Vec2D:
        return cls(float(p.x), float(p.y))

    def __add__(self, other: Vec2D) -> Vec2D:
        return Vec2D(self.x + other.x, self.y + other.y)

    def __sub__(self, other: Vec2D) -> Vec2D:
        return Vec2D(self.x - other.x, self.y - other.y)

    def __neg__(self) -> Vec2D:
        return Vec2D(-self.x, -self.y)

    def scale(self, factor: float) -> Vec2D:
        return Vec2D(self.x * factor, self.y * factor)

    def dot(self, other: Vec2D) -> float:
        return self.x * other.x + self.y * other.y

    def cross(self, other: Vec2D) -> float:
        return self.x * other.y - self.y * other.x

    def norm_sq(self) -> float:
        return self.x * self.x + self.y * self.y

    def norm(self) -> float:
        return math.hypot(self.x, self.y)

    def unit(self) -> Vec2D:
        length = self.norm()
        if length == 0.0:
            raise ValueError("cannot normalize zero vector")
        return Vec2D(self.x / length, self.y / length)

    def perp_left(self) -> Vec2D:
        """Rotate +90 deg CCW: (-y, x)."""
        return Vec2D(-self.y, self.x)

    def perp_right(self) -> Vec2D:
        """Rotate -90 deg CW: (y, -x)."""
        return Vec2D(self.y, -self.x)

    def angle_rad(self) -> float:
        """Canonical angle in [0, 2*pi) measured CCW from +X."""
        ang = math.atan2(self.y, self.x)
        return ang if ang >= 0.0 else ang + 2.0 * math.pi

    def angle_deg(self) -> float:
        return math.degrees(self.angle_rad()) % 360.0

    def rotate_deg(self, deg: float) -> Vec2D:
        rad = math.radians(deg)
        c, s = math.cos(rad), math.sin(rad)
        return Vec2D(self.x * c - self.y * s, self.x * s + self.y * c)

    def angle_between_deg(self, other: Vec2D) -> float:
        n1, n2 = self.norm(), other.norm()
        if n1 == 0.0 or n2 == 0.0:
            raise ValueError("angle undefined for zero vector")
        cos_theta = max(-1.0, min(1.0, self.dot(other) / (n1 * n2)))
        return math.degrees(math.acos(cos_theta))

    def signed_angle_deg(self, other: Vec2D) -> float:
        if self.norm() == 0.0 or other.norm() == 0.0:
            raise ValueError("angle undefined for zero vector")
        return math.degrees(math.atan2(self.cross(other), self.dot(other)))

    def rounded_tuple(self) -> tuple[float, float]:
        return (round_mm(self.x), round_mm(self.y))

    def to_int_point(self) -> Point2D:
        return Point2D(x=round(self.x), y=round(self.y))


@dataclass(frozen=True, slots=True)
class Vec3D:
    """Derived 3D vector."""

    x: float
    y: float
    z: float

    def __add__(self, other: Vec3D) -> Vec3D:
        return Vec3D(self.x + other.x, self.y + other.y, self.z + other.z)

    def __sub__(self, other: Vec3D) -> Vec3D:
        return Vec3D(self.x - other.x, self.y - other.y, self.z - other.z)

    def scale(self, factor: float) -> Vec3D:
        return Vec3D(self.x * factor, self.y * factor, self.z * factor)

    def dot(self, other: Vec3D) -> float:
        return self.x * other.x + self.y * other.y + self.z * other.z

    def cross(self, other: Vec3D) -> Vec3D:
        return Vec3D(
            self.y * other.z - self.z * other.y,
            self.z * other.x - self.x * other.z,
            self.x * other.y - self.y * other.x,
        )

    def norm(self) -> float:
        return math.sqrt(self.x * self.x + self.y * self.y + self.z * self.z)

    def unit(self) -> Vec3D:
        n = self.norm()
        if n == 0.0:
            raise ValueError("cannot normalize zero 3D vector")
        return Vec3D(self.x / n, self.y / n, self.z / n)


@dataclass(frozen=True, slots=True)
class BBox2D:
    min_x: float
    min_y: float
    max_x: float
    max_y: float

    @classmethod
    def from_points(cls, points: Sequence[Point2D | Vec2D | tuple[float, float]]) -> BBox2D:
        if not points:
            raise ValueError("BBox2D requires at least one point")
        xs: list[float] = []
        ys: list[float] = []
        for p in points:
            if isinstance(p, tuple):
                xs.append(float(p[0]))
                ys.append(float(p[1]))
            else:
                xs.append(float(p.x))
                ys.append(float(p.y))
        return cls(min(xs), min(ys), max(xs), max(ys))

    @property
    def width(self) -> float:
        return self.max_x - self.min_x

    @property
    def height(self) -> float:
        return self.max_y - self.min_y

    @property
    def area(self) -> float:
        return self.width * self.height

    def intersects(self, other: BBox2D, *, eps: float = 0.0) -> bool:
        return not (
            self.max_x + eps < other.min_x
            or other.max_x + eps < self.min_x
            or self.max_y + eps < other.min_y
            or other.max_y + eps < self.min_y
        )

    def contains_point(self, x: float, y: float, *, eps: float = 0.0) -> bool:
        return self.min_x - eps <= x <= self.max_x + eps and self.min_y - eps <= y <= self.max_y + eps

    def expand(self, margin: float) -> BBox2D:
        return BBox2D(self.min_x - margin, self.min_y - margin, self.max_x + margin, self.max_y + margin)

    def union(self, other: BBox2D) -> BBox2D:
        return BBox2D(
            min(self.min_x, other.min_x),
            min(self.min_y, other.min_y),
            max(self.max_x, other.max_x),
            max(self.max_y, other.max_y),
        )


def orient2d(a: Point2D, b: Point2D, c: Point2D) -> int:
    """Exact integer orientation predicate: >0 CCW, <0 CW, 0 collinear."""
    return (b.x - a.x) * (c.y - a.y) - (b.y - a.y) * (c.x - a.x)


def distance_mm(a: Point2D, b: Point2D) -> float:
    return math.hypot(b.x - a.x, b.y - a.y)


@dataclass(frozen=True, slots=True)
class Segment2D:
    """Line segment between two exact integer-mm endpoints."""

    start: Point2D
    end: Point2D

    @property
    def dx(self) -> int:
        return self.end.x - self.start.x

    @property
    def dy(self) -> int:
        return self.end.y - self.start.y

    @property
    def length_sq(self) -> int:
        return self.dx * self.dx + self.dy * self.dy

    @property
    def length(self) -> float:
        return math.hypot(self.dx, self.dy)

    @property
    def is_degenerate(self) -> bool:
        return self.start == self.end

    @property
    def direction(self) -> Vec2D:
        return Vec2D(float(self.dx), float(self.dy)).unit()

    @property
    def normal_left(self) -> Vec2D:
        return self.direction.perp_left()

    @property
    def midpoint(self) -> Vec2D:
        return Vec2D((self.start.x + self.end.x) / 2.0, (self.start.y + self.end.y) / 2.0)

    @property
    def bbox(self) -> BBox2D:
        return BBox2D(
            float(min(self.start.x, self.end.x)),
            float(min(self.start.y, self.end.y)),
            float(max(self.start.x, self.end.x)),
            float(max(self.start.y, self.end.y)),
        )

    def contains_point_exact(self, p: Point2D, *, strict_interior: bool = False) -> bool:
        """Exact integer check whether ``p`` lies on this segment."""
        if orient2d(self.start, self.end, p) != 0:
            return False
        if strict_interior and p in {self.start, self.end}:
            return False
        return min(self.start.x, self.end.x) <= p.x <= max(self.start.x, self.end.x) and min(
            self.start.y, self.end.y
        ) <= p.y <= max(self.start.y, self.end.y)

    def project_param(self, p: Point2D | Vec2D) -> float:
        """Unclamped projection parameter ``t`` where start=0, end=1."""
        lsq = self.length_sq
        if lsq == 0:
            return 0.0
        px = float(p.x) - float(self.start.x)
        py = float(p.y) - float(self.start.y)
        return (px * self.dx + py * self.dy) / float(lsq)

    def point_at(self, t: float) -> Vec2D:
        return Vec2D(self.start.x + t * self.dx, self.start.y + t * self.dy)

    def distance_to_point(self, p: Point2D | Vec2D) -> float:
        t = max(0.0, min(1.0, self.project_param(p)))
        proj = self.point_at(t)
        return math.hypot(float(p.x) - proj.x, float(p.y) - proj.y)


class IntersectionKind(StrEnum):
    NONE = "none"
    ENDPOINT = "endpoint"
    T_JUNCTION = "t_junction"
    PROPER_CROSSING = "proper_crossing"
    COLLINEAR_OVERLAP = "collinear_overlap"


@dataclass(frozen=True, slots=True)
class SegmentIntersection:
    kind: IntersectionKind
    point: Vec2D | None = None
    overlap_start: Point2D | None = None
    overlap_end: Point2D | None = None


def _axis_key_x(p: Point2D) -> tuple[int, int]:
    return (p.x, p.y)


def _axis_key_y(p: Point2D) -> tuple[int, int]:
    return (p.y, p.x)


def _collinear_intersection(a: Point2D, b: Point2D, c: Point2D, d: Point2D) -> SegmentIntersection:
    key = _axis_key_x if a.x != b.x else _axis_key_y
    a1, b1 = sorted((a, b), key=key)
    c1, d1 = sorted((c, d), key=key)
    lo = max(a1, c1, key=key)
    hi = min(b1, d1, key=key)
    if key(lo) > key(hi):
        return SegmentIntersection(IntersectionKind.NONE)
    if lo == hi:
        return SegmentIntersection(IntersectionKind.ENDPOINT, point=Vec2D.from_point(lo))
    return SegmentIntersection(
        IntersectionKind.COLLINEAR_OVERLAP,
        point=Vec2D((lo.x + hi.x) / 2.0, (lo.y + hi.y) / 2.0),
        overlap_start=lo,
        overlap_end=hi,
    )


def intersect_segments(s1: Segment2D, s2: Segment2D) -> SegmentIntersection:
    """Exact integer-predicate intersection classification between two segments."""
    if not s1.bbox.intersects(s2.bbox):
        return SegmentIntersection(IntersectionKind.NONE)

    a, b = s1.start, s1.end
    c, d = s2.start, s2.end
    o1 = orient2d(a, b, c)
    o2 = orient2d(a, b, d)
    o3 = orient2d(c, d, a)
    o4 = orient2d(c, d, b)

    # Proper interior crossing (strictly opposite sides for both segments)
    if ((o1 > 0 and o2 < 0) or (o1 < 0 and o2 > 0)) and ((o3 > 0 and o4 < 0) or (o3 < 0 and o4 > 0)):
        denom = (b.x - a.x) * (d.y - c.y) - (b.y - a.y) * (d.x - c.x)
        num_t = (c.x - a.x) * (d.y - c.y) - (c.y - a.y) * (d.x - c.x)
        t = num_t / denom
        pt = Vec2D(round_mm(a.x + t * (b.x - a.x)), round_mm(a.y + t * (b.y - a.y)))
        return SegmentIntersection(IntersectionKind.PROPER_CROSSING, point=pt)

    # Collinear case: all four orientations are zero
    if o1 == 0 and o2 == 0 and o3 == 0 and o4 == 0:
        return _collinear_intersection(a, b, c, d)

    # Check shared endpoints first (non-collinear)
    for p1 in (a, b):
        if p1 in (c, d):
            return SegmentIntersection(IntersectionKind.ENDPOINT, point=Vec2D.from_point(p1))

    # T-junction: one endpoint lies strictly inside the other segment
    for endpoint, host in ((c, s1), (d, s1), (a, s2), (b, s2)):
        if host.contains_point_exact(endpoint, strict_interior=True):
            return SegmentIntersection(IntersectionKind.T_JUNCTION, point=Vec2D.from_point(endpoint))

    return SegmentIntersection(IntersectionKind.NONE)


def intersect_lines(p1: Vec2D, d1: Vec2D, p2: Vec2D, d2: Vec2D) -> Vec2D | None:
    """Intersect infinite lines ``p1 + t*d1`` and ``p2 + u*d2``; None if parallel."""
    denom = d1.cross(d2)
    if abs(denom) < _PARALLEL_EPS:
        return None
    diff = p2 - p1
    t = diff.cross(d2) / denom
    return p1 + d1.scale(t)


@dataclass(frozen=True, slots=True)
class Ray2D:
    """2D ray starting at ``origin`` along unit vector ``direction``."""

    origin: Vec2D
    direction: Vec2D

    def __post_init__(self) -> None:
        unit = self.direction.unit()
        object.__setattr__(self, "direction", unit)

    def intersect_segment(self, seg: Segment2D) -> tuple[float, Vec2D] | None:
        """Return ``(distance_t >= 0, hit_point)`` or None."""
        v = Vec2D.from_points(seg.start, seg.end)
        denom = self.direction.cross(v)
        if abs(denom) < _PARALLEL_EPS:
            return None
        diff = Vec2D.from_point(seg.start) - self.origin
        t = diff.cross(v) / denom
        u = diff.cross(self.direction) / denom
        if t >= -1e-9 and -1e-9 <= u <= 1.0 + 1e-9:
            t_clamped = max(0.0, t)
            hit = self.origin + self.direction.scale(t_clamped)
            return (round_mm(t_clamped), Vec2D(round_mm(hit.x), round_mm(hit.y)))
        return None

    def intersect_polygon(self, poly: Polygon2D) -> list[tuple[float, Vec2D]]:
        """Return all ray hits along the polygon's outer ring and holes, sorted by distance."""
        hits: list[tuple[float, Vec2D]] = []
        rings = [poly.outer, *poly.holes]
        for ring in rings:
            n = len(ring)
            for i in range(n):
                seg = Segment2D(ring[i], ring[(i + 1) % n])
                hit = self.intersect_segment(seg)
                if hit is not None:
                    hits.append(hit)
        hits.sort(key=lambda item: (item[0], item[1].x, item[1].y))
        # Deduplicate vertex hits
        deduped: list[tuple[float, Vec2D]] = []
        for item in hits:
            if not deduped or math.hypot(item[1].x - deduped[-1][1].x, item[1].y - deduped[-1][1].y) > 0.05:
                deduped.append(item)
        return deduped


@dataclass(frozen=True, slots=True)
class Transform2D:
    """Rigid 2D transform (translation + rotation)."""

    tx: float = 0.0
    ty: float = 0.0
    rotation_deg: float = 0.0

    def apply_vec(self, v: Vec2D) -> Vec2D:
        r = v.rotate_deg(self.rotation_deg)
        return Vec2D(r.x + self.tx, r.y + self.ty)

    def inverse(self) -> Transform2D:
        inv_rot = (-self.rotation_deg) % 360.0
        inv_t = Vec2D(-self.tx, -self.ty).rotate_deg(inv_rot)
        return Transform2D(tx=inv_t.x, ty=inv_t.y, rotation_deg=inv_rot)

    @staticmethod
    def translate_point_exact(p: Point2D, dx: int, dy: int) -> Point2D:
        return Point2D(x=p.x + dx, y=p.y + dy)

    @staticmethod
    def rotate_point_90_ccw(p: Point2D, *, pivot: Point2D | None = None) -> Point2D:
        pv = pivot if pivot is not None else Point2D(x=0, y=0)
        rx, ry = p.x - pv.x, p.y - pv.y
        return Point2D(x=pv.x - ry, y=pv.y + rx)

    @staticmethod
    def rotate_point_90_cw(p: Point2D, *, pivot: Point2D | None = None) -> Point2D:
        pv = pivot if pivot is not None else Point2D(x=0, y=0)
        rx, ry = p.x - pv.x, p.y - pv.y
        return Point2D(x=pv.x + ry, y=pv.y - rx)


# ----------------------------------------------------------------- Polygon helpers


def polygon_to_shapely(poly: Polygon2D) -> ShapelyPolygon:
    """Convert a CBM ``Polygon2D`` into a Shapely Polygon without modifying vertices."""
    outer = [(float(p.x), float(p.y)) for p in poly.outer]
    holes = [[(float(p.x), float(p.y)) for p in hole] for hole in poly.holes]
    return ShapelyPolygon(outer, holes)


def polygon_area_mm2(poly: Polygon2D) -> float:
    """Exact area in mm^2 using CBM's integer shoelace."""
    return poly.area_x2() / 2.0


def polygon_perimeter_mm(poly: Polygon2D) -> float:
    """Outer boundary perimeter in mm."""
    total = 0.0
    n = len(poly.outer)
    for i in range(n):
        total += distance_mm(poly.outer[i], poly.outer[(i + 1) % n])
    return round_mm(total)


def validate_polygon_simple(poly: Polygon2D) -> tuple[bool, str | None]:
    """Check polygon simplicity and hole containment via GEOS/Shapely."""
    sp = polygon_to_shapely(poly)
    if not sp.is_valid:
        return False, str(explain_validity(sp))
    if not sp.exterior.is_simple:
        return False, "outer ring is self-intersecting"
    for idx, interior in enumerate(sp.interiors):
        if not interior.is_simple:
            return False, f"hole[{idx}] is self-intersecting"
    return True, None


def _canonical_ring(coords: Sequence[tuple[float, float]], *, ccw: bool) -> tuple[tuple[float, float], ...]:
    pts = [(round_mm(x), round_mm(y)) for x, y in coords]
    if len(pts) >= 2 and pts[0] == pts[-1]:
        pts = pts[:-1]
    if len(pts) < 3:
        return tuple(pts)
    ring = LinearRing(pts)
    if ring.is_ccw != ccw:
        pts.reverse()
    # Rotate so lowest (y, x) vertex is first
    start_idx = min(range(len(pts)), key=lambda i: (pts[i][1], pts[i][0]))
    pts = pts[start_idx:] + pts[:start_idx]
    return tuple(pts)


def shapely_to_canonical_rings(
    poly: ShapelyPolygon,
) -> tuple[tuple[tuple[float, float], ...], tuple[tuple[tuple[float, float], ...], ...]]:
    """Return canonical vertex rings: outer CCW from lowest (y, x), holes CW sorted."""
    if poly.is_empty:
        return ((), ())
    outer = _canonical_ring(list(poly.exterior.coords), ccw=True)
    holes = tuple(sorted(_canonical_ring(list(interior.coords), ccw=False) for interior in poly.interiors))
    return (outer, holes)


def polygon_min_width_mm(poly: ShapelyPolygon) -> float:
    """Minimum oriented width of a polygon (smaller side of minimum rotated rectangle)."""
    if poly.is_empty or poly.area <= 0.0:
        return 0.0
    mrr = poly.minimum_rotated_rectangle
    if not isinstance(mrr, ShapelyPolygon):
        return 0.0
    coords = list(mrr.exterior.coords)
    if len(coords) < 5:
        return 0.0
    side_a = math.hypot(coords[1][0] - coords[0][0], coords[1][1] - coords[0][1])
    side_b = math.hypot(coords[2][0] - coords[1][0], coords[2][1] - coords[1][1])
    return round_mm(min(side_a, side_b))


def point_in_shapely_polygon(p: Point2D, poly: ShapelyPolygon) -> bool:
    return bool(poly.contains(Point(float(p.x), float(p.y))))
