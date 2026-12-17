"""Shared, typed, permission-checked, auditable AI Tool Registry (all 19 ARCHON tools)."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from archon_ai.schemas import DesignBrief, ToolInvocationLog
from archon_ai.solver import generate_layout_candidates
from archon_cbm import BuildingModel, ChangeSet, EntityKind, apply_changeset, make_changeset, new_id
from archon_cbm.entities import (
    Door,
    DoorKind,
    Level,
    RoomBoundaryMode,
    RoomFunction,
    Side,
    WallKind,
    Window,
    WindowKind,
)
from archon_cbm.primitives import Point2D
from archon_geometry import (
    analyze_plot,
    calculate_room_area,
    create_room,
    create_wall,
    derive,
    merge_walls,
    move_wall,
    split_wall,
    validate_geometry,
)


class ToolPermissionError(PermissionError):
    """Raised when the invoking user lacks the required permission for an AI tool."""


class ToolValidationError(ValueError):
    """Raised when AI tool arguments fail strict Pydantic schema validation."""


@dataclass
class ToolContext:
    """Per-run execution context carrying the invoking user's permissions and active CBM."""

    org_id: str
    user_id: str
    permissions: frozenset[str]
    run_id: str
    request_id: str
    model: BuildingModel
    active_level_id: str
    logs: list[ToolInvocationLog] = field(default_factory=list)


@dataclass(frozen=True)
class ToolDefinition:
    name: str
    version: int
    description: str
    required_permission: str
    mutates: bool
    args_schema: type[BaseModel]
    handler: Callable[[ToolContext, Any], dict[str, Any]]


# --- Strict Pydantic Argument Schemas for all 19 Required Tools ---


class AnalyzePlotArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")


class GenerateLayoutsArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    level_id: str
    brief: DesignBrief
    num_candidates: int = Field(default=3, ge=1, le=3)
    seed: int = Field(default=42, ge=0)


class CreateFloorArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=80)
    height_mm: int = Field(default=3200, ge=2200, le=6000)


class CreateRoomArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    level_id: str
    name: str
    function: RoomFunction = RoomFunction.LIVING
    anchor_x: int
    anchor_y: int


class CreateWallArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    level_id: str
    start_x: int
    start_y: int
    end_x: int
    end_y: int
    kind: WallKind = WallKind.INTERIOR
    thickness_mm: int = Field(default=150, ge=50, le=1000)


class MoveWallArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    wall_id: str
    dx_mm: int
    dy_mm: int


class SplitWallArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    wall_id: str
    at_x: int
    at_y: int


class MergeWallsArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    wall_a_id: str
    wall_b_id: str


class AddDoorArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    wall_id: str
    center_offset_mm: int = Field(ge=0)
    width_mm: int = Field(default=900, ge=600, le=2400)
    height_mm: int = Field(default=2100, ge=1800, le=2800)


class AddWindowArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    wall_id: str
    center_offset_mm: int = Field(ge=0)
    width_mm: int = Field(default=1200, ge=400, le=4000)
    height_mm: int = Field(default=1200, ge=400, le=2400)
    sill_height_mm: int = Field(default=900, ge=0, le=2000)


class CalculateRoomAreaArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    room_id: str


class ValidateGeometryArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")


class EvaluateConstraintsArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    min_room_area_m2: float = Field(default=4.0, gt=0.0)


class OptimizeLayoutArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    level_id: str
    brief: DesignBrief
    seed: int = Field(default=99, ge=0)


class EstimateMaterialsArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")


class EstimateCostArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rate_per_m2_usd: float = Field(default=1450.0, gt=100.0, le=20_000.0)


class CompareDesignsArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    candidates: list[dict[str, Any]] = Field(min_length=1)


class GenerateDrawingArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    level_id: str
    format: str = Field(default="svg")


class CreateRevisionArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    proposal_key: str
    summary: str = Field(min_length=2, max_length=200)


