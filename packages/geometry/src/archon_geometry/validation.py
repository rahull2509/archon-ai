"""Deterministic L4 geometric validation combining CBM L3 integrity with spatial/topological checks.

Hard rule: never silently repair invalid geometry. Every violation produces an explicit,
deterministically ordered :class:`GeometryValidationIssue`.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum

from shapely.geometry import LineString, Point

from archon_cbm import BuildingModel, Severity, validate_integrity
from archon_geometry.engine import DerivedModel, derive
from archon_geometry.primitives import (
    DERIVED_EPS_MM,
    IntersectionKind,
    polygon_to_shapely,
    validate_polygon_simple,
)


class GeometryIssueCode(StrEnum):
    # Propagated L3 integrity issues keep their code string in ``l3_code`` or map cleanly
    INTEGRITY_ERROR = "INTEGRITY_ERROR"
    INTEGRITY_WARNING = "INTEGRITY_WARNING"
    PLOT_SELF_INTERSECTING = "PLOT_SELF_INTERSECTING"
    WALL_INTERSECTION = "WALL_INTERSECTION"
    WALL_OVERLAP = "WALL_OVERLAP"
    WALL_GRAPH_DISCONNECTED = "WALL_GRAPH_DISCONNECTED"
    ELEMENT_OUTSIDE_PLOT = "ELEMENT_OUTSIDE_PLOT"
    ROOM_UNCLOSED = "ROOM_UNCLOSED"
    ROOM_ANCHOR_AMBIGUOUS = "ROOM_ANCHOR_AMBIGUOUS"
    POLYGON_SELF_INTERSECTING = "POLYGON_SELF_INTERSECTING"
    OPENING_JUNCTION_COLLISION = "OPENING_JUNCTION_COLLISION"
    GEOMETRY_OVERLAP = "GEOMETRY_OVERLAP"


@dataclass(frozen=True, slots=True)
class GeometryValidationIssue:
    code: GeometryIssueCode
    severity: Severity
    entity_id: str
    message: str
    related_ids: tuple[str, ...] = ()
    source_code: str | None = None


@dataclass(slots=True)
class GeometryValidationReport:
    issues: list[GeometryValidationIssue] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not any(i.severity is Severity.ERROR for i in self.issues)

    @property
    def errors(self) -> list[GeometryValidationIssue]:
        return [i for i in self.issues if i.severity is Severity.ERROR]

    @property
    def warnings(self) -> list[GeometryValidationIssue]:
        return [i for i in self.issues if i.severity is Severity.WARNING]

    def codes(self) -> set[GeometryIssueCode]:
        return {i.code for i in self.issues}


def validate_geometry(
    model: BuildingModel,
    *,
    derived: DerivedModel | None = None,
) -> GeometryValidationReport:
    """Run L3 integrity + full L4 geometric/topological validation deterministically."""
    d = derived if derived is not None else derive(model)
    issues: list[GeometryValidationIssue] = []

    # 1. L3 CBM integrity issues (zero-length walls, duplicate joints, invalid openings, missing refs)
    l3 = validate_integrity(model)
    for item in l3.issues:
        issues.append(
            GeometryValidationIssue(
                code=(
                    GeometryIssueCode.INTEGRITY_ERROR
                    if item.severity is Severity.ERROR
                    else GeometryIssueCode.INTEGRITY_WARNING
                ),
                severity=item.severity,
                entity_id=item.entity_id,
                message=item.message,
                related_ids=item.related_ids,
                source_code=item.code.value,
            )
        )

    # 2. Plot simplicity
    plot_poly = polygon_to_shapely(model.site.plot.boundary)
    if not d.plot.is_valid_simple:
        issues.append(
            GeometryValidationIssue(
                code=GeometryIssueCode.PLOT_SELF_INTERSECTING,
                severity=Severity.ERROR,
                entity_id=model.site.plot.id,
                message=f"plot boundary is not a valid simple polygon: {d.plot.validation_error}",
            )
        )
    # Buffered plot tolerance for boundary checks (elements sitting exactly on plot boundary are allowed)
    plot_bounds_check = plot_poly.buffer(DERIVED_EPS_MM) if d.plot.is_valid_simple else None

    # 3. Slabs and roofs polygon simplicity & plot containment
    for slab in model.slabs.values():
        ok, err = validate_polygon_simple(slab.boundary)
        if not ok:
            issues.append(
                GeometryValidationIssue(
                    code=GeometryIssueCode.POLYGON_SELF_INTERSECTING,
                    severity=Severity.ERROR,
                    entity_id=slab.id,
                    message=f"slab boundary is invalid: {err}",
                )
            )
        elif plot_bounds_check is not None and not plot_bounds_check.contains(
            polygon_to_shapely(slab.boundary)
        ):
            issues.append(
                GeometryValidationIssue(
                    code=GeometryIssueCode.ELEMENT_OUTSIDE_PLOT,
                    severity=Severity.ERROR,
                    entity_id=slab.id,
                    message="slab extends outside the plot boundary",
                    related_ids=(model.site.plot.id,),
                )
            )

    for roof in model.roofs.values():
        ok, err = validate_polygon_simple(roof.boundary)
        if not ok:
            issues.append(
                GeometryValidationIssue(
                    code=GeometryIssueCode.POLYGON_SELF_INTERSECTING,
                    severity=Severity.ERROR,
                    entity_id=roof.id,
                    message=f"roof boundary is invalid: {err}",
                )
            )
        elif plot_bounds_check is not None and not plot_bounds_check.contains(
            polygon_to_shapely(roof.boundary)
        ):
            issues.append(
                GeometryValidationIssue(
                    code=GeometryIssueCode.ELEMENT_OUTSIDE_PLOT,
                    severity=Severity.WARNING,
                    entity_id=roof.id,
                    message="roof footprint extends outside the plot boundary",
                    related_ids=(model.site.plot.id,),
                )
            )

    # 4. Per-level wall, opening, room, collision, and plot-containment checks
    for lid in sorted(d.levels):
        dl = d.levels[lid]

        # Wall intersections & overlaps
        for wi in dl.wall_intersections:
            if wi.intersection.kind is IntersectionKind.COLLINEAR_OVERLAP:
                issues.append(
                    GeometryValidationIssue(
                        code=GeometryIssueCode.WALL_OVERLAP,
                        severity=Severity.ERROR,
                        entity_id=wi.wall_a_id,
                        message=f"wall overlaps collinear wall {wi.wall_b_id}",
                        related_ids=(wi.wall_b_id,),
                    )
                )
            else:
                issues.append(
                    GeometryValidationIssue(
                        code=GeometryIssueCode.WALL_INTERSECTION,
                        severity=Severity.ERROR,
                        entity_id=wi.wall_a_id,
                        message=(
                            f"wall intersects wall {wi.wall_b_id} ({wi.intersection.kind.value}) "
                            "without a shared joint; split walls at the intersection"
                        ),
                        related_ids=(wi.wall_b_id,),
                    )
                )

        # Disconnected wall graph (advisory warning)
        if not dl.wall_graph.is_connected:
            n_comp = len([c for c in dl.wall_graph.components if len(c) >= 2])
            issues.append(
                GeometryValidationIssue(
                    code=GeometryIssueCode.WALL_GRAPH_DISCONNECTED,
                    severity=Severity.WARNING,
                    entity_id=lid,
                    message=f"level has {n_comp} disconnected wall components",
                )
            )

        # Wall & column plot containment
        if plot_bounds_check is not None:
            for wid, wg in dl.walls.items():
                line = LineString([wg.centerline.start.as_tuple(), wg.centerline.end.as_tuple()])
                if not plot_bounds_check.contains(line):
                    issues.append(
                        GeometryValidationIssue(
                            code=GeometryIssueCode.ELEMENT_OUTSIDE_PLOT,
                            severity=Severity.ERROR,
                            entity_id=wid,
                            message="wall extends outside the plot boundary",
                            related_ids=(model.site.plot.id,),
                        )
                    )
            for col in model.columns.values():
                if col.level_id == lid and not plot_bounds_check.contains(
                    Point(float(col.position.x), float(col.position.y))
                ):
                    issues.append(
                        GeometryValidationIssue(
                            code=GeometryIssueCode.ELEMENT_OUTSIDE_PLOT,
                            severity=Severity.ERROR,
                            entity_id=col.id,
                            message="column lies outside the plot boundary",
                            related_ids=(model.site.plot.id,),
                        )
                    )

        # Opening junction collisions
        for col_op in dl.opening_junction_collisions:
            issues.append(
                GeometryValidationIssue(
                    code=GeometryIssueCode.OPENING_JUNCTION_COLLISION,
                    severity=Severity.ERROR,
                    entity_id=col_op.opening_id,
                    message=(
                        f"opening is {col_op.actual_clearance_mm} mm from joint {col_op.joint_id}, "
                        f"less than required junction clearance {col_op.required_clearance_mm} mm"
                    ),
                    related_ids=(col_op.wall_id, col_op.joint_id),
                )
            )

        # Room resolution & manual boundary validity
        for r_issue in dl.room_resolution_issues:
            if "ambiguous" in r_issue.reason:
                code = GeometryIssueCode.ROOM_ANCHOR_AMBIGUOUS
            elif "invalid manual boundary" in r_issue.reason:
                code = GeometryIssueCode.POLYGON_SELF_INTERSECTING
            else:
                code = GeometryIssueCode.ROOM_UNCLOSED
            issues.append(
                GeometryValidationIssue(
                    code=code,
                    severity=Severity.ERROR,
                    entity_id=r_issue.room_id,
                    message=r_issue.reason,
                )
            )

        # STRtree geometric collisions
        for coll in dl.collisions:
            issues.append(
                GeometryValidationIssue(
                    code=GeometryIssueCode.GEOMETRY_OVERLAP,
                    severity=Severity.ERROR,
                    entity_id=coll.entity_a_id,
                    message=coll.message,
                    related_ids=(coll.entity_b_id,),
                )
            )

    issues.sort(key=lambda i: (i.code.value, i.entity_id, i.message))
    return GeometryValidationReport(issues=issues)
