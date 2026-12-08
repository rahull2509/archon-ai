from __future__ import annotations

import pytest
from pydantic import ValidationError

from archon_cbm.primitives import MAX_COORDINATE_MM, Point2D, Polygon2D, Polyline2D, signed_area_x2

SQUARE_CCW = [(0, 0), (1000, 0), (1000, 1000), (0, 1000)]


def test_point_requires_strict_integers() -> None:
    assert Point2D(x=1, y=-2).as_tuple() == (1, -2)
    with pytest.raises(ValidationError):
        Point2D.model_validate({"x": 1.5, "y": 0})
    with pytest.raises(ValidationError):
        Point2D.model_validate({"x": "10", "y": 0})
    with pytest.raises(ValidationError):
        Point2D.model_validate({"x": True, "y": 0})


def test_point_bounds() -> None:
    Point2D(x=MAX_COORDINATE_MM, y=-MAX_COORDINATE_MM)
    with pytest.raises(ValidationError):
        Point2D(x=MAX_COORDINATE_MM + 1, y=0)


def test_signed_area_is_exact() -> None:
    pts = [Point2D(x=x, y=y) for x, y in SQUARE_CCW]
    assert signed_area_x2(pts) == 2_000_000
    assert signed_area_x2(list(reversed(pts))) == -2_000_000


def test_polygon_valid_ccw_with_cw_hole() -> None:
    poly = Polygon2D.from_coords(
        [(0, 0), (4000, 0), (4000, 4000), (0, 4000)],
        [[(1000, 1000), (1000, 2000), (2000, 2000), (2000, 1000)]],
        normalize_orientation=False,
    )
    assert poly.area_x2() == 2 * (16_000_000 - 1_000_000)


def test_polygon_rejects_clockwise_outer_without_normalisation() -> None:
    with pytest.raises(ValidationError, match="counter-clockwise"):
        Polygon2D.from_coords(list(reversed(SQUARE_CCW)), normalize_orientation=False)


def test_polygon_from_coords_normalises_orientation() -> None:
    poly = Polygon2D.from_coords(
        list(reversed(SQUARE_CCW)),
        [[(100, 100), (200, 100), (200, 200), (100, 200)]],  # CCW hole -> must flip to CW
    )
    assert signed_area_x2(poly.outer) > 0
    assert signed_area_x2(poly.holes[0]) < 0


@pytest.mark.parametrize(
    ("coords", "message"),
    [
        ([(0, 0), (1000, 0), (1000, 1000), (0, 0)], "duplicate"),  # explicitly closed ring
        ([(0, 0), (0, 0), (1000, 0), (0, 1000)], "duplicate"),
        ([(0, 0), (1000, 0), (2000, 0)], "zero area"),
    ],
)
def test_polygon_rejects_degenerate_rings(coords: list[tuple[int, int]], message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        Polygon2D.from_coords(coords)


def test_polygon_rejects_too_few_points() -> None:
    with pytest.raises(ValidationError):
        Polygon2D.from_coords([(0, 0), (1, 1)])


def test_polyline_rejects_duplicates() -> None:
    Polyline2D(points=[Point2D(x=0, y=0), Point2D(x=10, y=0)])
    with pytest.raises(ValidationError, match="duplicate"):
        Polyline2D(points=[Point2D(x=0, y=0), Point2D(x=0, y=0)])


def test_primitives_are_immutable() -> None:
    p = Point2D(x=0, y=0)
    with pytest.raises(ValidationError):
        p.x = 5  # type: ignore[misc]
