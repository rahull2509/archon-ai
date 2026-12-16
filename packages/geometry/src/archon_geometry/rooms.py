"""Room boundary extraction (half-edge planar face traversal) and room adjacency/connectivity."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

from shapely.geometry import Point
from shapely.geometry import Polygon as ShapelyPolygon
from shapely.ops import unary_union

from archon_cbm import BuildingModel
from archon_cbm.entities import RoomBoundaryMode
from archon_geometry.primitives import (
    BBox2D,
    polygon_min_width_mm,
    polygon_to_shapely,
    round_mm,
    shapely_to_canonical_rings,
    validate_polygon_simple,
)
from archon_geometry.walls import WallGeometry, WallGraph


@dataclass(frozen=True, slots=True)
class ExtractedFace:
    """Minimal interior face of the planar wall graph on a single level."""

    face_index: int
    joint_ids: tuple[str, ...]
    wall_ids: tuple[str, ...]
    centerline_polygon: ShapelyPolygon
    net_polygon: ShapelyPolygon
    net_rings: tuple[tuple[tuple[float, float], ...], tuple[tuple[tuple[float, float], ...], ...]]
    area_mm2: float
    perimeter_mm: float


@dataclass(frozen=True, slots=True)
class RoomTopology:
    room_id: str
    level_id: str
    boundary_mode: RoomBoundaryMode
    centerline_polygon: ShapelyPolygon
    net_polygon: ShapelyPolygon
    net_rings: tuple[tuple[tuple[float, float], ...], tuple[tuple[tuple[float, float], ...], ...]]
    area_mm2: float
    area_m2: float
    perimeter_mm: float
    min_width_mm: float
    bbox: BBox2D
    bounding_wall_ids: tuple[str, ...]
    adjacent_room_ids: tuple[str, ...]
    connected_room_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class RoomAdjacencyGraph:
    level_id: str
    # (room_a, room_b) with room_a < room_b -> shared wall IDs
    shared_walls: dict[tuple[str, str], tuple[str, ...]]
    adjacent: dict[str, tuple[str, ...]]
    connected_by_door: dict[str, tuple[str, ...]]


@dataclass(frozen=True, slots=True)
class RoomResolutionIssue:
    room_id: str
    reason: str


def _prune_leaf_walls(graph: WallGraph) -> dict[str, list[str]]:
    """Iteratively strip degree-1 dangling walls from a copy of adjacency for clean cycle extraction."""
    # Map joint_id -> set of active wall_ids
    active_walls = set(graph.walls.keys())
    changed = True
    while changed:
        changed = False
        deg: dict[str, list[str]] = defaultdict(list)
        for wid in active_walls:
            w = graph.walls[wid]
            deg[w.start_joint_id].append(wid)
            deg[w.end_joint_id].append(wid)
        for wids in deg.values():
            if len(wids) == 1:
                active_walls.discard(wids[0])
                changed = True

    # Preserve exact CCW ordering from graph.junctions
    pruned_ccw: dict[str, list[str]] = {}
    for jid, jinfo in graph.junctions.items():
        filtered = [wid for wid in jinfo.wall_ids_ccw if wid in active_walls]
        if filtered:
            pruned_ccw[jid] = filtered
    return pruned_ccw


def _signed_area_2x_coords(coords: list[tuple[int, int]]) -> int:
    total = 0
    n = len(coords)
    for i in range(n):
        x1, y1 = coords[i]
        x2, y2 = coords[(i + 1) % n]
        total += x1 * y2 - x2 * y1
    return total


def _largest_polygon(geom: object) -> ShapelyPolygon:
    if isinstance(geom, ShapelyPolygon):
        return geom
    geoms = getattr(geom, "geoms", ())
    polys = [g for g in geoms if isinstance(g, ShapelyPolygon) and not g.is_empty]
    if not polys:
        return ShapelyPolygon()
    return max(polys, key=lambda p: p.area)


def _trace_raw_faces(
    graph: WallGraph, pruned_ccw: dict[str, list[str]]
) -> list[tuple[tuple[str, ...], tuple[str, ...], ShapelyPolygon]]:
    active_wids = {wid for wids in pruned_ccw.values() for wid in wids}
    if not active_wids:
        return []
    visited: set[tuple[str, str, str]] = set()
    raw_faces: list[tuple[tuple[str, ...], tuple[str, ...], ShapelyPolygon]] = []
    half_edges = [
        he
        for wid in sorted(active_wids)
        for he in (
            (graph.walls[wid].start_joint_id, graph.walls[wid].end_joint_id, wid),
            (graph.walls[wid].end_joint_id, graph.walls[wid].start_joint_id, wid),
        )
    ]
    max_steps = len(half_edges) + 1
    for start_he in half_edges:
        if start_he in visited:
            continue
        cycle_joints: list[str] = []
        cycle_walls: list[str] = []
        curr = start_he
        steps = 0
        while curr not in visited and steps <= max_steps:
            visited.add(curr)
            u, v, wid = curr
            cycle_joints.append(u)
            cycle_walls.append(wid)
            ring = pruned_ccw[v]
            next_wid = ring[(ring.index(wid) - 1) % len(ring)]
            nw = graph.walls[next_wid]
            next_v = nw.end_joint_id if nw.start_joint_id == v else nw.start_joint_id
            curr = (v, next_v, next_wid)
            steps += 1
        if curr != start_he or len(cycle_joints) < 3:
            continue
        coords_int = [graph.joints[jid].position.as_tuple() for jid in cycle_joints]
        if _signed_area_2x_coords(coords_int) <= 0:
            continue
        poly = ShapelyPolygon([(float(x), float(y)) for x, y in coords_int])
        if poly.is_valid and poly.area > 0.0:
            raw_faces.append((tuple(cycle_joints), tuple(sorted(set(cycle_walls))), poly))
    return raw_faces


def extract_wall_faces(graph: WallGraph, wall_geoms: dict[str, WallGeometry]) -> list[ExtractedFace]:
    """Extract all minimal interior faces of the planar wall graph via half-edge traversal."""
    raw_faces = _trace_raw_faces(graph, _prune_leaf_walls(graph))
    if not raw_faces:
        return []

    # Subtract nested faces (courtyard/donut rooms) from enclosing faces
    adjusted: list[tuple[tuple[str, ...], tuple[str, ...], ShapelyPolygon]] = []
    for i, (jids, wids, poly_i) in enumerate(raw_faces):
        holes_union_parts: list[ShapelyPolygon] = []
        extra_walls = set(wids)
        for j, (_j2, wids_j, poly_j) in enumerate(raw_faces):
            if i != j and poly_j.area < poly_i.area and poly_i.contains(poly_j.representative_point()):
                holes_union_parts.append(poly_j)
                extra_walls.update(wids_j)
        center_poly = poly_i.difference(unary_union(holes_union_parts)) if holes_union_parts else poly_i
        center_poly = _largest_polygon(center_poly)
        if not center_poly.is_empty and center_poly.area > 0.0:
            adjusted.append((jids, tuple(sorted(extra_walls)), center_poly))

    # Subtract ALL wall footprints on this level to derive net finish-line room boundaries
    all_walls_union = (
        unary_union([wg.footprint for wg in wall_geoms.values()]) if wall_geoms else ShapelyPolygon()
    )

    faces: list[ExtractedFace] = []
    # Canonical sort by centroid / canonical ring for deterministic face_index
    prelim: list[
        tuple[
            tuple[tuple[float, float], ...], tuple[str, ...], tuple[str, ...], ShapelyPolygon, ShapelyPolygon
        ]
    ] = []
    for jids, wids, center_poly in adjusted:
        net_geom = center_poly.difference(all_walls_union) if not all_walls_union.is_empty else center_poly
        net_poly = _largest_polygon(net_geom)
        if net_poly.is_empty or net_poly.area <= 0.0:
            continue
        rings = shapely_to_canonical_rings(net_poly)
        prelim.append((rings[0], jids, wids, center_poly, net_poly))

    prelim.sort(key=lambda item: item[0])
    for idx, (_outer, jids, wids, center_poly, net_poly) in enumerate(prelim):
        rings = shapely_to_canonical_rings(net_poly)
        faces.append(
            ExtractedFace(
                face_index=idx,
                joint_ids=jids,
                wall_ids=wids,
                centerline_polygon=center_poly,
                net_polygon=net_poly,
                net_rings=rings,
                area_mm2=round_mm(net_poly.area),
                perimeter_mm=round_mm(net_poly.length),
            )
        )
    return faces


def _build_adjacency(
    raw_rooms: dict[str, tuple[RoomBoundaryMode, ShapelyPolygon, ShapelyPolygon, tuple[str, ...]]],
    door_walls: set[str],
    level_id: str,
) -> tuple[RoomAdjacencyGraph, dict[str, set[str]], dict[str, set[str]]]:
    shared_walls: dict[tuple[str, str], tuple[str, ...]] = {}
    adj_map: dict[str, set[str]] = {rid: set() for rid in raw_rooms}
    conn_map: dict[str, set[str]] = {rid: set() for rid in raw_rooms}
    room_ids = sorted(raw_rooms)
    for i, ra in enumerate(room_ids):
        _, _, poly_a, walls_a = raw_rooms[ra]
        set_a = set(walls_a)
        for rb in room_ids[i + 1 :]:
            _, _, poly_b, walls_b = raw_rooms[rb]
            common = sorted(set_a & set(walls_b))
            if common:
                shared_walls[(ra, rb)] = tuple(common)
                adj_map[ra].add(rb)
                adj_map[rb].add(ra)
                if any(wid in door_walls for wid in common):
                    conn_map[ra].add(rb)
                    conn_map[rb].add(ra)
            elif not poly_a.disjoint(poly_b) and poly_a.intersection(poly_b).length > 1.0:
                shared_walls[(ra, rb)] = ()
                adj_map[ra].add(rb)
                adj_map[rb].add(ra)
    graph = RoomAdjacencyGraph(
        level_id=level_id,
        shared_walls=shared_walls,
        adjacent={rid: tuple(sorted(adj_map[rid])) for rid in room_ids},
        connected_by_door={rid: tuple(sorted(conn_map[rid])) for rid in room_ids},
    )
    return graph, adj_map, conn_map


def derive_rooms_and_adjacency(
    model: BuildingModel,
    level_id: str,
    graph: WallGraph,
    wall_geoms: dict[str, WallGeometry],
) -> tuple[
    tuple[ExtractedFace, ...],
    dict[str, RoomTopology],
    RoomAdjacencyGraph,
    list[RoomResolutionIssue],
]:
    """Resolve all rooms on ``level_id`` and compute room-to-room adjacency & door connectivity."""
    faces = extract_wall_faces(graph, wall_geoms)
    rooms_on_level = sorted((r for r in model.rooms.values() if r.level_id == level_id), key=lambda r: r.id)

    issues: list[RoomResolutionIssue] = []
    raw_rooms: dict[str, tuple[RoomBoundaryMode, ShapelyPolygon, ShapelyPolygon, tuple[str, ...]]] = {}
    face_to_rooms: dict[int, list[str]] = defaultdict(list)

    for room in rooms_on_level:
        if room.boundary_mode is RoomBoundaryMode.WALLS:
            if room.anchor is None:
                issues.append(RoomResolutionIssue(room_id=room.id, reason="missing anchor"))
                continue
            pt = Point(float(room.anchor.x), float(room.anchor.y))
            matches = [f for f in faces if f.net_polygon.contains(pt)] or [
                f for f in faces if f.centerline_polygon.contains(pt)
            ]
            if not matches:
                msg = f"anchor ({room.anchor.x}, {room.anchor.y}) is not enclosed by any closed wall face"
                issues.append(RoomResolutionIssue(room_id=room.id, reason=msg))
                continue
            face = min(matches, key=lambda f: f.area_mm2)
            face_to_rooms[face.face_index].append(room.id)
            raw_rooms[room.id] = (
                RoomBoundaryMode.WALLS,
                face.centerline_polygon,
                face.net_polygon,
                face.wall_ids,
            )
        else:
            if room.boundary is None:
                issues.append(RoomResolutionIssue(room_id=room.id, reason="missing manual boundary"))
                continue
            ok, err = validate_polygon_simple(room.boundary)
            if not ok:
                issues.append(RoomResolutionIssue(room_id=room.id, reason=f"invalid manual boundary: {err}"))
                continue
            sp = polygon_to_shapely(room.boundary)
            raw_rooms[room.id] = (RoomBoundaryMode.MANUAL, sp, sp, ())

    for face_idx, rids in sorted(face_to_rooms.items()):
        if len(rids) > 1:
            joined = ", ".join(rids)
            for rid in rids:
                issues.append(
                    RoomResolutionIssue(
                        room_id=rid,
                        reason=f"ambiguous wall face[{face_idx}] claimed by multiple rooms: {joined}",
                    )
                )

    door_walls = {d.wall_id for d in model.doors.values() if d.wall_id in graph.walls}
    adjacency, adj_map, conn_map = _build_adjacency(raw_rooms, door_walls, level_id)

    topologies: dict[str, RoomTopology] = {}
    for rid in sorted(raw_rooms):
        mode, c_poly, n_poly, wids = raw_rooms[rid]
        rings = shapely_to_canonical_rings(n_poly)
        area_mm2 = round_mm(n_poly.area)
        topologies[rid] = RoomTopology(
            room_id=rid,
            level_id=level_id,
            boundary_mode=mode,
            centerline_polygon=c_poly,
            net_polygon=n_poly,
            net_rings=rings,
            area_mm2=area_mm2,
            area_m2=round(area_mm2 / 1_000_000.0, 4),
            perimeter_mm=round_mm(n_poly.length),
            min_width_mm=polygon_min_width_mm(n_poly),
            bbox=BBox2D.from_points(rings[0]),
            bounding_wall_ids=wids,
            adjacent_room_ids=tuple(sorted(adj_map[rid])),
            connected_room_ids=tuple(sorted(conn_map[rid])),
        )

    issues.sort(key=lambda item: (item.room_id, item.reason))
    return tuple(faces), topologies, adjacency, issues
