"""Deterministic CAD command planner delegating geometry operations to ``archon_geometry``."""

from __future__ import annotations

from typing import Any

from archon_api.core.errors import BadRequestError, ValidationProblemError
from archon_api.modules.design.schemas import CommandType
from archon_cbm import BuildingModel, ChangeSet, EntityKind, apply_changeset, make_changeset, new_id
from archon_cbm.entities import (
    Dimension,
    DimensionKind,
    Door,
    DoorKind,
    JointAnchor,
    Level,
    PointAnchor,
    RoomBoundaryMode,
    RoomFunction,
    Side,
    WallKind,
    Window,
    WindowKind,
)
from archon_cbm.primitives import Point2D, Polygon2D
from archon_geometry import (
    GeometryOperationError,
    create_room,
    create_wall,
    delete_wall,
    merge_walls,
    move_joint,
    move_wall,
    split_wall,
)


def _pt(raw: Any) -> Point2D:
    if not isinstance(raw, dict):
        raise BadRequestError("Expected a {x, y} point object.", code="INVALID_POINT")
    return Point2D(x=int(raw["x"]), y=int(raw["y"]))


def _rebuild(model: BuildingModel, **updates: Any) -> BuildingModel:
    data = model.model_dump(mode="json")
    for k, v in updates.items():
        data[k] = v
    return BuildingModel.model_validate(data)


def _plan_create_wall_rectangle(model: BuildingModel, payload: dict[str, Any], command_id: str) -> ChangeSet:
    """Create 4 connected walls forming an axis-aligned rectangle in one atomic ChangeSet."""
    level_id = str(payload["level_id"])
    p1 = _pt(payload["start"])
    p2 = _pt(payload["end"])
    min_x, max_x = min(p1.x, p2.x), max(p1.x, p2.x)
    min_y, max_y = min(p1.y, p2.y), max(p1.y, p2.y)
    if min_x == max_x or min_y == max_y:
        raise BadRequestError("Rectangle requires non-zero width and height.", code="RECTANGLE_DEGENERATE")

    kind = WallKind(payload.get("kind", "exterior"))
    thickness_mm = int(payload.get("thickness_mm", 200))
    corners = [
        Point2D(x=min_x, y=min_y),
        Point2D(x=max_x, y=min_y),
        Point2D(x=max_x, y=max_y),
        Point2D(x=min_x, y=max_y),
    ]
    current = model
    for idx in range(4):
        cs_step = create_wall(
            current,
            level_id=level_id,
            start=corners[idx],
            end=corners[(idx + 1) % 4],
            kind=kind,
            thickness_mm=thickness_mm,
            changeset_id=f"{command_id}-e{idx}",
        )
        current = apply_changeset(current, cs_step)

    return make_changeset(
        model,
        current,
        changeset_id=command_id,
        summary=f"Create rectangle walls ({max_x - min_x}x{max_y - min_y} mm)",
        command_type="create_wall_rectangle",
    )


def _plan_update_wall(model: BuildingModel, payload: dict[str, Any], command_id: str) -> ChangeSet:
    wall_id = str(payload["wall_id"])
    if wall_id not in model.walls:
        raise BadRequestError(f"Wall {wall_id!r} not found.", code="WALL_NOT_FOUND")
    walls_data = {k: v.model_dump(mode="json") for k, v in model.walls.items()}
    w = walls_data[wall_id]
    for field in ("thickness_mm", "height_mm", "kind", "is_load_bearing", "assembly_id"):
        if field in payload:
            w[field] = payload[field]
    candidate = _rebuild(model, walls=walls_data)
    return make_changeset(
        model,
        candidate,
        changeset_id=command_id,
        summary=f"Update wall {wall_id}",
        command_type="update_wall",
    )


def _plan_opening(
    model: BuildingModel, *, category: str, action: str, payload: dict[str, Any], command_id: str
) -> ChangeSet:
    section = "doors" if category == "door" else "windows"
    coll = {k: v.model_dump(mode="json") for k, v in getattr(model, section).items()}
    if action == "add":
        oid = new_id(EntityKind.DOOR if category == "door" else EntityKind.WINDOW)
        if category == "door":
            entity: Any = Door(
                id=oid,
                wall_id=str(payload["wall_id"]),
                center_offset_mm=int(payload["center_offset_mm"]),
                width_mm=int(payload.get("width_mm", 900)),
                height_mm=int(payload.get("height_mm", 2100)),
                sill_height_mm=int(payload.get("sill_height_mm", 0)),
                kind=DoorKind(payload.get("kind", "single_swing")),
                swing_side=Side(payload.get("swing_side", "left")),
            )
        else:
            entity = Window(
                id=oid,
                wall_id=str(payload["wall_id"]),
                center_offset_mm=int(payload["center_offset_mm"]),
                width_mm=int(payload.get("width_mm", 1200)),
                height_mm=int(payload.get("height_mm", 1200)),
                sill_height_mm=int(payload.get("sill_height_mm", 900)),
                kind=WindowKind(payload.get("kind", "casement")),
            )
        coll[oid] = entity.model_dump(mode="json")
        summary = f"Add {category} {oid}"
    elif action == "update":
        oid = str(payload[f"{category}_id"])
        if oid not in coll:
            raise BadRequestError(f"{category} {oid!r} not found.", code="OPENING_NOT_FOUND")
        for field in (
            "center_offset_mm",
            "width_mm",
            "height_mm",
            "sill_height_mm",
            "kind",
            "swing_side",
            "hinge_end",
        ):
            if field in payload:
                coll[oid][field] = payload[field]
        summary = f"Update {category} {oid}"
    else:
        oid = str(payload[f"{category}_id"])
        if oid not in coll:
            raise BadRequestError(f"{category} {oid!r} not found.", code="OPENING_NOT_FOUND")
        del coll[oid]
        summary = f"Delete {category} {oid}"

    candidate = _rebuild(model, **{section: coll})
    return make_changeset(
        model, candidate, changeset_id=command_id, summary=summary, command_type=f"{action}_{category}"
    )