# --- Tool Implementations (strictly deterministic via archon_geometry / CP-SAT) ---


def _rebuild_model(model: BuildingModel, **updates: Any) -> BuildingModel:
    data = model.model_dump(mode="json")
    data.update(updates)
    return BuildingModel.model_validate(data)


def _tool_analyze_plot(ctx: ToolContext, _args: AnalyzePlotArgs) -> dict[str, Any]:
    res = analyze_plot(ctx.model)
    return {
        "area_m2": round(res.area_m2, 2),
        "perimeter_m": round(res.perimeter_mm / 1000.0, 2),
        "buildable_area_m2": round(res.buildable_area_m2, 2),
        "true_north_deg": ctx.model.site.true_north_deg,
        "road_edge_indices": list(ctx.model.site.plot.road_edge_indices),
    }


def _tool_generate_layouts(ctx: ToolContext, args: GenerateLayoutsArgs) -> dict[str, Any]:
    proposals = generate_layout_candidates(
        ctx.model,
        level_id=args.level_id,
        brief=args.brief,
        num_candidates=args.num_candidates,
        base_seed=args.seed,
    )
    return {"count": len(proposals), "proposals": [p.model_dump(mode="json") for p in proposals]}


def _tool_create_floor(ctx: ToolContext, args: CreateFloorArgs) -> dict[str, Any]:
    bld_id = next(iter(ctx.model.buildings))
    max_idx = max((lv.index for lv in ctx.model.levels.values()), default=-1)
    top_elev = max((lv.elevation_mm + lv.height_mm for lv in ctx.model.levels.values()), default=0)
    lid = new_id(EntityKind.LEVEL)
    lv = Level(
        id=lid,
        building_id=bld_id,
        name=args.name,
        index=max_idx + 1,
        elevation_mm=top_elev,
        height_mm=args.height_mm,
        default_wall_height_mm=max(2400, args.height_mm - 200),
    )
    levels = {k: v.model_dump(mode="json") for k, v in ctx.model.levels.items()}
    levels[lid] = lv.model_dump(mode="json")
    cand = _rebuild_model(ctx.model, levels=levels)
    cs = make_changeset(
        ctx.model, cand, changeset_id=f"{ctx.run_id}-flr", summary=f"Create floor {args.name}"
    )
    ctx.model = cand
    return {"level_id": lid, "changeset": cs.model_dump(mode="json")}


def _tool_create_room(ctx: ToolContext, args: CreateRoomArgs) -> dict[str, Any]:
    cs: ChangeSet = create_room(
        ctx.model,
        level_id=args.level_id,
        name=args.name,
        function=args.function,
        boundary_mode=RoomBoundaryMode.WALLS,
        anchor=Point2D(x=args.anchor_x, y=args.anchor_y),
        changeset_id=f"{ctx.run_id}-rm",
    )
    ctx.model = apply_changeset(ctx.model, cs)
    return {"changeset": cs.model_dump(mode="json")}


def _tool_create_wall(ctx: ToolContext, args: CreateWallArgs) -> dict[str, Any]:
    cs = create_wall(
        ctx.model,
        level_id=args.level_id,
        start=Point2D(x=args.start_x, y=args.start_y),
        end=Point2D(x=args.end_x, y=args.end_y),
        kind=args.kind,
        thickness_mm=args.thickness_mm,
        changeset_id=f"{ctx.run_id}-wal",
    )
    ctx.model = apply_changeset(ctx.model, cs)
    return {"changeset": cs.model_dump(mode="json")}


def _tool_move_wall(ctx: ToolContext, args: MoveWallArgs) -> dict[str, Any]:
    cs = move_wall(
        ctx.model,
        wall_id=args.wall_id,
        dx_mm=args.dx_mm,
        dy_mm=args.dy_mm,
        changeset_id=f"{ctx.run_id}-mvw",
    )
    ctx.model = apply_changeset(ctx.model, cs)
    return {"changeset": cs.model_dump(mode="json")}


