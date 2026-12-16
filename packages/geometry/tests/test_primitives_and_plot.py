from __future__ import annotations

import math

import pytest

from archon_cbm.entities import CompassDirection
from archon_cbm.primitives import Point2D, Polygon2D
from archon_geometry import (
    BBox2D,
    IntersectionKind,
    Point3D,
    Ray2D,
    Segment2D,
    Transform2D,
    Vec2D,
    Vec3D,
    analyze_plot,
    azimuth_to_compass,
    extend_segment_to_line,
    intersect_segments,
    orient2d,
    polygon_area_mm2,
    polygon_perimeter_mm,
    trim_segment_at,
    validate_polygon_simple,
)
from fixtures_helper import build_two_room_house


def test_point3d_and_vector_operations() -> None:
    p1 = Point3D(0, 0, 0)
    p2 = Point3D(3000, 4000, 0)
    assert p1.distance_to(p2) == pytest.approx(5000.0)
    assert p2.to_2d() == Point2D(x=3000, y=4000)
    with pytest.raises(TypeError):
        Point3D(1.5, 0, 0)  # type: ignore[arg-type]

    v1 = Vec2D(1.0, 0.0)
    v2 = Vec2D(0.0, 1.0)
    assert v1.dot(v2) == 0.0
    assert v1.cross(v2) == 1.0
    assert v1.angle_between_deg(v2) == pytest.approx(90.0)
    assert v1.signed_angle_deg(v2) == pytest.approx(90.0)
    assert v1.perp_left() == Vec2D(0.0, 1.0)
    assert v1.rotate_deg(90.0).rounded_tuple() == (0.0, 1.0)

    u3 = Vec3D(1.0, 0.0, 0.0).cross(Vec3D(0.0, 1.0, 0.0))
    assert u3 == Vec3D(0.0, 0.0, 1.0)
    assert u3.unit().norm() == pytest.approx(1.0)


def test_exact_segment_intersections_without_float_drift() -> None:
    # Large coordinates near 100 km: exact Python int arithmetic stays exact
    base = 100_000_000
    s1 = Segment2D(Point2D(x=base, y=base), Point2D(x=base + 10_000, y=base + 10_000))
    s2 = Segment2D(Point2D(x=base, y=base + 10_000), Point2D(x=base + 10_000, y=base))
    hit = intersect_segments(s1, s2)
    assert hit.kind is IntersectionKind.PROPER_CROSSING
    assert hit.point == Vec2D(float(base + 5000), float(base + 5000))

    # Endpoint touch
    s3 = Segment2D(Point2D(x=0, y=0), Point2D(x=5000, y=0))
    s4 = Segment2D(Point2D(x=5000, y=0), Point2D(x=5000, y=5000))
    assert intersect_segments(s3, s4).kind is IntersectionKind.ENDPOINT

    # T-junction (endpoint strictly inside host)
    s5 = Segment2D(Point2D(x=2500, y=0), Point2D(x=2500, y=4000))
    assert intersect_segments(s3, s5).kind is IntersectionKind.T_JUNCTION

    # Collinear overlap
    s6 = Segment2D(Point2D(x=2000, y=0), Point2D(x=7000, y=0))
    ov = intersect_segments(s3, s6)
    assert ov.kind is IntersectionKind.COLLINEAR_OVERLAP
    assert ov.overlap_start == Point2D(x=2000, y=0)
    assert ov.overlap_end == Point2D(x=5000, y=0)

    # Disjoint
    s7 = Segment2D(Point2D(x=0, y=1000), Point2D(x=5000, y=1000))
    assert intersect_segments(s3, s7).kind is IntersectionKind.NONE

    # Orientation & exact point containment
    assert orient2d(Point2D(x=0, y=0), Point2D(x=10, y=0), Point2D(x=5, y=1)) > 0
    assert s3.contains_point_exact(Point2D(x=2500, y=0), strict_interior=True)
    assert not s3.contains_point_exact(Point2D(x=2500, y=1), strict_interior=True)
    assert s3.distance_to_point(Point2D(x=2500, y=1000)) == pytest.approx(1000.0)


def test_ray_bbox_transform_and_extend_trim() -> None:
    square = Polygon2D.from_coords([(0, 0), (4000, 0), (4000, 4000), (0, 4000)])
    ray = Ray2D(Vec2D(-1000.0, 2000.0), Vec2D(1.0, 0.0))
    hits = ray.intersect_polygon(square)
    assert [h[0] for h in hits] == [1000.0, 5000.0]

    bb = BBox2D.from_points(square.outer)
    assert bb.width == 4000.0
    assert bb.area == 16_000_000.0
    assert bb.contains_point(2000.0, 2000.0)
    assert bb.expand(500.0).width == 5000.0

    tr = Transform2D(tx=1000.0, ty=2000.0, rotation_deg=90.0)
    back = tr.inverse().apply_vec(tr.apply_vec(Vec2D(300.0, 400.0)))
    assert back.rounded_tuple() == (300.0, 400.0)

    assert Transform2D.rotate_point_90_ccw(Point2D(x=1000, y=0)) == Point2D(x=0, y=1000)
    assert Transform2D.rotate_point_90_cw(Point2D(x=0, y=1000)) == Point2D(x=1000, y=0)

    seg_a = Segment2D(Point2D(x=0, y=0), Point2D(x=2000, y=0))
    seg_b = Segment2D(Point2D(x=5000, y=-1000), Point2D(x=5000, y=3000))
    assert extend_segment_to_line(seg_a, seg_b, extend_end=True) == Point2D(x=5000, y=0)

    trimmed = trim_segment_at(Segment2D(Point2D(x=0, y=0), Point2D(x=5000, y=0)), Point2D(x=2000, y=0))
    assert trimmed.end == Point2D(x=2000, y=0)


def test_polygon_metrics_and_plot_analysis_with_setbacks() -> None:
    model = build_two_room_house(true_north_deg=0.0)
    analysis = analyze_plot(model)
    assert analysis.is_valid_simple
    assert analysis.area_mm2 == 300_000_000.0
    assert analysis.area_m2 == 300.0
    assert analysis.perimeter_mm == 70_000.0
    # 15m x 20m plot minus setbacks (front 3m, rear 1.5m, left 1m, right 1m) -> 13m x 15.5m = 201.5 m^2
    assert analysis.buildable_area_m2 == pytest.approx(201.5)
    # Bottom edge (index 0) outward normal points South (180 deg)
    assert analysis.edges[0].compass_direction is CompassDirection.S
    assert analysis.edges[0].is_road_edge is True
    assert analysis.edges[2].compass_direction is CompassDirection.N

    # Rotate true north by 90 deg clockwise -> project +Y is now West
    rotated = analyze_plot(build_two_room_house(true_north_deg=90.0))
    assert rotated.edges[2].compass_direction is CompassDirection.W
    assert azimuth_to_compass(45.0) is CompassDirection.NE

    # Bowtie self-intersecting polygon is rejected by simplicity check
    bowtie = Polygon2D.from_coords([(0, 0), (4000, 0), (4000, 4000), (1000, -1000)])
    ok, err = validate_polygon_simple(bowtie)
    assert not ok
    assert err is not None
    assert polygon_area_mm2(model.site.plot.boundary) == 300_000_000.0
    assert math.isclose(polygon_perimeter_mm(model.site.plot.boundary), 70_000.0)
