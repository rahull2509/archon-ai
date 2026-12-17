"""Typed Pydantic schemas for ARCHON AI briefs, plans, proposals, metrics, and tool logs."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from archon_cbm.entities import RoomFunction

IntentKind = Literal["generate", "edit", "analyze", "review", "estimate", "document", "question"]
TaskClass = Literal["classify", "extract", "plan", "reason", "vision"]
RoomZone = Literal["public", "private", "service", "circulation"]


class RoomRequirement(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str = Field(min_length=1, max_length=60)
    function: RoomFunction
    target_area_m2: float = Field(gt=1.5, le=500.0)
    min_width_mm: int = Field(default=2400, ge=1200, le=15_000)
    min_depth_mm: int = Field(default=2400, ge=1200, le=15_000)
    requires_exterior_wall: bool = True
    zone: RoomZone = "public"


class AdjacencyRequirement(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    room_a: str
    room_b: str
    hard: bool = False
    weight: int = Field(default=10, ge=1, le=100)


class DesignBrief(BaseModel):
    """Normalized architectural program extracted from natural language."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    summary: str = Field(min_length=1, max_length=500)
    building_type: str = "residential"
    storeys: int = Field(default=1, ge=1, le=20)
    style: str = "contemporary"
    target_total_area_m2: float | None = Field(default=None, gt=10.0, le=50_000.0)
    budget_usd: float | None = Field(default=None, gt=0.0)
    rooms: list[RoomRequirement] = Field(min_length=1, max_length=30)
    adjacencies: list[AdjacencyRequirement] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    unknowns: list[str] = Field(default_factory=list)


class SolvedRoomBox(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str
    function: RoomFunction
    zone: RoomZone
    x_mm: int
    y_mm: int
    width_mm: int
    depth_mm: int
    target_area_m2: float

    @property
    def area_m2(self) -> float:
        return (self.width_mm * self.depth_mm) / 1_000_000.0


class LayoutCandidateMetrics(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    geometry_valid: bool
    error_count: int
    warning_count: int
    room_count: int
    total_net_area_m2: float
    footprint_area_m2: float
    compactness_ratio: float = Field(ge=0.0, le=1.5)
    area_accuracy_score: float = Field(ge=0.0, le=1.0)
    adjacency_satisfaction: float = Field(ge=0.0, le=1.0)
    daylight_access_ratio: float = Field(ge=0.0, le=1.0)
    window_to_floor_ratio: float = Field(ge=0.0, le=1.0)
    estimated_cost_usd: float = Field(ge=0.0)
    overall_score: float = Field(ge=0.0, le=100.0)


class CandidateProposal(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    proposal_key: str
    title: str
    strategy: str
    seed: int
    rationale: str
    advisory_notice: str
    metrics: LayoutCandidateMetrics
    rooms: list[SolvedRoomBox] = Field(default_factory=list)
    changeset: dict[str, Any]
    validation_issues: list[dict[str, Any]] = Field(default_factory=list)
    repair_attempts: int = 0


class PlanStep(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    step_id: str
    agent: str
    tool: str | None = None
    description: str
    depends_on: list[str] = Field(default_factory=list)
    status: Literal["pending", "completed", "failed", "skipped"] = "pending"


class ToolInvocationLog(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    step_id: str
    tool_name: str
    tool_version: int
    args: dict[str, Any]
    result_summary: dict[str, Any]
    status: Literal["ok", "denied", "error"]
    permission_decision: Literal["allowed", "denied"]
    latency_ms: float


class OrchestratorResult(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    intent: IntentKind
    status: Literal["awaiting_approval", "completed", "failed"]
    provider: str
    model_name: str
    summary: str
    advisory_notice: str
    brief: DesignBrief | None = None
    plan: list[PlanStep] = Field(default_factory=list)
    tool_invocations: list[ToolInvocationLog] = Field(default_factory=list)
    proposals: list[CandidateProposal] = Field(default_factory=list)
    comparison: dict[str, Any] = Field(default_factory=dict)
    token_usage: dict[str, int] = Field(default_factory=dict)
    cost_usd: float = 0.0
    error_code: str | None = None
    error_message: str | None = None