def _tool_split_wall(ctx: ToolContext, args: SplitWallArgs) -> dict[str, Any]:
    cs = split_wall(
        ctx.model,
        wall_id=args.wall_id,
        at=Point2D(x=args.at_x, y=args.at_y),
        changeset_id=f"{ctx.run_id}-spl",
    )
    ctx.model = apply_changeset(ctx.model, cs)
    return {"changeset": cs.model_dump(mode="json")}


def _tool_merge_walls(ctx: ToolContext, args: MergeWallsArgs) -> dict[str, Any]:
    cs = merge_walls(
        ctx.model,
        wall_a_id=args.wall_a_id,
        wall_b_id=args.wall_b_id,
        changeset_id=f"{ctx.run_id}-mrg",
    )
    ctx.model = apply_changeset(ctx.model, cs)
    return {"changeset": cs.model_dump(mode="json")}


def _tool_add_door(ctx: ToolContext, args: AddDoorArgs) -> dict[str, Any]:
    did = new_id(EntityKind.DOOR)
    doors = {k: v.model_dump(mode="json") for k, v in ctx.model.doors.items()}
    doors[did] = Door(
        id=did,
        wall_id=args.wall_id,
        center_offset_mm=args.center_offset_mm,
        width_mm=args.width_mm,
        height_mm=args.height_mm,
        sill_height_mm=0,
        kind=DoorKind.SINGLE_SWING,
        swing_side=Side.LEFT,
    ).model_dump(mode="json")
    cand = _rebuild_model(ctx.model, doors=doors)
    cs = make_changeset(ctx.model, cand, changeset_id=f"{ctx.run_id}-dor", summary=f"Add door {did}")
    ctx.model = cand
    return {"door_id": did, "changeset": cs.model_dump(mode="json")}


def _tool_add_window(ctx: ToolContext, args: AddWindowArgs) -> dict[str, Any]:
    wid = new_id(EntityKind.WINDOW)
    wins = {k: v.model_dump(mode="json") for k, v in ctx.model.windows.items()}
    wins[wid] = Window(
        id=wid,
        wall_id=args.wall_id,
        center_offset_mm=args.center_offset_mm,
        width_mm=args.width_mm,
        height_mm=args.height_mm,
        sill_height_mm=args.sill_height_mm,
        kind=WindowKind.CASEMENT,
    ).model_dump(mode="json")
    cand = _rebuild_model(ctx.model, windows=wins)
    cs = make_changeset(ctx.model, cand, changeset_id=f"{ctx.run_id}-win", summary=f"Add window {wid}")
    ctx.model = cand
    return {"window_id": wid, "changeset": cs.model_dump(mode="json")}


def _tool_calculate_room_area(ctx: ToolContext, args: CalculateRoomAreaArgs) -> dict[str, Any]:
    area_mm2 = calculate_room_area(ctx.model, args.room_id)
    return {"room_id": args.room_id, "area_mm2": round(area_mm2, 2), "area_m2": round(area_mm2 / 1e6, 2)}


def _tool_validate_geometry(ctx: ToolContext, _args: ValidateGeometryArgs) -> dict[str, Any]:
    report = validate_geometry(ctx.model)
    return {
        "ok": report.ok,
        "error_count": len(report.errors),
        "warning_count": len(report.warnings),
        "issues": [
            {
                "code": i.code.value,
                "severity": i.severity.value,
                "entity_id": i.entity_id,
                "message": i.message,
            }
            for i in report.issues
        ],
    }


def _tool_evaluate_constraints(ctx: ToolContext, args: EvaluateConstraintsArgs) -> dict[str, Any]:
    derived = derive(ctx.model)
    findings: list[dict[str, Any]] = []
    for dl in derived.levels.values():
        for rid, rt in dl.rooms.items():
            if rt.area_m2 < args.min_room_area_m2:
                findings.append(
                    {
                        "entity_id": rid,
                        "status": "advisory_warning",
                        "message": (
                            f"Room {rid} area ({rt.area_m2:.2f} m²) is below "
                            f"{args.min_room_area_m2:.1f} m² guideline."
                        ),
                    }
                )
    return {"advisory_only": True, "finding_count": len(findings), "findings": findings}


