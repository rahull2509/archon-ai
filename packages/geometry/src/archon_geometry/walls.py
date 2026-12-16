"""Wall connectivity graph, mitred wall face/solid derivation, intersections, and trim/extend."""

from __future__ import annotations

import math
from collections import defaultdict, deque
from dataclasses import dataclass
from enum import StrEnum

from shapely import STRtree
from shapely.geometry import LineString
from shapely.geometry import Polygon as ShapelyPolygon

from archon_cbm import BuildingModel
from archon_cbm.entities import Wall, WallJoint
from archon_cbm.primitives import Point2D
from archon_geometry.primitives import (
    BBox2D,
    IntersectionKind,
    Segment2D,
    SegmentIntersection,
    Vec2D,
    intersect_lines,
    intersect_segments,
    round_mm,
    shapely_to_canonical_rings,
)

MITRE_LIMIT_FACTOR: float = 2.5


class JunctionKind(StrEnum):
    ORPHAN = "orphan"
    END = "end"
    STRAIGHT = "straight"
    L = "l"
    T = "t"
    X = "x"
    STAR = "star"


@dataclass(frozen=True, slots=True)
class JunctionInfo:
    joint_id: str
    position: Point2D
    degree: int
    kind: JunctionKind
    # Connected wall IDs sorted strictly CCW by outgoing angle from this joint.
    wall_ids_ccw: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class WallGraph:
    level_id: str
    joints: dict[str, WallJoint]
    walls: dict[str, Wall]
    junctions: dict[str, JunctionInfo]
    # Connected components of joint IDs (each sorted, list sorted by smallest joint ID)
    components: tuple[tuple[str, ...], ...]

    @property
    def is_connected(self) -> bool:
        non_orphan = [c for c in self.components if len(c) >= 2]
        return len(non_orphan) <= 1


@dataclass(frozen=True, slots=True)
class WallGeometry:
    wall_id: str
    level_id: str
    centerline: Segment2D
    length_mm: float
    thickness_mm: int
    effective_height_mm: int
    direction: Vec2D
    normal_left: Vec2D
    # Left/right offset face segments (start -> end) with mitred corners
    left_face: tuple[Vec2D, Vec2D]
    right_face: tuple[Vec2D, Vec2D]
    footprint: ShapelyPolygon
    footprint_rings: tuple[tuple[tuple[float, float], ...], tuple[tuple[tuple[float, float], ...], ...]]
    bbox: BBox2D


@dataclass(frozen=True, slots=True)
class WallIntersectionIssue:
    wall_a_id: str
    wall_b_id: str
    intersection: SegmentIntersection


def _wall_outgoing_angle(joint: WallJoint, wall: Wall, joints: dict[str, WallJoint]) -> float:
    other_id = wall.end_joint_id if wall.start_joint_id == joint.id else wall.start_joint_id
    other = joints[other_id]
    return Vec2D.from_points(joint.position, other.position).angle_rad()


def _classify_junction(angles: list[float]) -> JunctionKind:
    deg = len(angles)
    if deg == 0:
        return JunctionKind.ORPHAN
    if deg == 1:
        return JunctionKind.END
    if deg == 2:
        diff = abs(angles[1] - angles[0])
        diff = min(diff, 2.0 * math.pi - diff)
        return JunctionKind.STRAIGHT if abs(diff - math.pi) < math.radians(2.0) else JunctionKind.L
    if deg == 3:
        return JunctionKind.T
    if deg == 4:
        return JunctionKind.X
    return JunctionKind.STAR


def build_wall_graph(model: BuildingModel, level_id: str) -> WallGraph:
    """Build the deterministic per-level planar wall connectivity graph."""
    joints = {j.id: j for j in model.wall_joints.values() if j.level_id == level_id}
    walls = {
        w.id: w
        for w in model.walls.values()
        if w.level_id == level_id
        and w.start_joint_id in joints
        and w.end_joint_id in joints
        and joints[w.start_joint_id].position != joints[w.end_joint_id].position
    }

    incident: dict[str, list[str]] = defaultdict(list)
    adj_joints: dict[str, set[str]] = defaultdict(set)
    for wid, w in sorted(walls.items()):
        incident[w.start_joint_id].append(wid)
        incident[w.end_joint_id].append(wid)
        adj_joints[w.start_joint_id].add(w.end_joint_id)
        adj_joints[w.end_joint_id].add(w.start_joint_id)

    junctions: dict[str, JunctionInfo] = {}
    for jid in sorted(joints):
        j = joints[jid]
        wids = incident.get(jid, [])
        wids_sorted = sorted(wids, key=lambda wid: (_wall_outgoing_angle(j, walls[wid], joints), wid))
        angles = [_wall_outgoing_angle(j, walls[wid], joints) for wid in wids_sorted]
        junctions[jid] = JunctionInfo(
            joint_id=jid,
            position=j.position,
            degree=len(wids_sorted),
            kind=_classify_junction(angles),
            wall_ids_ccw=tuple(wids_sorted),
        )

    # Connected components via BFS
    visited: set[str] = set()
    components: list[tuple[str, ...]] = []
    for jid in sorted(joints):
        if jid in visited:
            continue
        comp: list[str] = []
        q: deque[str] = deque([jid])
        visited.add(jid)
        while q:
            curr = q.popleft()
            comp.append(curr)
            for nxt in sorted(adj_joints.get(curr, ())):
                if nxt not in visited:
                    visited.add(nxt)
                    q.append(nxt)
        components.append(tuple(sorted(comp)))
    components.sort(key=lambda c: c[0])

    return WallGraph(
        level_id=level_id,
        joints=joints,
        walls=walls,
        junctions=junctions,
        components=tuple(components),
    )