def _plan_level(model: BuildingModel, action: str, payload: dict[str, Any], command_id: str) -> ChangeSet:
    levels_data = {k: v.model_dump(mode="json") for k, v in model.levels.items()}
    if action == "create":
        if not model.buildings:
            raise BadRequestError("Model has no building.", code="BUILDING_MISSING")
        building_id = str(payload.get("building_id") or next(iter(model.buildings)))
        lid = new_id(EntityKind.LEVEL)
        max_idx = max((lv.index for lv in model.levels.values()), default=-1)
        next_idx = int(payload.get("index", max_idx + 1))
        top_elev = max((lv.elevation_mm + lv.height_mm for lv in model.levels.values()), default=0)
        elev = int(payload.get("elevation_mm", top_elev))
        height = int(payload.get("height_mm", 3200))
        wall_h = int(payload.get("default_wall_height_mm", 3000))
        lv = Level(
            id=lid,
            building_id=building_id,
            name=str(payload.get("name", f"Level {next_idx}")),
            index=next_idx,
            elevation_mm=elev,
            height_mm=height,
            default_wall_height_mm=wall_h,
        )
        levels_data[lid] = lv.model_dump(mode="json")
        summary = f"Create level {lv.name}"
    elif action == "update":
        lid = str(payload["level_id"])
        if lid not in levels_data:
            raise BadRequestError(f"Level {lid!r} not found.", code="LEVEL_NOT_FOUND")
        for field in ("name", "height_mm", "default_wall_height_mm"):
            if field in payload:
                levels_data[lid][field] = payload[field]
        summary = f"Update level {lid}"
    else:
        lid = str(payload["level_id"])
        if lid not in levels_data or len(levels_data) <= 1:
            raise BadRequestError("Cannot delete the last remaining level.", code="LEVEL_DELETE_FORBIDDEN")
        del levels_data[lid]
        summary = f"Delete level {lid}"

    candidate = _rebuild(model, levels=levels_data)
    return make_changeset(
        model, candidate, changeset_id=command_id, summary=summary, command_type=f"{action}_level"
    )


def _plan_dimension(model: BuildingModel, action: str, payload: dict[str, Any], command_id: str) -> ChangeSet:
    dims = {k: v.model_dump(mode="json") for k, v in model.dimensions.items()}
    if action == "add":
        did = new_id(EntityKind.DIMENSION)
        start_a: Any = (
            JointAnchor(joint_id=str(payload["start_joint_id"]))
            if payload.get("start_joint_id")
            else PointAnchor(point=_pt(payload["start"]))
        )
        end_a: Any = (
            JointAnchor(joint_id=str(payload["end_joint_id"]))
            if payload.get("end_joint_id")
            else PointAnchor(point=_pt(payload["end"]))
        )
        dim = Dimension(
            id=did,
            level_id=str(payload["level_id"]),
            kind=DimensionKind(payload.get("kind", "aligned")),
            start=start_a,
            end=end_a,
            offset_mm=int(payload.get("offset_mm", 500)),
        )
        dims[did] = dim.model_dump(mode="json")
        summary = f"Add dimension {did}"
    else:
        did = str(payload["dimension_id"])
        if did not in dims:
            raise BadRequestError(f"Dimension {did!r} not found.", code="DIMENSION_NOT_FOUND")
        del dims[did]
        summary = f"Delete dimension {did}"
    candidate = _rebuild(model, dimensions=dims)
    return make_changeset(
        model, candidate, changeset_id=command_id, summary=summary, command_type=f"{action}_dimension"
    )


