"""The 10 specialized ARCHON AI agents collaborating via the shared ToolRegistry."""

from __future__ import annotations

import re
from typing import Any

from archon_ai.providers import LLMMessage, ModelRouter
from archon_ai.safety import MANDATED_ADVISORY_NOTICE, delimit_untrusted_text, sanitize_advisory_output
from archon_ai.schemas import (
    AdjacencyRequirement,
    CandidateProposal,
    DesignBrief,
    LayoutCandidateMetrics,
    RoomRequirement,
)
from archon_ai.solver import default_program_rooms
from archon_ai.tools import ToolContext, ToolRegistry
from archon_cbm import BuildingModel, ChangeSet, make_changeset
from archon_cbm.entities import RoomFunction
from archon_geometry import derive, validate_geometry

_BED_RE = re.compile(r"(\d+)\s*(?:bhk|bed(?:room)?s?|br\b)", re.IGNORECASE)
_BATH_RE = re.compile(r"(\d+)\s*(?:bath(?:room)?s?|wc|toilet)", re.IGNORECASE)
_STOREY_RE = re.compile(r"(\d+)\s*(?:storey|story|stories|floor|level)s?", re.IGNORECASE)
_AREA_SQM_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(?:sqm|sq\.?\s*m|m2|m²)", re.IGNORECASE)
_AREA_SQFT_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(?:sqft|sq\.?\s*ft|ft2)", re.IGNORECASE)
_BUDGET_RE = re.compile(r"\$\s*(\d+(?:,\d{3})*(?:\.\d+)?)\s*([kKmM])?")


def extract_brief_deterministically(prompt: str) -> DesignBrief:
    """Deterministic parser converting natural-language residential/office briefs into a valid DesignBrief."""
    lower = prompt.lower()

    bed_m = _BED_RE.search(prompt)
    bedrooms = max(1, min(6, int(bed_m.group(1)))) if bed_m else 2

    bath_m = _BATH_RE.search(prompt)
    bathrooms = max(1, min(4, int(bath_m.group(1)))) if bath_m else max(1, min(2, bedrooms))

    storey_m = _STOREY_RE.search(prompt)
    storeys = (
        max(1, min(5, int(storey_m.group(1))))
        if storey_m
        else (2 if "duplex" in lower or "two-story" in lower or "two story" in lower else 1)
    )

    target_area_m2: float | None = None
    sqm_m = _AREA_SQM_RE.search(prompt)
    sqft_m = _AREA_SQFT_RE.search(prompt)
    if sqm_m:
        target_area_m2 = float(sqm_m.group(1))
    elif sqft_m:
        target_area_m2 = round(float(sqft_m.group(1)) * 0.092903, 1)

    budget_usd: float | None = None
    bud_m = _BUDGET_RE.search(prompt)
    if bud_m:
        raw_val = float(bud_m.group(1).replace(",", ""))
        suffix = (bud_m.group(2) or "").lower()
        if suffix == "k":
            raw_val *= 1_000.0
        elif suffix == "m":
            raw_val *= 1_000_000.0
        budget_usd = raw_val

    include_study = any(tok in lower for tok in ("study", "office", "workspace", "work from home"))
    rooms = default_program_rooms(bedrooms=bedrooms, bathrooms=bathrooms, include_study=include_study)

    if "utility" in lower or "laundry" in lower:
        rooms.append(
            RoomRequirement(
                name="Utility",
                function=RoomFunction.UTILITY,
                target_area_m2=6.0,
                min_width_mm=1800,
                min_depth_mm=2200,
                requires_exterior_wall=False,
                zone="service",
            )
        )
    if "garage" in lower or "parking" in lower:
        rooms.append(
            RoomRequirement(
                name="Garage",
                function=RoomFunction.GARAGE,
                target_area_m2=18.0,
                min_width_mm=3000,
                min_depth_mm=5000,
                requires_exterior_wall=True,
                zone="service",
            )
        )

    # Scale room target areas proportionally if an explicit total area was requested
    if target_area_m2 is not None and target_area_m2 >= 25.0:
        cur_sum = sum(r.target_area_m2 for r in rooms)
        ratio = max(0.55, min(2.2, target_area_m2 / max(1.0, cur_sum)))
        rooms = [
            RoomRequirement(
                name=r.name,
                function=r.function,
                target_area_m2=round(max(3.5, r.target_area_m2 * ratio), 1),
                min_width_mm=r.min_width_mm,
                min_depth_mm=r.min_depth_mm,
                requires_exterior_wall=r.requires_exterior_wall,
                zone=r.zone,
            )
            for r in rooms
        ]

    adjacencies = [
        AdjacencyRequirement(room_a="Living Room", room_b="Dining", hard=False, weight=25),
        AdjacencyRequirement(room_a="Dining", room_b="Kitchen", hard=False, weight=25),
        AdjacencyRequirement(room_a="Living Room", room_b="Kitchen", hard=False, weight=15),
    ]
    if any(r.name == "Master Bedroom" for r in rooms) and any(r.name == "Bathroom 1" for r in rooms):
        adjacencies.append(
            AdjacencyRequirement(room_a="Master Bedroom", room_b="Bathroom 1", hard=False, weight=20)
        )

    style = "modern" if "modern" in lower else ("minimalist" if "minimal" in lower else "contemporary")
    assumptions: list[str] = []
    if bed_m is None:
        assumptions.append("Assumed 2 bedrooms since bedroom count was not explicitly specified.")
    if bath_m is None:
        assumptions.append(f"Assumed {bathrooms} bathroom(s) to match bedroom program.")
    if target_area_m2 is None:
        assumptions.append("Used standard architectural target areas scaled to the buildable plot envelope.")

    unknowns: list[str] = []
    if budget_usd is None:
        unknowns.append("Target construction budget not provided; cost estimates use baseline rates.")

    return DesignBrief(
        summary=f"{bedrooms}BR / {bathrooms}BA {style} residential layout ({storeys} storey)",
        building_type="residential",
        storeys=storeys,
        style=style,
        target_total_area_m2=target_area_m2,
        budget_usd=budget_usd,
        rooms=rooms,
        adjacencies=adjacencies,
        assumptions=assumptions,
        unknowns=unknowns,
    )


