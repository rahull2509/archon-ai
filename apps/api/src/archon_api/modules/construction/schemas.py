"""Pydantic request/response schemas for the Phase 7 Construction Engine API."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class PriceItemOverrideInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    item_code: str = Field(min_length=2, max_length=40)
    trade: str = Field(min_length=2, max_length=32)
    description: str = Field(min_length=2, max_length=200)
    unit: Literal["m2", "m3", "m", "kg", "ea", "point", "ls"]
    material_rate: float = Field(ge=0.0)
    labor_rate: float = Field(ge=0.0)
    waste_factor_pct: float = Field(default=5.0, ge=0.0, le=50.0)
    embodied_carbon_kg_per_unit: float = Field(default=0.0, ge=0.0)


class CreatePriceBookRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=2, max_length=40, pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]*$")
    name: str = Field(min_length=2, max_length=160)
    region_code: str = Field(min_length=2, max_length=32)
    base_region_code: str = Field(default="US-NAT", min_length=2, max_length=32)
    currency: str = Field(min_length=3, max_length=3)
    version: str = Field(default="1.0", min_length=1, max_length=32)
    material_multiplier: float = Field(default=1.0, gt=0.0, le=20.0)
    labor_multiplier: float = Field(default=1.0, gt=0.0, le=20.0)
    overhead_pct: float = Field(default=10.0, ge=0.0, le=40.0)
    contingency_pct: float = Field(default=8.0, ge=0.0, le=35.0)
    is_default: bool = False
    overrides: list[PriceItemOverrideInput] = Field(default_factory=list, max_length=100)


class PriceBookSummaryDTO(BaseModel):
    id: uuid.UUID | None = None
    source: Literal["builtin", "organization"]
    code: str
    name: str
    region_code: str
    base_region_code: str
    currency: str
    version: str
    material_multiplier: float
    labor_multiplier: float
    overhead_pct: float
    contingency_pct: float
    is_default: bool = False
    override_count: int = 0
    created_at: datetime | None = None


class CreateEstimateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    region_code: str = Field(default="US-NAT", min_length=2, max_length=32)
    price_book_id: uuid.UUID | None = None
    overhead_pct: float | None = Field(default=None, ge=0.0, le=40.0)
    contingency_pct: float | None = Field(default=None, ge=0.0, le=35.0)
    tax_pct: float = Field(default=0.0, ge=0.0, le=35.0)


class EstimateRecordResponse(BaseModel):
    id: uuid.UUID
    model_id: uuid.UUID
    model_revision: int
    content_hash: str
    price_book_code: str
    region_code: str
    currency: str
    net_area_m2: float
    direct_subtotal: float
    estimated_low: float
    estimated_mid: float
    estimated_high: float
    cost_per_m2: float
    report: dict[str, Any]
    created_at: datetime


class BudgetOptimizeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target_budget: float = Field(gt=0.0)
    region_code: str = Field(default="US-NAT", min_length=2, max_length=32)
    price_book_id: uuid.UUID | None = None


class CreateScheduleRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    start_date: date | None = None
    region_code: str = Field(default="US-NAT", min_length=2, max_length=32)


class ScheduleRecordResponse(BaseModel):
    id: uuid.UUID
    model_id: uuid.UUID
    model_revision: int
    start_date: date
    projected_end_date: date
    total_working_days: int
    total_calendar_days: int
    schedule: dict[str, Any]
    created_at: datetime
