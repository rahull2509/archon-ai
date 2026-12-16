"""Cross-entity (structural) integrity validation for the CBM.

Pydantic validates each entity's *shape*. This module validates relationships
between entities: referential integrity, level consistency, planar-graph
preconditions and simple 1-D opening fits. It collects *all* issues instead of
failing fast so that editors and AI repair loops can present / fix them together.

Out of scope here (owned by the geometry kernel, Phase 2): wall crossings,
polygon simplicity, room face extraction, clearances, overlaps in 2-D.
Out of scope entirely: structural adequacy and legal code compliance verdicts.
"""

from __future__ import annotations

import itertools
import math
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from enum import StrEnum

from archon_cbm.entities import (
    AdjacencyConstraint,
    DaylightAccessConstraint,
    JointAnchor,
    Opening,
    RoomAreaConstraint,
    RoomMinDimensionConstraint,
    RoomOrientationConstraint,
    Wall,
    WallLengthConstraint,
)
from archon_cbm.model import BuildingModel


class Severity(StrEnum):
    ERROR = "error"
    WARNING = "warning"


class IssueCode(StrEnum):
    REF_MISSING = "REF_MISSING"
    LEVEL_MISMATCH = "LEVEL_MISMATCH"
    BUILDING_MISMATCH = "BUILDING_MISMATCH"
    LEVEL_INDEX_DUPLICATE = "LEVEL_INDEX_DUPLICATE"
    LEVEL_ELEVATION_ORDER = "LEVEL_ELEVATION_ORDER"
    JOINT_COINCIDENT = "JOINT_COINCIDENT"
    JOINT_ORPHAN = "JOINT_ORPHAN"
    WALL_ZERO_LENGTH = "WALL_ZERO_LENGTH"
    WALL_DUPLICATE = "WALL_DUPLICATE"
    ASSEMBLY_THICKNESS_MISMATCH = "ASSEMBLY_THICKNESS_MISMATCH"
    OPENING_OUT_OF_BOUNDS = "OPENING_OUT_OF_BOUNDS"
    OPENING_OVERLAP = "OPENING_OVERLAP"
    OPENING_TOO_TALL = "OPENING_TOO_TALL"
    STAIR_ELEVATION = "STAIR_ELEVATION"


@dataclass(frozen=True, slots=True)
class ValidationIssue:
    code: IssueCode
    severity: Severity
    entity_id: str
    message: str
    related_ids: tuple[str, ...] = ()


@dataclass(slots=True)
class ValidationReport:
    issues: list[ValidationIssue] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not any(i.severity is Severity.ERROR for i in self.issues)

    @property
    def errors(self) -> list[ValidationIssue]:
        return [i for i in self.issues if i.severity is Severity.ERROR]

    @property
    def warnings(self) -> list[ValidationIssue]:
        return [i for i in self.issues if i.severity is Severity.WARNING]

    def codes(self) -> set[IssueCode]:
        return {i.code for i in self.issues}