def _tool_optimize_layout(ctx: ToolContext, args: OptimizeLayoutArgs) -> dict[str, Any]:
    proposals = generate_layout_candidates(
        ctx.model, level_id=args.level_id, brief=args.brief, num_candidates=1, base_seed=args.seed
    )
    return {"count": len(proposals), "proposals": [p.model_dump(mode="json") for p in proposals]}


def _tool_estimate_materials(ctx: ToolContext, _args: EstimateMaterialsArgs) -> dict[str, Any]:
    wall_vol_m3 = 0.0
    wall_len_m = 0.0
    for w in ctx.model.walls.values():
        ja = ctx.model.wall_joints[w.start_joint_id].position
        jb = ctx.model.wall_joints[w.end_joint_id].position
        lv = ctx.model.levels[w.level_id]
        length_m = ((jb.x - ja.x) ** 2 + (jb.y - ja.y) ** 2) ** 0.5 / 1000.0
        height_m = (w.height_mm or lv.default_wall_height_mm) / 1000.0
        wall_len_m += length_m
        wall_vol_m3 += length_m * height_m * (w.thickness_mm / 1000.0)
    return {
        "wall_total_length_m": round(wall_len_m, 2),
        "wall_volume_m3": round(wall_vol_m3, 2),
        "door_count": len(ctx.model.doors),
        "window_count": len(ctx.model.windows),
    }


def _tool_estimate_cost(ctx: ToolContext, args: EstimateCostArgs) -> dict[str, Any]:
    derived = derive(ctx.model)
    net_m2 = sum(rt.area_m2 for dl in derived.levels.values() for rt in dl.rooms.values())
    shell_cost = net_m2 * args.rate_per_m2_usd
    openings_cost = len(ctx.model.doors) * 650.0 + len(ctx.model.windows) * 520.0
    total = round(shell_cost + openings_cost, 2)
    return {
        "advisory_only": True,
        "net_area_m2": round(net_m2, 2),
        "rate_per_m2_usd": args.rate_per_m2_usd,
        "estimated_low_usd": round(total * 0.88, 2),
        "estimated_mid_usd": total,
        "estimated_high_usd": round(total * 1.15, 2),
    }


def _tool_compare_designs(_ctx: ToolContext, args: CompareDesignsArgs) -> dict[str, Any]:
    ranked = sorted(
        args.candidates,
        key=lambda c: float((c.get("metrics") or {}).get("overall_score", 0.0)),
        reverse=True,
    )
    winner = ranked[0] if ranked else None
    return {
        "candidate_count": len(ranked),
        "recommended_key": winner.get("proposal_key") if winner else None,
        "ranking": [
            {
                "proposal_key": c.get("proposal_key"),
                "title": c.get("title"),
                "overall_score": (c.get("metrics") or {}).get("overall_score", 0.0),
                "total_net_area_m2": (c.get("metrics") or {}).get("total_net_area_m2", 0.0),
                "estimated_cost_usd": (c.get("metrics") or {}).get("estimated_cost_usd", 0.0),
            }
            for c in ranked
        ],
    }


def _tool_generate_drawing(ctx: ToolContext, args: GenerateDrawingArgs) -> dict[str, Any]:
    lv = ctx.model.levels.get(args.level_id)
    return {
        "level_id": args.level_id,
        "level_name": lv.name if lv else "Unknown",
        "format": args.format,
        "wall_count": sum(1 for w in ctx.model.walls.values() if w.level_id == args.level_id),
        "room_count": sum(1 for r in ctx.model.rooms.values() if r.level_id == args.level_id),
    }


def _tool_create_revision(_ctx: ToolContext, args: CreateRevisionArgs) -> dict[str, Any]:
    return {"proposal_key": args.proposal_key, "summary": args.summary, "ready_for_commit": True}


