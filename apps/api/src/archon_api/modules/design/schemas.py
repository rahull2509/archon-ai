"""Schemas for CBM design models, typed CAD commands, derived summaries, and revisions."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class CreateDesignModelRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=2, max_length=160)
    plot_width_mm: int = Field(default=15_000, ge=3_000, le=500_000)
    plot_depth_mm: int = Field(default=20_000, ge=3_000, le=500_000)
    true_north_deg: float = Field(default=0.0, ge=0.0, lt=360.0)


class DesignModelSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True, frozen=True)

    id: uuid.UUID
    org_id: uuid.UUID
    project_id: uuid.UUID
    model_entity_id: str
    name: str
    schema_version: str
    head_revision: int
    content_hash: str
    status: str
    created_at: datetime
    updated_at: datetime


class ValidationIssueDTO(BaseModel):
    model_config = ConfigDict(frozen=True)

    code: str
    severity: Literal["error", "warning"]
    entity_id: str
    message: str
    related_ids: list[str] = Field(default_factory=list)
    source_code: str | None = None


class DerivedRoomDTO(BaseModel):
    model_config = ConfigDict(frozen=True)

    room_id: str
    level_id: str
    area_mm2: float
    area_m2: float
    perimeter_mm: float
    min_width_mm: float
    net_outer_ring: list[list[float]]
    adjacent_room_ids: list[str]
    connected_room_ids: list[str]


class DerivedPlotDTO(BaseModel):
    model_config = ConfigDict(frozen=True)

    area_mm2: float
    area_m2: float
    perimeter_mm: float
    buildable_area_mm2: float
    buildable_area_m2: float
    buildable_outer_ring: list[list[float]]


class DerivedSummaryDTO(BaseModel):
    model_config = ConfigDict(frozen=True)

    plot: DerivedPlotDTO
    rooms: dict[str, DerivedRoomDTO]


class DesignModelStateResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    summary: DesignModelSummary
    document: dict[str, Any]
    derived: DerivedSummaryDTO
    validation_issues: list[ValidationIssueDTO]
    can_undo: bool
    can_redo: bool


CommandType = Literal[
    "create_level",
    "update_level",
    "delete_level",
    "create_wall",
    "create_wall_rectangle",
    "move_wall",
    "move_joint",
    "split_wall",
    "merge_walls",
    "delete_wall",
    "update_wall",
    "add_door",
    "update_door",
    "delete_door",
    "add_window",
    "update_window",
    "delete_window",
    "create_room",
    "update_room",
    "delete_room",
    "add_dimension",
    "delete_dimension",
    "add_furniture",
    "update_furniture",
    "delete_furniture",
    "add_roof",
    "update_roof",
    "delete_roof",
    "add_slab",
    "delete_slab",
    "add_staircase",
    "delete_staircase",
    "add_material",
    "update_material",
]


class ExecuteCommandRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    command_id: str = Field(min_length=8, max_length=64)
    type: CommandType
    base_revision: int = Field(ge=0)
    payload: dict[str, Any] = Field(default_factory=dict)


class CommandExecutionResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    revision: int
    content_hash: str
    changeset: dict[str, Any]
    document: dict[str, Any]
    derived: DerivedSummaryDTO
    validation_issues: list[ValidationIssueDTO]
    can_undo: bool
    can_redo: bool


class RevisionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True, frozen=True)

    id: uuid.UUID
    number: int
    parent_number: int | None
    command_id: str
    command_type: str
    summary: str
    author_kind: str
    content_hash: str
    created_at: datetime


class CreateNamedVersionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    label: str = Field(min_length=2, max_length=120)


class NamedVersionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True, frozen=True)

    id: uuid.UUID
    model_id: uuid.UUID
    revision_id: uuid.UUID
    label: str
    created_at: datetime
