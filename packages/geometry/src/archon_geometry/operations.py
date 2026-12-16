"""Typed, deterministic geometry operations producing CBM ChangeSets and derived measurements.

Hard rules:
* Every mutation planner is pure and returns a validated :class:`archon_cbm.ChangeSet`.
* No silent geometry repair: invalid inputs raise :class:`GeometryOperationError` with a
  stable machine ``code``.
* Applying a returned ChangeSet and then its ``invert_changeset`` always restores the
  exact original ``content_hash(model)``.
"""

from __future__ import annotations

from typing import Any

from shapely.geometry import Point

from archon_cbm import (
    BuildingModel,
    ChangeSet,
    EntityKind,
    EntityOp,
    apply_changeset,
    make_changeset,
    new_id,
)
from archon_cbm.entities import Room, RoomBoundaryMode, RoomFunction, Wall, WallJoint, WallKind
from archon_cbm.primitives import Point2D, Polygon2D
from archon_geometry.engine import DerivedModel, derive
from archon_geometry.primitives import (
    IntersectionKind,
    Segment2D,
    distance_mm,
    intersect_segments,
    orient2d,
    validate_polygon_simple,
)
from archon_geometry.rooms import ExtractedFace
from archon_geometry.spatial import Collision
from archon_geometry.walls import build_wall_graph, detect_wall_intersections


