"""ARCHON_ORCHESTRATOR — Primary hierarchical multi-agent planner, executor, and verifier."""

from __future__ import annotations

import uuid

from archon_ai.agents import (
    ArchitectAgent,
    ComplianceAgent,
    CostEstimationAgent,
    DesignReviewAgent,
    DocumentationAgent,
    GeometryAgent,
    OptimizationAgent,
    PerformanceAgent,
    RequirementsAgent,
    SiteAnalysisAgent,
)
from archon_ai.providers import ModelRouter
from archon_ai.safety import MANDATED_ADVISORY_NOTICE, detect_prompt_injection, sanitize_advisory_output
from archon_ai.schemas import IntentKind, OrchestratorResult, PlanStep
from archon_ai.solver import SolverInfeasibleError
from archon_ai.tools import ToolContext, ToolPermissionError, ToolRegistry, build_default_tool_registry
from archon_cbm import BuildingModel

_INTENT_RULES: tuple[tuple[IntentKind, tuple[str, ...]], ...] = (
    (
        "generate",
        (
            "generate",
            "design a",
            "create a house",
            "floor plan",
            "layout",
            "bhk",
            "bedroom",
            "villa",
            "apartment",
        ),
    ),
    (
        "edit",
        (
            "add floor",
            "second floor",
            "upper floor",
            "new floor",
            "add level",
            "add door",
            "insert door",
            "add window",
            "insert window",
        ),
    ),
    ("estimate", ("cost", "budget", "boq", "material", "estimate", "price")),
    ("analyze", ("validate", "check", "compliance", "code", "plot", "setback", "analyze", "analyse")),
    ("review", ("review", "compare", "critique", "score")),
    ("document", ("drawing", "export", "report", "document")),
)


def classify_intent(prompt: str) -> IntentKind:
    """Deterministic intent classifier routing user prompts to the appropriate agent DAG."""
    lower = prompt.lower()
    for intent, keywords in _INTENT_RULES:
        if any(k in lower for k in keywords):
            return intent
    return "question"


