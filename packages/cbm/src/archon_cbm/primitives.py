"""Geometric primitives and unit-carrying scalar types for the CBM.

Canonical unit: **millimetres (mm)**. All *authored* coordinates and lengths are
integers in mm. Integer storage makes equality, hashing, snapping and orientation
tests exact and platform independent. Derived geometry (junction mitres, offsets,
room faces, meshes) is computed by the geometry kernel in floating point and is
never written back into the authoritative model.

Coordinate frame: right-handed, project-local. +X = project east, +Y = project
north, +Z = up. The relation to true north lives on :class:`archon_cbm.entities.Site`.

This module enforces cheap, exact invariants only (ring closure, duplicate
vertices, orientation, non-zero area). Polygon *simplicity* (no
self-intersection) and hole containment are validated by the geometry kernel.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

MAX_COORDINATE_MM = 1_000_000_000  # 1,000 km from project origin
MAX_LENGTH_MM = 1_000_000  # 1 km: upper bound for any single element dimension
MAX_ELEVATION_MM = 2_000_000  # +/- 2 km
MAX_RING_VERTICES = 10_000
MAX_HOLES = 1_000

Coordinate = Annotated[int, Field(strict=True, ge=-MAX_COORDINATE_MM, le=MAX_COORDINATE_MM)]
LengthMM = Annotated[int, Field(strict=True, gt=0, le=MAX_LENGTH_MM)]
NonNegativeLengthMM = Annotated[int, Field(strict=True, ge=0, le=MAX_LENGTH_MM)]
OffsetMM = Annotated[int, Field(strict=True, ge=-MAX_LENGTH_MM, le=MAX_LENGTH_MM)]
ElevationMM = Annotated[int, Field(strict=True, ge=-MAX_ELEVATION_MM, le=MAX_ELEVATION_MM)]
AreaMM2 = Annotated[int, Field(strict=True, gt=0)]
AngleDeg = Annotated[float, Field(ge=0.0, lt=360.0, allow_inf_nan=False)]
SlopeDeg = Annotated[float, Field(ge=0.0, le=75.0, allow_inf_nan=False)]


class Primitive(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Point2D(Primitive):
    x: Coordinate
    y: Coordinate

    def as_tuple(self) -> tuple[int, int]:
        return (self.x, self.y)


class Size3D(Primitive):
    width_mm: LengthMM
    depth_mm: LengthMM
    height_mm: LengthMM


def signed_area_x2(ring: Sequence[Point2D]) -> int:
    """Exact twice-signed-area (shoelace). Positive = counter-clockwise."""
    total = 0
    n = len(ring)
    for i in range(n):
        a = ring[i]
        b = ring[(i + 1) % n]
        total += a.x * b.y - b.x * a.y
    return total


def _check_ring(ring: Sequence[Point2D], label: str) -> int:
    if len(ring) < 3:
        raise ValueError(f"{label}: a ring needs at least 3 vertices")
    if len(ring) > MAX_RING_VERTICES:
        raise ValueError(f"{label}: too many vertices ({len(ring)} > {MAX_RING_VERTICES})")
    for i in range(len(ring)):
        if ring[i] == ring[(i + 1) % len(ring)]:
            raise ValueError(
                f"{label}: consecutive duplicate vertex at index {i} "
                "(rings are implicitly closed; do not repeat the first vertex)"
            )
    area = signed_area_x2(ring)
    if area == 0:
        raise ValueError(f"{label}: ring has zero area (degenerate)")
    return area


class Polygon2D(Primitive):
    """Simple polygon with optional holes.

    Rings are implicitly closed. Outer ring must be counter-clockwise, holes clockwise.
    """

    outer: list[Point2D] = Field(min_length=3, max_length=MAX_RING_VERTICES)
    holes: list[list[Point2D]] = Field(default_factory=list, max_length=MAX_HOLES)

    @model_validator(mode="after")
    def _validate_rings(self) -> Self:
        if _check_ring(self.outer, "outer") < 0:
            raise ValueError("outer ring must be counter-clockwise")
        for idx, hole in enumerate(self.holes):
            if _check_ring(hole, f"hole[{idx}]") > 0:
                raise ValueError(f"hole[{idx}] must be clockwise")
        return self

    @classmethod
    def from_coords(
        cls,
        outer: Sequence[tuple[int, int]],
        holes: Sequence[Sequence[tuple[int, int]]] = (),
        *,
        normalize_orientation: bool = True,
    ) -> Polygon2D:
        """Build a polygon from coordinate tuples, optionally fixing ring orientation.

        This is the sanctioned normalisation entry point for imports and AI output;
        direct validation never silently reorders vertices.
        """
        outer_pts = [Point2D(x=x, y=y) for x, y in outer]
        hole_pts = [[Point2D(x=x, y=y) for x, y in h] for h in holes]
        if normalize_orientation:
            if len(outer_pts) >= 3 and signed_area_x2(outer_pts) < 0:
                outer_pts.reverse()
            for h in hole_pts:
                if len(h) >= 3 and signed_area_x2(h) > 0:
                    h.reverse()
        return cls(outer=outer_pts, holes=hole_pts)

    def area_x2(self) -> int:
        """Exact twice-area in mm^2 (outer minus holes). Assumes a valid simple polygon."""
        return signed_area_x2(self.outer) + sum(signed_area_x2(h) for h in self.holes)


class Polyline2D(Primitive):
    points: list[Point2D] = Field(min_length=2, max_length=MAX_RING_VERTICES)

    @model_validator(mode="after")
    def _no_duplicates(self) -> Self:
        for i in range(len(self.points) - 1):
            if self.points[i] == self.points[i + 1]:
                raise ValueError(f"consecutive duplicate vertex at index {i}")
        return self