class GeometryOperationError(ValueError):
    """Explicit, structured error raised when a geometry operation violates invariants."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def _next_changeset_id(changeset_id: str | None) -> str:
    return changeset_id if changeset_id is not None else f"cs_{new_id(EntityKind.MODEL)[4:]}"


def _find_joint_at(model: BuildingModel, level_id: str, pt: Point2D) -> WallJoint | None:
    for j in model.wall_joints.values():
        if j.level_id == level_id and j.position == pt:
            return j
    return None


def _rebuild_model(model: BuildingModel, **section_updates: Any) -> BuildingModel:
    data = model.model_dump(mode="json")
    for k, v in section_updates.items():
        data[k] = v
    return BuildingModel.model_validate(data)


def create_wall(
    model: BuildingModel,
    *,
    level_id: str,
    start: Point2D,
    end: Point2D,
    kind: WallKind = WallKind.INTERIOR,
    thickness_mm: int = 150,
    height_mm: int | None = None,
    assembly_id: str | None = None,
    is_load_bearing: bool = False,
    wall_id: str | None = None,
    start_joint_id: str | None = None,
    end_joint_id: str | None = None,
    changeset_id: str | None = None,
) -> ChangeSet:
    """Plan adding a straight wall on ``level_id``, reusing coincident existing joints."""
    if level_id not in model.levels:
        raise GeometryOperationError("LEVEL_NOT_FOUND", f"level {level_id!r} does not exist")
    if start == end:
        raise GeometryOperationError("WALL_ZERO_LENGTH", "wall start and end points must differ")

    new_seg = Segment2D(start, end)

    # Check against every existing wall on the level (no crossing, overlap, or unsplit T)
    existing_start = _find_joint_at(model, level_id, start)
    existing_end = _find_joint_at(model, level_id, end)
    for w in model.walls.values():
        if w.level_id != level_id:
            continue
        wa = model.wall_joints[w.start_joint_id].position
        wb = model.wall_joints[w.end_joint_id].position
        inter = intersect_segments(new_seg, Segment2D(wa, wb))
        if inter.kind is IntersectionKind.NONE:
            continue
        if inter.kind is IntersectionKind.ENDPOINT:
            if (
                existing_start
                and existing_end
                and {existing_start.id, existing_end.id}
                == {
                    w.start_joint_id,
                    w.end_joint_id,
                }
            ):
                raise GeometryOperationError(
                    "WALL_DUPLICATE", f"a wall ({w.id}) already connects {start} and {end}"
                )
            continue
        raise GeometryOperationError(
            "WALL_INTERSECTION",
            f"new wall intersects existing wall {w.id} ({inter.kind.value}); split host wall first",
        )

    joints_data = {k: v.model_dump(mode="json") for k, v in model.wall_joints.items()}
    walls_data = {k: v.model_dump(mode="json") for k, v in model.walls.items()}

    if existing_start is not None:
        s_jid = existing_start.id
    else:
        s_jid = start_joint_id or new_id(EntityKind.WALL_JOINT)
        joints_data[s_jid] = WallJoint(id=s_jid, level_id=level_id, position=start).model_dump(mode="json")

    if existing_end is not None:
        e_jid = existing_end.id
    else:
        e_jid = end_joint_id or new_id(EntityKind.WALL_JOINT)
        joints_data[e_jid] = WallJoint(id=e_jid, level_id=level_id, position=end).model_dump(mode="json")

    wid = wall_id or new_id(EntityKind.WALL)
    wall = Wall(
        id=wid,
        level_id=level_id,
        start_joint_id=s_jid,
        end_joint_id=e_jid,
        kind=kind,
        thickness_mm=thickness_mm,
        height_mm=height_mm,
        assembly_id=assembly_id,
        is_load_bearing=is_load_bearing,
    )
    walls_data[wid] = wall.model_dump(mode="json")

    candidate = _rebuild_model(model, wall_joints=joints_data, walls=walls_data)
    return make_changeset(
        model,
        candidate,
        changeset_id=_next_changeset_id(changeset_id),
        summary=f"Create wall {wid}",
        command_type="create_wall",
    )


def move_joint(
    model: BuildingModel,
    *,
    joint_id: str,
    to: Point2D,
    changeset_id: str | None = None,
) -> ChangeSet:
    """Move a single wall joint to an exact integer-mm location."""
    joint = model.wall_joints.get(joint_id)
    if joint is None:
        raise GeometryOperationError("JOINT_NOT_FOUND", f"joint {joint_id!r} does not exist")
    if joint.position == to:
        raise GeometryOperationError("NO_OP", "joint is already at target position")

    coincident = _find_joint_at(model, joint.level_id, to)
    if coincident is not None and coincident.id != joint_id:
        raise GeometryOperationError(
            "JOINT_COINCIDENT", f"another joint ({coincident.id}) already occupies {to}"
        )

    before = joint.model_dump(mode="json")
    after = {**before, "position": to.model_dump(mode="json")}
    cs = ChangeSet(
        changeset_id=_next_changeset_id(changeset_id),
        base_revision=model.revision,
        summary=f"Move joint {joint_id}",
        command_type="move_joint",
        ops=[EntityOp(op="update", section="wall_joints", id=joint_id, before=before, after=after)],
    )
    # Verify no connected wall becomes zero-length or intersects another wall
    candidate = apply_changeset(model, cs)
    _assert_level_walls_valid(candidate, joint.level_id)
    return cs


def move_wall(
    model: BuildingModel,
    *,
    wall_id: str,
    dx_mm: int,
    dy_mm: int,
    changeset_id: str | None = None,
) -> ChangeSet:
    """Translate a wall by exact integer delta ``(dx_mm, dy_mm)`` via its two endpoint joints."""
    wall = model.walls.get(wall_id)
    if wall is None:
        raise GeometryOperationError("WALL_NOT_FOUND", f"wall {wall_id!r} does not exist")
    if dx_mm == 0 and dy_mm == 0:
        raise GeometryOperationError("NO_OP", "displacement delta is zero")

    j_start = model.wall_joints[wall.start_joint_id]
    j_end = model.wall_joints[wall.end_joint_id]
    new_start = Point2D(x=j_start.position.x + dx_mm, y=j_start.position.y + dy_mm)
    new_end = Point2D(x=j_end.position.x + dx_mm, y=j_end.position.y + dy_mm)

    moved_ids = {j_start.id, j_end.id}
    for pt in (new_start, new_end):
        hit = _find_joint_at(model, wall.level_id, pt)
        if hit is not None and hit.id not in moved_ids:
            raise GeometryOperationError(
                "JOINT_COINCIDENT", f"moving wall collides with existing joint {hit.id} at {pt}"
            )

    joints_data = {k: v.model_dump(mode="json") for k, v in model.wall_joints.items()}
    joints_data[j_start.id]["position"] = new_start.model_dump(mode="json")
    joints_data[j_end.id]["position"] = new_end.model_dump(mode="json")
    candidate = _rebuild_model(model, wall_joints=joints_data)
    _assert_level_walls_valid(candidate, wall.level_id)

    return make_changeset(
        model,
        candidate,
        changeset_id=_next_changeset_id(changeset_id),
        summary=f"Move wall {wall_id} by ({dx_mm}, {dy_mm}) mm",
        command_type="move_wall",
    )


def _assert_level_walls_valid(model: BuildingModel, level_id: str) -> None:
    graph = build_wall_graph(model, level_id)
    for w in model.walls.values():
        if w.level_id != level_id:
            continue
        a = model.wall_joints[w.start_joint_id].position
        b = model.wall_joints[w.end_joint_id].position
        if a == b:
            raise GeometryOperationError("WALL_ZERO_LENGTH", f"wall {w.id} collapsed to zero length")
    inters = detect_wall_intersections(graph)
    if inters:
        first = inters[0]
        raise GeometryOperationError(
            "WALL_INTERSECTION",
            f"operation introduces wall intersection between {first.wall_a_id} and {first.wall_b_id}",
        )


def split_wall(
    model: BuildingModel,
    *,
    wall_id: str,
    at: Point2D,
    new_joint_id: str | None = None,
    new_wall_id: str | None = None,
    changeset_id: str | None = None,
) -> ChangeSet:
    """Split ``wall_id`` at an exact interior point ``at``, preserving original ``wall_id`` on part 1.

    Remaps hosted doors/windows to the appropriate half; refuses to split through an opening.
    """
    wall = model.walls.get(wall_id)
    if wall is None:
        raise GeometryOperationError("WALL_NOT_FOUND", f"wall {wall_id!r} does not exist")

    a = model.wall_joints[wall.start_joint_id].position
    b = model.wall_joints[wall.end_joint_id].position
    seg = Segment2D(a, b)
    if not seg.contains_point_exact(at, strict_interior=True):
        raise GeometryOperationError(
            "SPLIT_POINT_NOT_ON_WALL",
            f"split point {at} does not lie strictly on wall {wall_id} centerline",
        )

    existing_at = _find_joint_at(model, wall.level_id, at)
    if existing_at is not None:
        raise GeometryOperationError("JOINT_COINCIDENT", f"joint {existing_at.id} already exists at {at}")

    split_dist = distance_mm(a, at)
    split_dist_int = round(split_dist)

    joints_data = {k: v.model_dump(mode="json") for k, v in model.wall_joints.items()}
    walls_data = {k: v.model_dump(mode="json") for k, v in model.walls.items()}
    doors_data = {k: v.model_dump(mode="json") for k, v in model.doors.items()}
    windows_data = {k: v.model_dump(mode="json") for k, v in model.windows.items()}

    mid_jid = new_joint_id or new_id(EntityKind.WALL_JOINT)
    w2_id = new_wall_id or new_id(EntityKind.WALL)

    joints_data[mid_jid] = WallJoint(id=mid_jid, level_id=wall.level_id, position=at).model_dump(mode="json")

    # Part 1 keeps original wall_id: start -> mid; Part 2 gets new wall_id: mid -> end
    w1_dump = wall.model_dump(mode="json")
    w1_dump["end_joint_id"] = mid_jid
    walls_data[wall_id] = w1_dump

    w2_dump = wall.model_dump(mode="json")
    w2_dump["id"] = w2_id
    w2_dump["start_joint_id"] = mid_jid
    walls_data[w2_id] = w2_dump

    # Remap doors and windows hosted on wall_id
    for coll_data in (doors_data, windows_data):
        for op_dump in coll_data.values():
            if op_dump["wall_id"] != wall_id:
                continue
            c = int(op_dump["center_offset_mm"])
            hw = int(op_dump["width_mm"]) / 2.0
            if c - hw < split_dist < c + hw:
                raise GeometryOperationError(
                    "SPLIT_INTERSECTS_OPENING",
                    f"split point slices through opening {op_dump['id']}",
                )
            if c >= split_dist:
                op_dump["wall_id"] = w2_id
                op_dump["center_offset_mm"] = max(0, c - split_dist_int)

    candidate = _rebuild_model(
        model, wall_joints=joints_data, walls=walls_data, doors=doors_data, windows=windows_data
    )
    return make_changeset(
        model,
        candidate,
        changeset_id=_next_changeset_id(changeset_id),
        summary=f"Split wall {wall_id} at ({at.x}, {at.y})",
        command_type="split_wall",
    )


def merge_walls(
    model: BuildingModel,
    *,
    wall_a_id: str,
    wall_b_id: str,
    changeset_id: str | None = None,
) -> ChangeSet:
    """Merge two collinear walls sharing a degree-2 joint, keeping ``wall_a_id``."""
    if wall_a_id == wall_b_id:
        raise GeometryOperationError("WALL_SAME", "cannot merge a wall with itself")
    wa = model.walls.get(wall_a_id)
    wb = model.walls.get(wall_b_id)
    if wa is None or wb is None:
        raise GeometryOperationError("WALL_NOT_FOUND", "one or both walls do not exist")
    if wa.level_id != wb.level_id:
        raise GeometryOperationError("LEVEL_MISMATCH", "walls are on different levels")

    shared = {wa.start_joint_id, wa.end_joint_id} & {wb.start_joint_id, wb.end_joint_id}
    if len(shared) != 1:
        raise GeometryOperationError("WALLS_NOT_ADJACENT", "walls must share exactly one joint")
    mid_jid = next(iter(shared))

    # Shared joint must have degree 2 (no T/X junctions)
    incident = [w.id for w in model.walls.values() if mid_jid in (w.start_joint_id, w.end_joint_id)]
    if len(incident) != 2:
        raise GeometryOperationError(
            "JOINT_DEGREE_NOT_TWO",
            f"shared joint {mid_jid} has degree {len(incident)}; cannot merge across a junction",
        )

    if (
        wa.kind != wb.kind
        or wa.thickness_mm != wb.thickness_mm
        or wa.height_mm != wb.height_mm
        or wa.assembly_id != wb.assembly_id
    ):
        raise GeometryOperationError(
            "WALL_PROPERTIES_MISMATCH",
            "walls must have identical kind, thickness, height, and assembly to merge",
        )

    a_other = wa.start_joint_id if wa.end_joint_id == mid_jid else wa.end_joint_id
    b_other = wb.end_joint_id if wb.start_joint_id == mid_jid else wb.start_joint_id
    p_a = model.wall_joints[a_other].position
    p_m = model.wall_joints[mid_jid].position
    p_b = model.wall_joints[b_other].position

    if orient2d(p_a, p_m, p_b) != 0:
        raise GeometryOperationError("WALLS_NOT_COLLINEAR", "walls must be collinear to merge")
    # Ensure p_m lies strictly between p_a and p_b (not folded back on itself)
    if not Segment2D(p_a, p_b).contains_point_exact(p_m, strict_interior=True):
        raise GeometryOperationError("WALLS_FOLDED", "collinear walls fold back on each other")

    len_a = round(distance_mm(p_a, p_m))
    len_b = round(distance_mm(p_m, p_b))
    a_reversed = wa.start_joint_id == mid_jid  # True if wa ran mid -> a_other
    b_reversed = wb.end_joint_id == mid_jid  # True if wb ran b_other -> mid

    joints_data = {k: v.model_dump(mode="json") for k, v in model.wall_joints.items()}
    walls_data = {k: v.model_dump(mode="json") for k, v in model.walls.items()}
    doors_data = {k: v.model_dump(mode="json") for k, v in model.doors.items()}
    windows_data = {k: v.model_dump(mode="json") for k, v in model.windows.items()}

    # Merged wall_a runs a_other -> b_other
    walls_data[wall_a_id]["start_joint_id"] = a_other
    walls_data[wall_a_id]["end_joint_id"] = b_other
    del walls_data[wall_b_id]
    del joints_data[mid_jid]

    for coll_data in (doors_data, windows_data):
        for op_dump in coll_data.values():
            if op_dump["wall_id"] == wall_a_id and a_reversed:
                op_dump["center_offset_mm"] = max(0, len_a - int(op_dump["center_offset_mm"]))
            elif op_dump["wall_id"] == wall_b_id:
                old_c = int(op_dump["center_offset_mm"])
                rel_from_mid = (len_b - old_c) if b_reversed else old_c
                op_dump["wall_id"] = wall_a_id
                op_dump["center_offset_mm"] = max(0, len_a + rel_from_mid)

    candidate = _rebuild_model(
        model, wall_joints=joints_data, walls=walls_data, doors=doors_data, windows=windows_data
    )
    return make_changeset(
        model,
        candidate,
        changeset_id=_next_changeset_id(changeset_id),
        summary=f"Merge walls {wall_a_id} and {wall_b_id}",
        command_type="merge_walls",
    )


def delete_wall(
    model: BuildingModel,
    *,
    wall_id: str,
    cascade_openings: bool = False,
    prune_orphan_joints: bool = True,
    changeset_id: str | None = None,
) -> ChangeSet:
    """Delete ``wall_id``, refusing if openings exist unless ``cascade_openings=True``."""
    wall = model.walls.get(wall_id)
    if wall is None:
        raise GeometryOperationError("WALL_NOT_FOUND", f"wall {wall_id!r} does not exist")

    hosted_doors = [d.id for d in model.doors.values() if d.wall_id == wall_id]
    hosted_windows = [w.id for w in model.windows.values() if w.wall_id == wall_id]
    if (hosted_doors or hosted_windows) and not cascade_openings:
        raise GeometryOperationError(
            "WALL_HAS_OPENINGS",
            f"wall {wall_id} hosts {len(hosted_doors) + len(hosted_windows)} opening(s); "
            "pass cascade_openings=True to remove them explicitly",
        )

    joints_data = {k: v.model_dump(mode="json") for k, v in model.wall_joints.items()}
    walls_data = {k: v.model_dump(mode="json") for k, v in model.walls.items()}
    doors_data = {k: v.model_dump(mode="json") for k, v in model.doors.items() if k not in hosted_doors}
    windows_data = {k: v.model_dump(mode="json") for k, v in model.windows.items() if k not in hosted_windows}

    del walls_data[wall_id]
    if prune_orphan_joints:
        used_joints = {
            jid
            for w_dump in walls_data.values()
            for jid in (w_dump["start_joint_id"], w_dump["end_joint_id"])
        }
        for jid in (wall.start_joint_id, wall.end_joint_id):
            if jid not in used_joints:
                joints_data.pop(jid, None)

    candidate = _rebuild_model(
        model, wall_joints=joints_data, walls=walls_data, doors=doors_data, windows=windows_data
    )
    return make_changeset(
        model,
        candidate,
        changeset_id=_next_changeset_id(changeset_id),
        summary=f"Delete wall {wall_id}",
        command_type="delete_wall",
    )


def create_room(
    model: BuildingModel,
    *,
    level_id: str,
    name: str,
    function: RoomFunction,
    boundary_mode: RoomBoundaryMode = RoomBoundaryMode.WALLS,
    anchor: Point2D | None = None,
    boundary: Polygon2D | None = None,
    room_id: str | None = None,
    changeset_id: str | None = None,
) -> ChangeSet:
    """Create a room on ``level_id``, validating enclosure (walls mode) or simplicity (manual mode)."""
    if level_id not in model.levels:
        raise GeometryOperationError("LEVEL_NOT_FOUND", f"level {level_id!r} does not exist")

    if boundary_mode is RoomBoundaryMode.WALLS:
        if anchor is None:
            raise GeometryOperationError("ANCHOR_REQUIRED", "walls-mode room requires an anchor point")
        faces = generate_room_boundaries(model, level_id)
        pt = Point(float(anchor.x), float(anchor.y))
        if not any(f.net_polygon.contains(pt) or f.centerline_polygon.contains(pt) for f in faces):
            raise GeometryOperationError(
                "ROOM_UNCLOSED",
                f"anchor ({anchor.x}, {anchor.y}) is not inside any closed wall face on level {level_id}",
            )
    else:
        if boundary is None:
            raise GeometryOperationError("BOUNDARY_REQUIRED", "manual-mode room requires a boundary polygon")
        ok, err = validate_polygon_simple(boundary)
        if not ok:
            raise GeometryOperationError("POLYGON_SELF_INTERSECTING", f"invalid room boundary: {err}")

    rid = room_id or new_id(EntityKind.ROOM)
    room = Room(
        id=rid,
        level_id=level_id,
        name=name,
        function=function,
        boundary_mode=boundary_mode,
        anchor=anchor,
        boundary=boundary,
    )
    rooms_data = {k: v.model_dump(mode="json") for k, v in model.rooms.items()}
    rooms_data[rid] = room.model_dump(mode="json")
    candidate = _rebuild_model(model, rooms=rooms_data)
    return make_changeset(
        model,
        candidate,
        changeset_id=_next_changeset_id(changeset_id),
        summary=f"Create room {name}",
        command_type="create_room",
    )


# ----------------------------------------------------------------- Typed Query APIs


def generate_room_boundaries(
    model: BuildingModel,
    level_id: str,
    *,
    derived: DerivedModel | None = None,
) -> tuple[ExtractedFace, ...]:
    """Extract all minimal closed room faces from the wall graph on ``level_id``."""
    d = derived if derived is not None else derive(model)
    dl = d.levels.get(level_id)
    if dl is None:
        raise GeometryOperationError("LEVEL_NOT_FOUND", f"level {level_id!r} does not exist")
    return dl.extracted_faces


def calculate_room_area(
    model: BuildingModel,
    room_id: str,
    *,
    derived: DerivedModel | None = None,
) -> float:
    """Return deterministic net finish-line room area in mm^2."""
    room = model.rooms.get(room_id)
    if room is None:
        raise GeometryOperationError("ROOM_NOT_FOUND", f"room {room_id!r} does not exist")
    d = derived if derived is not None else derive(model)
    dl = d.levels.get(room.level_id)
    if dl is None or room_id not in dl.rooms:
        raise GeometryOperationError(
            "ROOM_UNRESOLVED", f"room {room_id!r} does not have a valid closed boundary"
        )
    return dl.rooms[room_id].area_mm2


def calculate_room_perimeter(
    model: BuildingModel,
    room_id: str,
    *,
    derived: DerivedModel | None = None,
) -> float:
    """Return deterministic net finish-line room perimeter in mm."""
    room = model.rooms.get(room_id)
    if room is None:
        raise GeometryOperationError("ROOM_NOT_FOUND", f"room {room_id!r} does not exist")
    d = derived if derived is not None else derive(model)
    dl = d.levels.get(room.level_id)
    if dl is None or room_id not in dl.rooms:
        raise GeometryOperationError(
            "ROOM_UNRESOLVED", f"room {room_id!r} does not have a valid closed boundary"
        )
    return dl.rooms[room_id].perimeter_mm


def detect_collisions(
    model: BuildingModel,
    *,
    level_id: str | None = None,
    derived: DerivedModel | None = None,
) -> list[Collision]:
    """Return all STRtree-detected geometric collisions across one level or the entire model."""
    d = derived if derived is not None else derive(model)
    if level_id is not None:
        dl = d.levels.get(level_id)
        if dl is None:
            raise GeometryOperationError("LEVEL_NOT_FOUND", f"level {level_id!r} does not exist")
        return list(dl.collisions)
    out: list[Collision] = []
    for lid in sorted(d.levels):
        out.extend(d.levels[lid].collisions)
    return out


def wall_net_volume_m3(model: BuildingModel, wall_id: str, *, derived: DerivedModel | None = None) -> float:
    """Deterministic net wall solid volume (m^3) after subtracting hosted openings (QTO foundation)."""
    wall = model.walls.get(wall_id)
    if wall is None:
        raise GeometryOperationError("WALL_NOT_FOUND", f"wall {wall_id!r} does not exist")
    d = derived if derived is not None else derive(model)
    dl = d.levels[wall.level_id]
    wg = dl.walls[wall_id]
    gross_mm3 = wg.length_mm * wg.thickness_mm * wg.effective_height_mm
    openings_mm3 = sum(
        og.width_mm * og.height_mm * wg.thickness_mm for og in dl.openings.values() if og.wall_id == wall_id
    )
    net_mm3 = max(0.0, gross_mm3 - openings_mm3)
    return round(net_mm3 / 1_000_000_000.0, 6)