class ToolRegistry:
    """Central registry enforcing schema validation, RBAC permission checks, and audit logging."""

    def __init__(self) -> None:
        self._tools: dict[str, ToolDefinition] = {}

    def register(self, tool: ToolDefinition) -> None:
        self._tools[tool.name] = tool

    def names(self) -> list[str]:
        return sorted(self._tools)

    def get(self, name: str) -> ToolDefinition:
        if name not in self._tools:
            raise KeyError(f"Unknown AI tool: {name!r}")
        return self._tools[name]

    def json_schemas(self) -> list[dict[str, Any]]:
        return [
            {
                "name": t.name,
                "version": t.version,
                "description": t.description,
                "required_permission": t.required_permission,
                "mutates": t.mutates,
                "parameters": t.args_schema.model_json_schema(),
            }
            for t in self._tools.values()
        ]

    def invoke(
        self,
        ctx: ToolContext,
        *,
        step_id: str,
        tool_name: str,
        raw_args: dict[str, Any],
    ) -> dict[str, Any]:
        tool = self.get(tool_name)
        t0 = time.perf_counter()

        # 1. Permission check (deny-by-default; AI never exceeds user's RBAC permissions!)
        if tool.required_permission not in ctx.permissions:
            elapsed = round((time.perf_counter() - t0) * 1000.0, 2)
            ctx.logs.append(
                ToolInvocationLog(
                    step_id=step_id,
                    tool_name=tool.name,
                    tool_version=tool.version,
                    args=raw_args,
                    result_summary={"error": "permission_denied", "required": tool.required_permission},
                    status="denied",
                    permission_decision="denied",
                    latency_ms=elapsed,
                )
            )
            raise ToolPermissionError(f"Tool {tool.name!r} requires permission {tool.required_permission!r}.")

        # 2. Strict Pydantic schema validation
        try:
            validated = tool.args_schema.model_validate(raw_args)
        except ValidationError as exc:
            elapsed = round((time.perf_counter() - t0) * 1000.0, 2)
            ctx.logs.append(
                ToolInvocationLog(
                    step_id=step_id,
                    tool_name=tool.name,
                    tool_version=tool.version,
                    args=raw_args,
                    result_summary={"error": "validation_error", "detail": str(exc)[:300]},
                    status="error",
                    permission_decision="allowed",
                    latency_ms=elapsed,
                )
            )
            raise ToolValidationError(f"Invalid arguments for tool {tool.name!r}: {exc}") from exc

        # 3. Execute deterministic backing service
        try:
            result = tool.handler(ctx, validated)
        except Exception as exc:
            elapsed = round((time.perf_counter() - t0) * 1000.0, 2)
            ctx.logs.append(
                ToolInvocationLog(
                    step_id=step_id,
                    tool_name=tool.name,
                    tool_version=tool.version,
                    args=validated.model_dump(mode="json"),
                    result_summary={"error": type(exc).__name__, "detail": str(exc)[:300]},
                    status="error",
                    permission_decision="allowed",
                    latency_ms=elapsed,
                )
            )
            raise

        elapsed = round((time.perf_counter() - t0) * 1000.0, 2)
        summary = {k: v for k, v in result.items() if k not in ("proposals", "changeset")}
        if "proposals" in result:
            summary["proposal_count"] = len(result["proposals"])
        if "changeset" in result:
            summary["changeset_ops"] = len(result["changeset"].get("ops", []))
        ctx.logs.append(
            ToolInvocationLog(
                step_id=step_id,
                tool_name=tool.name,
                tool_version=tool.version,
                args=validated.model_dump(mode="json"),
                result_summary=summary,
                status="ok",
                permission_decision="allowed",
                latency_ms=elapsed,
            )
        )
        return result