def _plan_room(model: BuildingModel, action: str, payload: dict[str, Any], command_id: str) -> ChangeSet:
    if action == "create":
        mode = RoomBoundaryMode(payload.get("boundary_mode", "walls"))
        anchor = _pt(payload["anchor"]) if payload.get("anchor") else None
        boundary = (
            Polygon2D.from_coords([(int(p["x"]), int(p["y"])) for p in payload["boundary"]])
            if payload.get("boundary")
            else None
        )
        return create_room(
            model,
            level_id=str(payload["level_id"]),
            name=str(payload["name"]),
            function=RoomFunction(payload.get("function", "living")),
            boundary_mode=mode,
            anchor=anchor,
            boundary=boundary,
            changeset_id=command_id,
        )
    rid = str(payload["room_id"])
    rooms = {k: v.model_dump(mode="json") for k, v in model.rooms.items()}
    if rid not in rooms:
        raise BadRequestError(f"Room {rid!r} not found.", code="ROOM_NOT_FOUND")
    if action == "update":
        for field in ("name", "function"):
            if field in payload:
                rooms[rid][field] = payload[field]
        summary = f"Update room {rid}"
    else:
        del rooms[rid]
        summary = f"Delete room {rid}"
    return make_changeset(
        model,
        _rebuild(model, rooms=rooms),
        changeset_id=command_id,
        summary=summary,
        command_type=f"{action}_room",
    )


def _dispatch_command(
    model: BuildingModel, command_type: CommandType, payload: dict[str, Any], command_id: str
) -> ChangeSet:
    handlers: dict[CommandType, Any] = {
        "create_level": lambda: _plan_level(model, "create", payload, command_id),
        "update_level": lambda: _plan_level(model, "update", payload, command_id),
        "delete_level": lambda: _plan_level(model, "delete", payload, command_id),
        "create_wall": lambda: create_wall(
            model,
            level_id=str(payload["level_id"]),
            start=_pt(payload["start"]),
            end=_pt(payload["end"]),
            kind=WallKind(payload.get("kind", "interior")),
            thickness_mm=int(payload.get("thickness_mm", 150)),
            height_mm=int(payload["height_mm"]) if payload.get("height_mm") is not None else None,
            is_load_bearing=bool(payload.get("is_load_bearing", False)),
            changeset_id=command_id,
        ),
        "create_wall_rectangle": lambda: _plan_create_wall_rectangle(model, payload, command_id),
        "move_wall": lambda: move_wall(
            model,
            wall_id=str(payload["wall_id"]),
            dx_mm=int(payload["dx_mm"]),
            dy_mm=int(payload["dy_mm"]),
            changeset_id=command_id,
        ),
        "move_joint": lambda: move_joint(
            model, joint_id=str(payload["joint_id"]), to=_pt(payload["to"]), changeset_id=command_id
        ),
        "split_wall": lambda: split_wall(
            model, wall_id=str(payload["wall_id"]), at=_pt(payload["at"]), changeset_id=command_id
        ),
        "merge_walls": lambda: merge_walls(
            model,
            wall_a_id=str(payload["wall_a_id"]),
            wall_b_id=str(payload["wall_b_id"]),
            changeset_id=command_id,
        ),
        "delete_wall": lambda: delete_wall(
            model,
            wall_id=str(payload["wall_id"]),
            cascade_openings=bool(payload.get("cascade_openings", True)),
            changeset_id=command_id,
        ),
        "update_wall": lambda: _plan_update_wall(model, payload, command_id),
        "add_door": lambda: _plan_opening(
            model, category="door", action="add", payload=payload, command_id=command_id
        ),
        "update_door": lambda: _plan_opening(
            model, category="door", action="update", payload=payload, command_id=command_id
        ),
        "delete_door": lambda: _plan_opening(
            model, category="door", action="delete", payload=payload, command_id=command_id
        ),
        "add_window": lambda: _plan_opening(
            model, category="window", action="add", payload=payload, command_id=command_id
        ),
        "update_window": lambda: _plan_opening(
            model, category="window", action="update", payload=payload, command_id=command_id
        ),
        "delete_window": lambda: _plan_opening(
            model, category="window", action="delete", payload=payload, command_id=command_id
        ),
        "create_room": lambda: _plan_room(model, "create", payload, command_id),
        "update_room": lambda: _plan_room(model, "update", payload, command_id),
        "delete_room": lambda: _plan_room(model, "delete", payload, command_id),
        "add_dimension": lambda: _plan_dimension(model, "add", payload, command_id),
        "delete_dimension": lambda: _plan_dimension(model, "delete", payload, command_id),
    }
    res: ChangeSet = handlers[command_type]()
    return res


def plan_command(
    model: BuildingModel, *, command_type: CommandType, payload: dict[str, Any], command_id: str
) -> ChangeSet:
    """Translate a typed CAD command into a validated CBM ``ChangeSet``."""
    try:
        return _dispatch_command(model, command_type, payload, command_id)
    except GeometryOperationError as exc:
        raise ValidationProblemError(exc.message, code=exc.code) from exc
    except (KeyError, ValueError, TypeError) as exc:
        raise BadRequestError(f"Invalid command payload: {exc}", code="INVALID_COMMAND_PAYLOAD") from exc