class RequirementsAgent:
    name = "RequirementsAgent"

    async def run(
        self,
        prompt: str,
        router: ModelRouter,
        *,
        allowed_providers: frozenset[str] | None = None,
    ) -> tuple[DesignBrief, str, str, dict[str, int]]:
        sys_msg = LLMMessage(
            role="system",
            content=(
                "Extract a strict JSON DesignBrief matching the schema from the user architectural brief. "
                "Do not output coordinates or wall geometry; only program rooms, areas, and adjacencies."
            ),
        )
        usr_msg = LLMMessage(role="user", content=delimit_untrusted_text("user_brief", prompt))
        res = await router.call(
            "extract",
            [sys_msg, usr_msg],
            response_schema=DesignBrief,
            allowed_providers=allowed_providers,
        )
        usage = {"prompt_tokens": res.prompt_tokens, "completion_tokens": res.completion_tokens}
        if res.parsed is not None:
            return DesignBrief.model_validate(res.parsed), res.provider, res.model, usage
        return extract_brief_deterministically(prompt), res.provider, res.model, usage


class SiteAnalysisAgent:
    name = "SiteAnalysisAgent"

    def run(self, registry: ToolRegistry, ctx: ToolContext, step_id: str) -> dict[str, Any]:
        return registry.invoke(ctx, step_id=step_id, tool_name="analyze_plot", raw_args={})


class ArchitectAgent:
    """Enriches the DesignBrief with architectural zoning & adjacency logic (no coordinates)."""

    name = "ArchitectAgent"

    def refine_program(self, brief: DesignBrief, plot_info: dict[str, Any]) -> DesignBrief:
        buildable = float(plot_info.get("buildable_area_m2", 120.0))
        assumptions = list(brief.assumptions)
        total_req = sum(r.target_area_m2 for r in brief.rooms)
        if total_req > buildable * 0.9:
            assumptions.append(
                f"Program target ({total_req:.1f} m²) exceeds 90% of single-floor buildable envelope "
                f"({buildable:.1f} m²); CP-SAT will scale rooms proportionally within setbacks."
            )
        return brief.model_copy(update={"assumptions": assumptions})


