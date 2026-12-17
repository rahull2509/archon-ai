"""Pydantic API DTOs for AI Architect runs, tool logs, and candidate proposals."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class CreateAIRunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    prompt: str = Field(min_length=3, max_length=4000)
    active_level_id: str | None = Field(default=None, max_length=64)
    num_candidates: int = Field(default=3, ge=1, le=3)
    seed: int = Field(default=42, ge=0, le=1_000_000)


class AIToolInvocationDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True, frozen=True)

    id: uuid.UUID
    step_id: str
    tool_name: str
    tool_version: int
    args: dict[str, Any]
    result_summary: dict[str, Any]
    status: str
    permission_decision: str
    latency_ms: float
    created_at: datetime


class AIProposalDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True, frozen=True)

    id: uuid.UUID
    run_id: uuid.UUID
    model_id: uuid.UUID
    base_revision: int
    proposal_key: str
    title: str
    strategy: str
    seed: int
    rationale: str
    advisory_notice: str
    metrics: dict[str, Any]
    rooms: list[dict[str, Any]]
    validation_issues: list[dict[str, Any]]
    repair_attempts: int
    status: str
    committed_revision: int | None
    created_at: datetime
    decided_at: datetime | None


class AIRunResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True, frozen=True)

    id: uuid.UUID
    org_id: uuid.UUID
    project_id: uuid.UUID
    model_id: uuid.UUID
    prompt: str
    intent: str
    status: str
    provider: str
    model_name: str
    summary: str
    advisory_notice: str
    brief: dict[str, Any] | None
    plan: list[dict[str, Any]]
    comparison: dict[str, Any]
    token_usage: dict[str, Any]
    cost_usd: float
    error_code: str | None
    error_message: str | None
    created_at: datetime
    finished_at: datetime | None
    proposals: list[AIProposalDTO] = Field(default_factory=list)
    tool_invocations: list[AIToolInvocationDTO] = Field(default_factory=list)


class AnalysisRecordResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True, frozen=True)

    id: uuid.UUID
    model_id: uuid.UUID
    model_revision: int
    content_hash: str
    overall_score: float
    report: dict[str, Any]
    created_at: datetime


class WhatIfRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(default="What-If Scenario", min_length=2, max_length=120)
    glazing_scale_pct: float = Field(default=0.0, ge=-50.0, le=100.0)
    exterior_wall_thickness_delta_mm: int = Field(default=0, ge=-50, le=200)
    ceiling_height_mm: int | None = Field(default=None, ge=2400, le=5000)
    true_north_deg: float | None = Field(default=None, ge=0.0, lt=360.0)
    upgrade_windows_to_casement: bool = False


class OptimizeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    active_level_id: str | None = Field(default=None, max_length=64)


class ExtractPlanRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    active_level_id: str | None = Field(default=None, max_length=64)
    filename: str = Field(default="floorplan.svg", min_length=1, max_length=160)
    svg_content: str = Field(min_length=10, max_length=500_000)


class ExtractPlanResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    source_filename: str
    extractor: str
    confidence: float
    requires_human_confirmation: bool
    warnings: list[str]
    run: AIRunResponse


class CreateMemoryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    kind: str = Field(default="preference", pattern="^(preference|constraint|decision|material|feedback)$")
    content: str = Field(min_length=3, max_length=2000)
    tags: list[str] = Field(default_factory=list, max_length=12)
    source_revision: int | None = Field(default=None, ge=0)


class DesignMemoryDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True, frozen=True)

    id: uuid.UUID
    org_id: uuid.UUID
    project_id: uuid.UUID
    kind: str
    content: str
    tags: list[str]
    source_revision: int | None
    created_at: datetime