def _mitre_corner(
    *,
    joint_pos: Vec2D,
    dir_out: Vec2D,
    half_t: float,
    side_sign: float,
    neighbor_dir_out: Vec2D,
    neighbor_half_t: float,
    neighbor_side_sign: float,
) -> Vec2D:
    """Intersect offset face of this wall with adjacent wall's face at a shared joint."""
    # Offset line for this wall: joint_pos + side_sign * perp_left(dir_out) * half_t + t * dir_out
    n1 = dir_out.perp_left().scale(side_sign * half_t)
    p1 = joint_pos + n1

    n2 = neighbor_dir_out.perp_left().scale(neighbor_side_sign * neighbor_half_t)
    p2 = joint_pos + n2

    hit = intersect_lines(p1, dir_out, p2, neighbor_dir_out)
    if hit is None:
        return p1
    limit = MITRE_LIMIT_FACTOR * max(half_t, neighbor_half_t) * 2.0
    if (hit - joint_pos).norm() > limit:
        return p1
    return hit


def _build_wall_footprint(
    *,
    pa: Vec2D,
    pb: Vec2D,
    n_left: Vec2D,
    half_t: float,
    start_left: Vec2D,
    start_right: Vec2D,
    end_left: Vec2D,
    end_right: Vec2D,
    start_deg: int,
    end_deg: int,
) -> tuple[ShapelyPolygon, Vec2D, Vec2D, Vec2D, Vec2D]:
    """Build a valid wall footprint polygon including joint-core vertices at degree>=2 junctions."""
    pts: list[tuple[float, float]] = []
    if start_deg >= 2:
        pts.append(pa.rounded_tuple())
    pts.extend([start_right.rounded_tuple(), end_right.rounded_tuple()])
    if end_deg >= 2:
        pts.append(pb.rounded_tuple())
    pts.extend([end_left.rounded_tuple(), start_left.rounded_tuple()])
    fp = ShapelyPolygon(pts)
    if fp.is_valid and fp.area > 0.0:
        return fp, start_left, start_right, end_left, end_right
    # Fallback to clean butt rectangle for degenerate ultra-short walls
    sl = pa + n_left.scale(half_t)
    sr = pa - n_left.scale(half_t)
    el = pb + n_left.scale(half_t)
    er = pb - n_left.scale(half_t)
    butt = ShapelyPolygon([sr.rounded_tuple(), er.rounded_tuple(), el.rounded_tuple(), sl.rounded_tuple()])
    return butt, sl, sr, el, er