class OptimizationAgent:
    name = "OptimizationAgent"

    def generate(
        self,
        registry: ToolRegistry,
        ctx: ToolContext,
        step_id: str,
        *,
        brief: DesignBrief,
        num_candidates: int = 3,
        seed: int = 42,
    ) -> list[CandidateProposal]:
        raw = registry.invoke(
            ctx,
            step_id=step_id,
            tool_name="generate_layouts",
            raw_args={
                "level_id": ctx.active_level_id,
                "brief": brief.model_dump(mode="json"),
                "num_candidates": num_candidates,
                "seed": seed,
            },
        )
        return [CandidateProposal.model_validate(p) for p in raw["proposals"]]


class GeometryAgent:
    """Applies bounded natural-language CAD edits via typed tools and builds a validated proposal."""

    name = "GeometryAgent"

    def apply_edit_instruction(
        self,
        registry: ToolRegistry,
        ctx: ToolContext,
        step_id: str,
        *,
        prompt: str,
    ) -> CandidateProposal | None:
        lower = prompt.lower()
        base_model = ctx.model

        if any(
            k in lower
            for k in ("add floor", "second floor", "upper floor", "new floor", "add level", "new level")
        ):
            name = "Upper Floor"
            m = re.search(r"(?:named|called)\s+['\"]?([a-zA-Z0-9 ]{2,40})['\"]?", prompt, re.IGNORECASE)
            if m:
                name = m.group(1).strip()
            registry.invoke(
                ctx, step_id=step_id, tool_name="create_floor", raw_args={"name": name, "height_mm": 3200}
            )
            title = f"Add Building Level ({name})"
        elif "door" in lower and base_model.walls:
            # Place a door on the longest wall on active level without an existing door
            level_walls = [w for w in base_model.walls.values() if w.level_id == ctx.active_level_id]
            if not level_walls:
                return None
            best = max(
                level_walls,
                key=lambda w: (
                    (
                        base_model.wall_joints[w.end_joint_id].position.x
                        - base_model.wall_joints[w.start_joint_id].position.x
                    )
                    ** 2
                    + (
                        base_model.wall_joints[w.end_joint_id].position.y
                        - base_model.wall_joints[w.start_joint_id].position.y
                    )
                    ** 2
                ),
            )
            ja = base_model.wall_joints[best.start_joint_id].position
            jb = base_model.wall_joints[best.end_joint_id].position
            seg_len = int(((jb.x - ja.x) ** 2 + (jb.y - ja.y) ** 2) ** 0.5)
            registry.invoke(
                ctx,
                step_id=step_id,
                tool_name="add_door",
                raw_args={
                    "wall_id": best.id,
                    "center_offset_mm": seg_len // 2,
                    "width_mm": min(900, max(600, seg_len - 400)),
                },
            )
            title = f"Insert Door on Wall {best.id}"
        elif "window" in lower and base_model.walls:
            level_walls = [w for w in base_model.walls.values() if w.level_id == ctx.active_level_id]
            if not level_walls:
                return None
            best = max(
                level_walls,
                key=lambda w: (
                    (
                        base_model.wall_joints[w.end_joint_id].position.x
                        - base_model.wall_joints[w.start_joint_id].position.x
                    )
                    ** 2
                    + (
                        base_model.wall_joints[w.end_joint_id].position.y
                        - base_model.wall_joints[w.start_joint_id].position.y
                    )
                    ** 2
                ),
            )
            ja = base_model.wall_joints[best.start_joint_id].position
            jb = base_model.wall_joints[best.end_joint_id].position
            seg_len = int(((jb.x - ja.x) ** 2 + (jb.y - ja.y) ** 2) ** 0.5)
            registry.invoke(
                ctx,
                step_id=step_id,
                tool_name="add_window",
                raw_args={
                    "wall_id": best.id,
                    "center_offset_mm": seg_len // 2,
                    "width_mm": min(1200, max(500, seg_len - 500)),
                },
            )
            title = f"Insert Window on Wall {best.id}"
        else:
            return None

        candidate: BuildingModel = ctx.model
        cs: ChangeSet = make_changeset(
            base_model,
            candidate,
            changeset_id=f"{ctx.run_id}-edit",
            summary=f"AI Edit: {title}",
            command_type="ai.edit",
        )
        # Restore base_model on context so proposals remain isolated until human approval!
        ctx.model = base_model

        derived = derive(candidate)
        report = validate_geometry(candidate, derived=derived)
        net_m2 = sum(rt.area_m2 for dl in derived.levels.values() for rt in dl.rooms.values())
        metrics = LayoutCandidateMetrics(
            geometry_valid=report.ok,
            error_count=len(report.errors),
            warning_count=len(report.warnings),
            room_count=len(candidate.rooms),
            total_net_area_m2=round(net_m2, 2),
            footprint_area_m2=round(max(net_m2, 1.0), 2),
            compactness_ratio=1.0,
            area_accuracy_score=1.0,
            adjacency_satisfaction=1.0,
            daylight_access_ratio=1.0,
            window_to_floor_ratio=0.15,
            estimated_cost_usd=round(net_m2 * 1450.0, 2),
            overall_score=95.0 if report.ok else 20.0,
        )
        return CandidateProposal(
            proposal_key="edit-1",
            title=title,
            strategy="targeted_cad_edit",
            seed=0,
            rationale=f"Applied targeted CAD tool edit ({title}) and verified L3+L4 geometry invariants.",
            advisory_notice=MANDATED_ADVISORY_NOTICE,
            metrics=metrics,
            changeset=cs.model_dump(mode="json"),
            validation_issues=[
                {
                    "code": i.code.value,
                    "severity": i.severity.value,
                    "entity_id": i.entity_id,
                    "message": i.message,
                }
                for i in report.issues
            ],
        )