class _Checker:
    def __init__(self, model: BuildingModel) -> None:
        self.m = model
        self.issues: list[ValidationIssue] = []

    # -- helpers ----------------------------------------------------------------
    def error(self, code: IssueCode, entity_id: str, msg: str, *related: str) -> None:
        self.issues.append(ValidationIssue(code, Severity.ERROR, entity_id, msg, tuple(related)))

    def warn(self, code: IssueCode, entity_id: str, msg: str, *related: str) -> None:
        self.issues.append(ValidationIssue(code, Severity.WARNING, entity_id, msg, tuple(related)))

    def ref(self, owner: str, attr: str, target: str | None, collection: str) -> bool:
        if target is None:
            return True
        if target not in self.m.collection(collection):
            self.error(IssueCode.REF_MISSING, owner, f"{attr} -> {target} not found in {collection}", target)
            return False
        return True

    def level_ref(self, owner: str, level_id: str) -> bool:
        return self.ref(owner, "level_id", level_id, "levels")

    # -- checks -----------------------------------------------------------------
    def run(self) -> list[ValidationIssue]:
        self.check_buildings_and_levels()
        self.check_materials()
        self.check_wall_graph()
        self.check_openings()
        self.check_level_scoped()
        self.check_staircases()
        self.check_dimensions()
        self.check_constraints()
        return self.issues

    def check_buildings_and_levels(self) -> None:
        m = self.m
        for b in m.buildings.values():
            if b.site_id != m.site.id:
                self.error(IssueCode.REF_MISSING, b.id, f"site_id -> {b.site_id} is not the model site")
        per_building: dict[str, list[str]] = defaultdict(list)
        for lv in m.levels.values():
            if self.ref(lv.id, "building_id", lv.building_id, "buildings"):
                per_building[lv.building_id].append(lv.id)
        for building_id, level_ids in per_building.items():
            levels = sorted((m.levels[i] for i in level_ids), key=lambda lv: (lv.index, lv.id))
            seen: dict[int, str] = {}
            for lv in levels:
                if lv.index in seen:
                    self.error(
                        IssueCode.LEVEL_INDEX_DUPLICATE,
                        lv.id,
                        f"level index {lv.index} duplicated in building {building_id}",
                        seen[lv.index],
                    )
                seen.setdefault(lv.index, lv.id)
            for lower, upper in itertools.pairwise(levels):
                if lower.index != upper.index and upper.elevation_mm <= lower.elevation_mm:
                    self.error(
                        IssueCode.LEVEL_ELEVATION_ORDER,
                        upper.id,
                        f"level index {upper.index} must be higher than index {lower.index}",
                        lower.id,
                    )

    def check_materials(self) -> None:
        m = self.m
        for asm in m.wall_assemblies.values():
            for layer in asm.layers:
                self.ref(asm.id, "layers.material_id", layer.material_id, "materials")
        for owner, mat in _material_refs(m):
            self.ref(owner, "material_id", mat, "materials")

    def check_wall_graph(self) -> None:
        m = self.m
        positions: dict[tuple[str, int, int], str] = {}
        for j in m.wall_joints.values():
            self.level_ref(j.id, j.level_id)
            key = (j.level_id, j.position.x, j.position.y)
            if key in positions:
                self.error(
                    IssueCode.JOINT_COINCIDENT,
                    j.id,
                    "two joints share a location on the same level; merge them",
                    positions[key],
                )
            else:
                positions[key] = j.id
        used: set[str] = set()
        pairs: dict[tuple[str, str], str] = {}
        for w in m.walls.values():
            self.level_ref(w.id, w.level_id)
            ok_start = self.ref(w.id, "start_joint_id", w.start_joint_id, "wall_joints")
            ok_end = self.ref(w.id, "end_joint_id", w.end_joint_id, "wall_joints")
            used.update((w.start_joint_id, w.end_joint_id))
            if ok_start and ok_end:
                a, b = m.wall_joints[w.start_joint_id], m.wall_joints[w.end_joint_id]
                for j in (a, b):
                    if j.level_id != w.level_id:
                        self.error(IssueCode.LEVEL_MISMATCH, w.id, f"joint {j.id} is on another level", j.id)
                if a.position == b.position:
                    self.error(IssueCode.WALL_ZERO_LENGTH, w.id, "wall has zero length")
                pair = (min(w.start_joint_id, w.end_joint_id), max(w.start_joint_id, w.end_joint_id))
                if pair in pairs:
                    self.error(
                        IssueCode.WALL_DUPLICATE, w.id, "another wall connects the same joints", pairs[pair]
                    )
                else:
                    pairs[pair] = w.id
            if w.assembly_id is not None and self.ref(w.id, "assembly_id", w.assembly_id, "wall_assemblies"):
                total = m.wall_assemblies[w.assembly_id].total_thickness_mm
                if total != w.thickness_mm:
                    self.error(
                        IssueCode.ASSEMBLY_THICKNESS_MISMATCH,
                        w.id,
                        f"thickness {w.thickness_mm} mm != assembly total {total} mm",
                        w.assembly_id,
                    )
        for j in m.wall_joints.values():
            if j.id not in used:
                self.warn(IssueCode.JOINT_ORPHAN, j.id, "joint is not used by any wall")

    def wall_length(self, wall: Wall) -> float | None:
        joints = self.m.wall_joints
        if wall.start_joint_id not in joints or wall.end_joint_id not in joints:
            return None
        a, b = joints[wall.start_joint_id].position, joints[wall.end_joint_id].position
        return math.hypot(b.x - a.x, b.y - a.y)

    def wall_height(self, wall: Wall) -> int | None:
        if wall.height_mm is not None:
            return wall.height_mm
        level = self.m.levels.get(wall.level_id)
        return None if level is None else level.default_wall_height_mm

    def check_openings(self) -> None:
        m = self.m
        by_wall: dict[str, list[Opening]] = defaultdict(list)
        openings: Iterable[Opening] = [*m.doors.values(), *m.windows.values()]
        for op in openings:
            if not self.ref(op.id, "wall_id", op.wall_id, "walls"):
                continue
            wall = m.walls[op.wall_id]
            by_wall[wall.id].append(op)
            length = self.wall_length(wall)
            # exact half-width arithmetic: compare doubled quantities
            if length is not None and (
                2 * op.center_offset_mm - op.width_mm < 0
                or 2 * op.center_offset_mm + op.width_mm > 2 * length + 1e-9
            ):
                self.error(
                    IssueCode.OPENING_OUT_OF_BOUNDS,
                    op.id,
                    f"opening [{op.center_offset_mm} +/- {op.width_mm / 2}] exceeds wall length {length:.1f}",
                    wall.id,
                )
            height = self.wall_height(wall)
            if height is not None and op.sill_height_mm + op.height_mm > height:
                self.error(
                    IssueCode.OPENING_TOO_TALL,
                    op.id,
                    f"sill + height = {op.sill_height_mm + op.height_mm} mm exceeds wall height {height} mm",
                    wall.id,
                )
        for wall_id, ops in by_wall.items():
            ordered = sorted(ops, key=lambda o: (2 * o.center_offset_mm - o.width_mm, o.id))
            for prev, nxt in itertools.pairwise(ordered):
                if 2 * nxt.center_offset_mm - nxt.width_mm < 2 * prev.center_offset_mm + prev.width_mm:
                    self.error(
                        IssueCode.OPENING_OVERLAP, nxt.id, f"overlaps opening {prev.id}", prev.id, wall_id
                    )

    def check_level_scoped(self) -> None:
        m = self.m
        scoped: list[tuple[str, str]] = [
            *((e.id, e.level_id) for e in m.rooms.values()),
            *((e.id, e.level_id) for e in m.columns.values()),
            *((e.id, e.level_id) for e in m.beams.values()),
            *((e.id, e.level_id) for e in m.slabs.values()),
            *((e.id, e.level_id) for e in m.roofs.values()),
            *((e.id, e.level_id) for e in m.dimensions.values()),
        ]
        for entity_id, level_id in scoped:
            self.level_ref(entity_id, level_id)
        for room in m.rooms.values():
            for attr in ("floor_finish_id", "wall_finish_id", "ceiling_finish_id"):
                self.ref(room.id, attr, getattr(room, attr), "materials")
        for f in m.furniture.values():
            self.level_ref(f.id, f.level_id)
            if (
                f.room_id is not None
                and self.ref(f.id, "room_id", f.room_id, "rooms")
                and m.rooms[f.room_id].level_id != f.level_id
            ):
                self.error(
                    IssueCode.LEVEL_MISMATCH,
                    f.id,
                    "furniture and its room are on different levels",
                    f.room_id,
                )

    def check_staircases(self) -> None:
        m = self.m
        for s in m.staircases.values():
            ok_base = self.ref(s.id, "base_level_id", s.base_level_id, "levels")
            ok_top = self.ref(s.id, "top_level_id", s.top_level_id, "levels")
            if not (ok_base and ok_top):
                continue
            base, top = m.levels[s.base_level_id], m.levels[s.top_level_id]
            if base.building_id != top.building_id:
                self.error(
                    IssueCode.BUILDING_MISMATCH, s.id, "staircase connects levels of different buildings"
                )
            if top.elevation_mm <= base.elevation_mm:
                self.error(IssueCode.STAIR_ELEVATION, s.id, "top level must be above base level")

    def check_dimensions(self) -> None:
        m = self.m
        for d in m.dimensions.values():
            for anchor in (d.start, d.end):
                if (
                    isinstance(anchor, JointAnchor)
                    and self.ref(d.id, "anchor.joint_id", anchor.joint_id, "wall_joints")
                    and m.wall_joints[anchor.joint_id].level_id != d.level_id
                ):
                    self.error(
                        IssueCode.LEVEL_MISMATCH,
                        d.id,
                        "dimension anchor joint is on another level",
                        anchor.joint_id,
                    )

    def check_constraints(self) -> None:
        m = self.m
        for c in m.constraints.values():
            match c:
                case (
                    RoomAreaConstraint()
                    | RoomMinDimensionConstraint()
                    | DaylightAccessConstraint()
                    | RoomOrientationConstraint()
                ):
                    self.ref(c.id, "room_id", c.room_id, "rooms")
                case AdjacencyConstraint():
                    a = self.ref(c.id, "room_a_id", c.room_a_id, "rooms")
                    b = self.ref(c.id, "room_b_id", c.room_b_id, "rooms")
                    if a and b and m.rooms[c.room_a_id].level_id != m.rooms[c.room_b_id].level_id:
                        self.warn(
                            IssueCode.LEVEL_MISMATCH, c.id, "adjacency between rooms on different levels"
                        )
                case WallLengthConstraint():
                    self.ref(c.id, "wall_id", c.wall_id, "walls")


def _material_refs(m: BuildingModel) -> Iterable[tuple[str, str | None]]:
    for col in m.columns.values():
        yield col.id, col.material_id
    for beam in m.beams.values():
        yield beam.id, beam.material_id
    for slab in m.slabs.values():
        yield slab.id, slab.material_id
    for roof in m.roofs.values():
        yield roof.id, roof.material_id


def validate_integrity(model: BuildingModel) -> ValidationReport:
    """Run all cross-entity checks.

    Deterministic: issues are sorted by (code, entity_id, message) so equal models
    always yield identical reports regardless of collection insertion order.
    """
    issues = _Checker(model).run()
    issues.sort(key=lambda i: (i.code.value, i.entity_id, i.message))
    return ValidationReport(issues=issues)