def compute_wall_geometries(model: BuildingModel, graph: WallGraph) -> dict[str, WallGeometry]:
    """Derive wall centerlines, offset faces, mitred corners, and 2D footprint polygons."""
    level = model.levels.get(graph.level_id)
    default_h = level.default_wall_height_mm if level is not None else 3000

    out_dir: dict[tuple[str, str], Vec2D] = {}
    for wid, w in graph.walls.items():
        d = Vec2D.from_points(
            graph.joints[w.start_joint_id].position, graph.joints[w.end_joint_id].position
        ).unit()
        out_dir[(w.start_joint_id, wid)] = d
        out_dir[(w.end_joint_id, wid)] = -d

    result: dict[str, WallGeometry] = {}
    for wid in sorted(graph.walls):
        w = graph.walls[wid]
        seg = Segment2D(graph.joints[w.start_joint_id].position, graph.joints[w.end_joint_id].position)
        d, n_left, half_t = seg.direction, seg.normal_left, w.thickness_mm / 2.0
        eff_h = w.height_mm if w.height_mm is not None else default_h
        pa, pb = Vec2D.from_point(seg.start), Vec2D.from_point(seg.end)

        start_left, start_right = pa + n_left.scale(half_t), pa - n_left.scale(half_t)
        end_left, end_right = pb + n_left.scale(half_t), pb - n_left.scale(half_t)

        j_start = graph.junctions[w.start_joint_id]
        if j_start.degree >= 2:
            ring = j_start.wall_ids_ccw
            idx = ring.index(wid)
            ccw_nb, cw_nb = ring[(idx + 1) % len(ring)], ring[(idx - 1) % len(ring)]
            start_left = _mitre_corner(
                joint_pos=pa,
                dir_out=d,
                half_t=half_t,
                side_sign=1.0,
                neighbor_dir_out=out_dir[(w.start_joint_id, ccw_nb)],
                neighbor_half_t=graph.walls[ccw_nb].thickness_mm / 2.0,
                neighbor_side_sign=-1.0,
            )
            start_right = _mitre_corner(
                joint_pos=pa,
                dir_out=d,
                half_t=half_t,
                side_sign=-1.0,
                neighbor_dir_out=out_dir[(w.start_joint_id, cw_nb)],
                neighbor_half_t=graph.walls[cw_nb].thickness_mm / 2.0,
                neighbor_side_sign=1.0,
            )

        j_end = graph.junctions[w.end_joint_id]
        if j_end.degree >= 2:
            ring = j_end.wall_ids_ccw
            idx = ring.index(wid)
            ccw_nb, cw_nb = ring[(idx + 1) % len(ring)], ring[(idx - 1) % len(ring)]
            end_right = _mitre_corner(
                joint_pos=pb,
                dir_out=-d,
                half_t=half_t,
                side_sign=1.0,
                neighbor_dir_out=out_dir[(w.end_joint_id, ccw_nb)],
                neighbor_half_t=graph.walls[ccw_nb].thickness_mm / 2.0,
                neighbor_side_sign=-1.0,
            )
            end_left = _mitre_corner(
                joint_pos=pb,
                dir_out=-d,
                half_t=half_t,
                side_sign=-1.0,
                neighbor_dir_out=out_dir[(w.end_joint_id, cw_nb)],
                neighbor_half_t=graph.walls[cw_nb].thickness_mm / 2.0,
                neighbor_side_sign=1.0,
            )

        fp, start_left, start_right, end_left, end_right = _build_wall_footprint(
            pa=pa,
            pb=pb,
            n_left=n_left,
            half_t=half_t,
            start_left=start_left,
            start_right=start_right,
            end_left=end_left,
            end_right=end_right,
            start_deg=j_start.degree,
            end_deg=j_end.degree,
        )
        rings = shapely_to_canonical_rings(fp)
        result[wid] = WallGeometry(
            wall_id=wid,
            level_id=graph.level_id,
            centerline=seg,
            length_mm=round_mm(seg.length),
            thickness_mm=w.thickness_mm,
            effective_height_mm=eff_h,
            direction=d,
            normal_left=n_left,
            left_face=(start_left, end_left),
            right_face=(start_right, end_right),
            footprint=fp,
            footprint_rings=rings,
            bbox=BBox2D.from_points(rings[0]),
        )
    return result


def detect_wall_intersections(graph: WallGraph) -> list[WallIntersectionIssue]:
    """Detect all illegal wall crossings, unsplit T-junctions, and collinear overlaps via STRtree."""
    wids = sorted(graph.walls)
    if len(wids) < 2:
        return []

    segments: list[Segment2D] = []
    lines: list[LineString] = []
    for wid in wids:
        w = graph.walls[wid]
        a = graph.joints[w.start_joint_id].position
        b = graph.joints[w.end_joint_id].position
        segments.append(Segment2D(a, b))
        lines.append(LineString([(a.x, a.y), (b.x, b.y)]))

    tree = STRtree(lines)
    issues: list[WallIntersectionIssue] = []
    seen_pairs: set[tuple[int, int]] = set()

    for i, line in enumerate(lines):
        candidates = tree.query(line)
        for j_raw in candidates:
            j = int(j_raw)
            if j <= i or (i, j) in seen_pairs:
                continue
            seen_pairs.add((i, j))
            w_a = graph.walls[wids[i]]
            w_b = graph.walls[wids[j]]
            inter = intersect_segments(segments[i], segments[j])
            if inter.kind is IntersectionKind.NONE:
                continue
            shared_joints = {w_a.start_joint_id, w_a.end_joint_id} & {w_b.start_joint_id, w_b.end_joint_id}
            if inter.kind is IntersectionKind.ENDPOINT and shared_joints:
                continue
            issues.append(WallIntersectionIssue(wall_a_id=w_a.id, wall_b_id=w_b.id, intersection=inter))

    issues.sort(key=lambda item: (item.wall_a_id, item.wall_b_id))
    return issues


def extend_segment_to_line(seg: Segment2D, target: Segment2D, *, extend_end: bool = True) -> Point2D | None:
    """Compute exact integer-rounded intersection extending ``seg`` to meet ``target``'s line."""
    hit = intersect_lines(
        Vec2D.from_point(seg.start),
        seg.direction,
        Vec2D.from_point(target.start),
        target.direction,
    )
    if hit is None:
        return None
    # Verify hit lies in the extension direction (t > 1 for end, t < 0 for start)
    t = seg.project_param(hit)
    if extend_end and t < 1.0 - 1e-6:
        return None
    if not extend_end and t > 1e-6:
        return None
    return hit.to_int_point()


def trim_segment_at(seg: Segment2D, cut_point: Point2D, *, keep_start: bool = True) -> Segment2D:
    """Trim a segment at an exact interior point on the segment."""
    if not seg.contains_point_exact(cut_point, strict_interior=True):
        raise ValueError(f"cut_point {cut_point} does not lie strictly on segment")
    return Segment2D(seg.start, cut_point) if keep_start else Segment2D(cut_point, seg.end)