def build_default_tool_registry() -> ToolRegistry:
    """Create the canonical ARCHON AI registry with all 19 required tools."""
    reg = ToolRegistry()
    specs = [
        ToolDefinition(
            "analyze_plot",
            1,
            "Compute plot area, setbacks, and buildable envelope.",
            "design.view",
            False,
            AnalyzePlotArgs,
            _tool_analyze_plot,
        ),
        ToolDefinition(
            "generate_layouts",
            1,
            "Generate diverse CP-SAT floor-plan layout candidates.",
            "design.edit",
            True,
            GenerateLayoutsArgs,
            _tool_generate_layouts,
        ),
        ToolDefinition(
            "create_floor",
            1,
            "Add a new building level to the canonical model.",
            "design.edit",
            True,
            CreateFloorArgs,
            _tool_create_floor,
        ),
        ToolDefinition(
            "create_room",
            1,
            "Create a wall-bounded room from an interior anchor.",
            "design.edit",
            True,
            CreateRoomArgs,
            _tool_create_room,
        ),
        ToolDefinition(
            "create_wall",
            1,
            "Create a straight wall segment on a level.",
            "design.edit",
            True,
            CreateWallArgs,
            _tool_create_wall,
        ),
        ToolDefinition(
            "move_wall",
            1,
            "Translate a wall by (dx_mm, dy_mm).",
            "design.edit",
            True,
            MoveWallArgs,
            _tool_move_wall,
        ),
        ToolDefinition(
            "split_wall",
            1,
            "Split an existing wall at a point.",
            "design.edit",
            True,
            SplitWallArgs,
            _tool_split_wall,
        ),
        ToolDefinition(
            "merge_walls",
            1,
            "Merge two collinear connected walls.",
            "design.edit",
            True,
            MergeWallsArgs,
            _tool_merge_walls,
        ),
        ToolDefinition(
            "add_door",
            1,
            "Place a door opening along a host wall.",
            "design.edit",
            True,
            AddDoorArgs,
            _tool_add_door,
        ),
        ToolDefinition(
            "add_window",
            1,
            "Place a window opening along a host wall.",
            "design.edit",
            True,
            AddWindowArgs,
            _tool_add_window,
        ),
        ToolDefinition(
            "calculate_room_area",
            1,
            "Compute exact derived net area of a room.",
            "design.view",
            False,
            CalculateRoomAreaArgs,
            _tool_calculate_room_area,
        ),
        ToolDefinition(
            "validate_geometry",
            1,
            "Run L3+L4 deterministic geometry validation.",
            "design.view",
            False,
            ValidateGeometryArgs,
            _tool_validate_geometry,
        ),
        ToolDefinition(
            "evaluate_constraints",
            1,
            "Evaluate advisory spatial constraints.",
            "design.view",
            False,
            EvaluateConstraintsArgs,
            _tool_evaluate_constraints,
        ),
        ToolDefinition(
            "optimize_layout",
            1,
            "Run targeted CP-SAT optimization for a single layout.",
            "design.edit",
            True,
            OptimizeLayoutArgs,
            _tool_optimize_layout,
        ),
        ToolDefinition(
            "estimate_materials",
            1,
            "Deterministic wall/opening material quantity takeoff.",
            "design.view",
            False,
            EstimateMaterialsArgs,
            _tool_estimate_materials,
        ),
        ToolDefinition(
            "estimate_cost",
            1,
            "Deterministic preliminary construction cost range.",
            "design.view",
            False,
            EstimateCostArgs,
            _tool_estimate_cost,
        ),
        ToolDefinition(
            "compare_designs",
            1,
            "Rank and compare layout candidates by computed metrics.",
            "design.view",
            False,
            CompareDesignsArgs,
            _tool_compare_designs,
        ),
        ToolDefinition(
            "generate_drawing",
            1,
            "Summarize drawing sheet metadata for a level.",
            "design.view",
            False,
            GenerateDrawingArgs,
            _tool_generate_drawing,
        ),
        ToolDefinition(
            "create_revision",
            1,
            "Approve and stage a candidate proposal for revision commit.",
            "design.approve",
            True,
            CreateRevisionArgs,
            _tool_create_revision,
        ),
    ]
    for s in specs:
        reg.register(s)
    return reg