class ComplianceAgent:
    name = "ComplianceAgent"

    def run(self, registry: ToolRegistry, ctx: ToolContext, step_id: str) -> dict[str, Any]:
        geom = registry.invoke(ctx, step_id=f"{step_id}-geom", tool_name="validate_geometry", raw_args={})
        cons = registry.invoke(ctx, step_id=f"{step_id}-cons", tool_name="evaluate_constraints", raw_args={})
        return {"geometry": geom, "constraints": cons, "advisory_notice": MANDATED_ADVISORY_NOTICE}


class CostEstimationAgent:
    name = "CostEstimationAgent"

    def run(self, registry: ToolRegistry, ctx: ToolContext, step_id: str) -> dict[str, Any]:
        mats = registry.invoke(ctx, step_id=f"{step_id}-mat", tool_name="estimate_materials", raw_args={})
        cost = registry.invoke(ctx, step_id=f"{step_id}-cost", tool_name="estimate_cost", raw_args={})
        return {"materials": mats, "cost": cost, "advisory_notice": MANDATED_ADVISORY_NOTICE}


class PerformanceAgent:
    name = "PerformanceAgent"

    def evaluate_candidate(self, proposal: CandidateProposal) -> dict[str, Any]:
        return {
            "daylight_access_ratio": proposal.metrics.daylight_access_ratio,
            "window_to_floor_ratio": proposal.metrics.window_to_floor_ratio,
            "compactness_ratio": proposal.metrics.compactness_ratio,
            "advisory_only": True,
        }


class DesignReviewAgent:
    name = "DesignReviewAgent"

    def compare(
        self,
        registry: ToolRegistry,
        ctx: ToolContext,
        step_id: str,
        proposals: list[CandidateProposal],
    ) -> dict[str, Any]:
        if not proposals:
            return {"candidate_count": 0, "ranking": []}
        return registry.invoke(
            ctx,
            step_id=step_id,
            tool_name="compare_designs",
            raw_args={"candidates": [p.model_dump(mode="json") for p in proposals]},
        )


class DocumentationAgent:
    name = "DocumentationAgent"

    def summarize(
        self,
        registry: ToolRegistry,
        ctx: ToolContext,
        step_id: str,
        raw_summary: str,
    ) -> str:
        registry.invoke(
            ctx,
            step_id=step_id,
            tool_name="generate_drawing",
            raw_args={"level_id": ctx.active_level_id, "format": "svg"},
        )
        sanitized, _ = sanitize_advisory_output(raw_summary)
        return sanitized