class ArchonOrchestrator:
    """Coordinates all 10 specialized agents through the permissioned ToolRegistry."""

    def __init__(
        self,
        *,
        router: ModelRouter | None = None,
        registry: ToolRegistry | None = None,
    ) -> None:
        self.router = router or ModelRouter.from_environment()
        self.registry = registry or build_default_tool_registry()
        self.requirements_agent = RequirementsAgent()
        self.site_agent = SiteAnalysisAgent()
        self.architect_agent = ArchitectAgent()
        self.optimization_agent = OptimizationAgent()
        self.geometry_agent = GeometryAgent()
        self.compliance_agent = ComplianceAgent()
        self.cost_agent = CostEstimationAgent()
        self.performance_agent = PerformanceAgent()
        self.review_agent = DesignReviewAgent()
        self.documentation_agent = DocumentationAgent()

    async def _run_generate(
        self,
        *,
        prompt: str,
        ctx: ToolContext,
        num_candidates: int,
        seed: int,
        allowed_providers: frozenset[str] | None,
    ) -> OrchestratorResult:
        plan = [
            PlanStep(
                step_id="s1", agent="RequirementsAgent", description="Extract typed DesignBrief from prompt"
            ),
            PlanStep(
                step_id="s2",
                agent="SiteAnalysisAgent",
                tool="analyze_plot",
                description="Analyze plot & buildable setbacks",
                depends_on=["s1"],
            ),
            PlanStep(
                step_id="s3",
                agent="ArchitectAgent",
                description="Refine room program & zoning",
                depends_on=["s1", "s2"],
            ),
            PlanStep(
                step_id="s4",
                agent="OptimizationAgent",
                tool="generate_layouts",
                description="Run layout solver + geometry conversion & repair",
                depends_on=["s3"],
            ),
            PlanStep(
                step_id="s5",
                agent="DesignReviewAgent",
                tool="compare_designs",
                description="Rank & compare validated candidates",
                depends_on=["s4"],
            ),
            PlanStep(
                step_id="s6",
                agent="DocumentationAgent",
                tool="generate_drawing",
                description="Prepare explainable summary",
                depends_on=["s5"],
            ),
        ]

        brief, provider_used, model_used, token_usage = await self.requirements_agent.run(
            prompt, self.router, allowed_providers=allowed_providers
        )
        plan[0] = plan[0].model_copy(update={"status": "completed"})

        plot_info = self.site_agent.run(self.registry, ctx, "s2")
        plan[1] = plan[1].model_copy(update={"status": "completed"})

        refined_brief = self.architect_agent.refine_program(brief, plot_info)
        plan[2] = plan[2].model_copy(update={"status": "completed"})

        proposals = self.optimization_agent.generate(
            self.registry, ctx, "s4", brief=refined_brief, num_candidates=num_candidates, seed=seed
        )
        valid_proposals = [p for p in proposals if p.metrics.geometry_valid]
        if not valid_proposals:
            plan[3] = plan[3].model_copy(update={"status": "failed"})
            return OrchestratorResult(
                intent="generate",
                status="failed",
                provider=provider_used,
                model_name=model_used,
                summary="Could not produce a valid floor plan within the plot envelope.",
                advisory_notice=MANDATED_ADVISORY_NOTICE,
                brief=refined_brief,
                plan=plan,
                tool_invocations=ctx.logs,
                token_usage=token_usage,
                error_code="SOLVER_NO_VALID_CANDIDATE",
                error_message="All layout candidates failed L3/L4 validation after bounded repair attempts.",
            )
        plan[3] = plan[3].model_copy(update={"status": "completed"})

        comparison = self.review_agent.compare(self.registry, ctx, "s5", valid_proposals)
        comparison["performance"] = {
            p.proposal_key: self.performance_agent.evaluate_candidate(p) for p in valid_proposals
        }
        plan[4] = plan[4].model_copy(update={"status": "completed"})

        top = valid_proposals[0]
        raw_summary = (
            f"Generated {len(valid_proposals)} validated layout candidate(s) for "
            f"{refined_brief.summary} on a {plot_info['buildable_area_m2']} m² buildable envelope. "
            f"Top ranked: {top.title} (score {top.metrics.overall_score}/100, "
            f"{top.metrics.total_net_area_m2} m² net, est. ${top.metrics.estimated_cost_usd:,.0f}). "
            "Review and approve a proposal to commit it as a new model revision."
        )
        summary = self.documentation_agent.summarize(self.registry, ctx, "s6", raw_summary)
        plan[5] = plan[5].model_copy(update={"status": "completed"})

        return OrchestratorResult(
            intent="generate",
            status="awaiting_approval",
            provider=provider_used,
            model_name=model_used,
            summary=summary,
            advisory_notice=MANDATED_ADVISORY_NOTICE,
            brief=refined_brief,
            plan=plan,
            tool_invocations=ctx.logs,
            proposals=valid_proposals,
            comparison=comparison,
            token_usage=token_usage,
        )

    def _run_edit(self, *, prompt: str, ctx: ToolContext) -> OrchestratorResult:
        plan = [
            PlanStep(
                step_id="s1", agent="GeometryAgent", description="Plan targeted CAD tool edit & validate"
            )
        ]
        proposal = self.geometry_agent.apply_edit_instruction(self.registry, ctx, "s1", prompt=prompt)
        if proposal is None or not proposal.metrics.geometry_valid:
            plan[0] = plan[0].model_copy(update={"status": "failed"})
            return OrchestratorResult(
                intent="edit",
                status="failed",
                provider="deterministic",
                model_name="archon-deterministic-v1",
                summary="Could not safely apply the requested CAD edit to the current level.",
                advisory_notice=MANDATED_ADVISORY_NOTICE,
                plan=plan,
                tool_invocations=ctx.logs,
                error_code="EDIT_NOT_APPLICABLE",
                error_message="No valid target geometry found on active level for this edit.",
            )
        plan[0] = plan[0].model_copy(update={"status": "completed"})
        clean_summary, _ = sanitize_advisory_output(
            f"Prepared validated proposal '{proposal.title}'. "
            "Approve to commit to the Canonical Building Model."
        )
        return OrchestratorResult(
            intent="edit",
            status="awaiting_approval",
            provider="deterministic",
            model_name="archon-deterministic-v1",
            summary=clean_summary,
            advisory_notice=MANDATED_ADVISORY_NOTICE,
            plan=plan,
            tool_invocations=ctx.logs,
            proposals=[proposal],
            comparison={"candidate_count": 1, "recommended_key": proposal.proposal_key},
        )

    def _run_estimate(self, *, ctx: ToolContext) -> OrchestratorResult:
        plan = [
            PlanStep(
                step_id="s1",
                agent="CostEstimationAgent",
                tool="estimate_cost",
                description="Compute deterministic material QTO and cost range",
            )
        ]
        est = self.cost_agent.run(self.registry, ctx, "s1")
        plan[0] = plan[0].model_copy(update={"status": "completed"})
        c, m = est["cost"], est["materials"]
        clean_summary, _ = sanitize_advisory_output(
            f"Preliminary QTO: {m['wall_total_length_m']} m walls ({m['wall_volume_m3']} m³), "
            f"{m['door_count']} doors, {m['window_count']} windows. "
            f"Advisory estimate ({c['net_area_m2']} m² net): "
            f"${c['estimated_low_usd']:,.0f}–${c['estimated_high_usd']:,.0f} "
            f"(mid ${c['estimated_mid_usd']:,.0f})."
        )
        return OrchestratorResult(
            intent="estimate",
            status="completed",
            provider="deterministic",
            model_name="archon-deterministic-v1",
            summary=clean_summary,
            advisory_notice=MANDATED_ADVISORY_NOTICE,
            plan=plan,
            tool_invocations=ctx.logs,
            comparison=est,
        )

    def _run_analyze(self, *, intent: IntentKind, ctx: ToolContext) -> OrchestratorResult:
        plan = [
            PlanStep(
                step_id="s1",
                agent="SiteAnalysisAgent",
                tool="analyze_plot",
                description="Analyze plot metrics",
            ),
            PlanStep(
                step_id="s2",
                agent="ComplianceAgent",
                tool="validate_geometry",
                description="Run L3+L4 geometry & advisory checks",
            ),
        ]
        plot_info = self.site_agent.run(self.registry, ctx, "s1")
        plan[0] = plan[0].model_copy(update={"status": "completed"})
        comp = self.compliance_agent.run(self.registry, ctx, "s2")
        plan[1] = plan[1].model_copy(update={"status": "completed"})
        g = comp["geometry"]
        clean_summary, _ = sanitize_advisory_output(
            f"Plot area {plot_info['area_m2']} m² (buildable {plot_info['buildable_area_m2']} m²). "
            f"Deterministic geometry check: {'PASS' if g['ok'] else 'ISSUES FOUND'} "
            f"({g['error_count']} error(s), {g['warning_count']} warning(s)); "
            f"advisory spatial findings: {comp['constraints']['finding_count']}."
        )
        return OrchestratorResult(
            intent=intent,
            status="completed",
            provider="deterministic",
            model_name="archon-deterministic-v1",
            summary=clean_summary,
            advisory_notice=MANDATED_ADVISORY_NOTICE,
            plan=plan,
            tool_invocations=ctx.logs,
            comparison={"plot": plot_info, "compliance": comp},
        )

    async def execute(
        self,
        *,
        prompt: str,
        model: BuildingModel,
        active_level_id: str,
        org_id: str,
        user_id: str,
        permissions: frozenset[str],
        num_candidates: int = 3,
        seed: int = 42,
        run_id: str | None = None,
        request_id: str | None = None,
        allowed_providers: frozenset[str] | None = None,
    ) -> OrchestratorResult:
        injection_hits = detect_prompt_injection(prompt)
        if injection_hits:
            return OrchestratorResult(
                intent="question",
                status="failed",
                provider="safety_guard",
                model_name="archon-safety-v1",
                summary=(
                    "Request blocked by ARCHON safety guardrails (untrusted instruction pattern detected)."
                ),
                advisory_notice=MANDATED_ADVISORY_NOTICE,
                error_code="PROMPT_INJECTION_BLOCKED",
                error_message=f"Blocked pattern(s): {', '.join(injection_hits)}",
            )

        intent = classify_intent(prompt)
        ctx = ToolContext(
            org_id=org_id,
            user_id=user_id,
            permissions=permissions,
            run_id=run_id or f"run_{uuid.uuid4().hex[:12]}",
            request_id=request_id or f"req_{uuid.uuid4().hex[:12]}",
            model=model,
            active_level_id=active_level_id,
        )

        try:
            if intent == "generate":
                res = await self._run_generate(
                    prompt=prompt,
                    ctx=ctx,
                    num_candidates=num_candidates,
                    seed=seed,
                    allowed_providers=allowed_providers,
                )
            elif intent == "edit":
                res = self._run_edit(prompt=prompt, ctx=ctx)
            elif intent == "estimate":
                res = self._run_estimate(ctx=ctx)
            else:
                res = self._run_analyze(intent=intent, ctx=ctx)
        except ToolPermissionError as exc:
            return OrchestratorResult(
                intent=intent,
                status="failed",
                provider="deterministic",
                model_name="archon-deterministic-v1",
                summary=f"Permission denied: {exc}",
                advisory_notice=MANDATED_ADVISORY_NOTICE,
                tool_invocations=ctx.logs,
                error_code="TOOL_PERMISSION_DENIED",
                error_message=str(exc),
            )
        except SolverInfeasibleError as exc:
            return OrchestratorResult(
                intent=intent,
                status="failed",
                provider="deterministic",
                model_name="archon-deterministic-v1",
                summary=f"Layout optimization could not satisfy constraints: {exc}",
                advisory_notice=MANDATED_ADVISORY_NOTICE,
                tool_invocations=ctx.logs,
                error_code="SOLVER_INFEASIBLE",
                error_message=str(exc),
            )
        return res
