"""Deterministic CBM Revision Visual Diff engine (added/removed/modified entities + geometry)."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from archon_cbm import BuildingModel, diff_models
from archon_geometry import derive


class DiffEntityItem(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    op: Literal["add", "remove", "update"]
    section: str
    entity_id: str
    summary: str
    changed_fields: list[str] = Field(default_factory=list)
    geometry_hint: dict[str, Any] = Field(default_factory=dict)


class VisualDiffReport(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    from_revision: int
    to_revision: int
    added_count: int
    removed_count: int
    modified_count: int
    net_area_before_m2: float
    net_area_after_m2: float
    net_area_delta_m2: float
    wall_count_delta: int
    room_count_delta: int
    items: list[DiffEntityItem]


def _wall_hint(model: BuildingModel, wall_id: str) -> dict[str, Any]:
    wall = model.walls.get(wall_id)
    if not wall:
        return {}
    ja = model.wall_joints.get(wall.start_joint_id)
    jb = model.wall_joints.get(wall.end_joint_id)
    if not (ja and jb):
        return {}
    return {
        "kind": "segment",
        "level_id": wall.level_id,
        "x1": ja.position.x,
        "y1": ja.position.y,
        "x2": jb.position.x,
        "y2": jb.position.y,
        "thickness_mm": wall.thickness_mm,
    }


def _room_hint(model: BuildingModel, room_id: str) -> dict[str, Any]:
    room = model.rooms.get(room_id)
    if not room:
        return {}
    if room.anchor is not None:
        return {
            "kind": "point",
            "level_id": room.level_id,
            "x": room.anchor.x,
            "y": room.anchor.y,
            "name": room.name,
        }
    return {"kind": "room", "level_id": room.level_id, "name": room.name}


def compute_visual_diff(before: BuildingModel, after: BuildingModel) -> VisualDiffReport:
    """Compute a deterministic entity and geometry visual diff between two CBM revisions."""
    ops = diff_models(before, after)
    dm_before = derive(before)
    dm_after = derive(after)

    area_before = round(sum(r.area_m2 for lv in dm_before.levels.values() for r in lv.rooms.values()), 2)
    area_after = round(sum(r.area_m2 for lv in dm_after.levels.values() for r in lv.rooms.values()), 2)

    items: list[DiffEntityItem] = []
    added = removed = modified = 0

    for op in ops:
        changed_fields: list[str] = []
        if op.op == "add":
            added += 1
            summary = f"Added {op.section[:-1] if op.section.endswith('s') else op.section} {op.id}"
        elif op.op == "remove":
            removed += 1
            summary = f"Removed {op.section[:-1] if op.section.endswith('s') else op.section} {op.id}"
        else:
            modified += 1
            b_dict = op.before if isinstance(op.before, dict) else {}
            a_dict = op.after if isinstance(op.after, dict) else {}
            changed_fields = sorted(k for k in (set(b_dict) | set(a_dict)) if b_dict.get(k) != a_dict.get(k))
            summary = f"Modified {op.section}/{op.id}: {', '.join(changed_fields[:4])}"

        hint: dict[str, Any] = {}
        ref_model = before if op.op == "remove" else after
        if op.section == "walls":
            hint = _wall_hint(ref_model, op.id)
        elif op.section == "rooms":
            hint = _room_hint(ref_model, op.id)

        items.append(
            DiffEntityItem(
                op=op.op,
                section=op.section,
                entity_id=op.id,
                summary=summary,
                changed_fields=changed_fields,
                geometry_hint=hint,
            )
        )

    return VisualDiffReport(
        from_revision=before.revision,
        to_revision=after.revision,
        added_count=added,
        removed_count=removed,
        modified_count=modified,
        net_area_before_m2=area_before,
        net_area_after_m2=area_after,
        net_area_delta_m2=round(area_after - area_before, 2),
        wall_count_delta=len(after.walls) - len(before.walls),
        room_count_delta=len(after.rooms) - len(before.rooms),
        items=items,
    )
