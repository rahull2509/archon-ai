"""Typed schemas for ARCHON AI Construction Engine (Phase 7).

All monetary figures are rounded deterministically to 2 decimal places in the
active price book currency. All estimates carry ``advisory_only=True`` and
explicit ``assumptions`` so preliminary quantities/costs are never mistaken for
binding contractor bids or structural engineering sign-offs.
"""

from __future__ import annotations

from datetime import date
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class TradeCode(StrEnum):
    SITEWORK = "sitework"
    SUBSTRUCTURE = "substructure"
    SUPERSTRUCTURE = "superstructure"
    MASONRY_WALLS = "masonry_walls"
    ROOFING = "roofing"
    OPENINGS = "openings"
    FINISHES = "finishes"
    MEP = "mep"
    GENERAL = "general"


class PriceUnit(StrEnum):
    M2 = "m2"
    M3 = "m3"
    M = "m"
    KG = "kg"
    EA = "ea"
    POINT = "point"
    LS = "ls"


class MaterialSpec(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    code: str = Field(min_length=2, max_length=40)
    name: str = Field(min_length=2, max_length=120)
    category: str = Field(min_length=2, max_length=40)
    trade: TradeCode
    unit: PriceUnit
    density_kg_m3: float | None = Field(default=None, ge=0.0)
    thermal_conductivity_w_mk: float | None = Field(default=None, ge=0.0)
    embodied_carbon_kg_per_unit: float = Field(default=0.0, ge=0.0)
    default_waste_factor_pct: float = Field(default=5.0, ge=0.0, le=50.0)
    base_material_rate_usd: float = Field(ge=0.0)
    base_labor_rate_usd: float = Field(ge=0.0)
    notes: str = ""


class PriceItem(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    item_code: str = Field(min_length=2, max_length=40)
    trade: TradeCode
    description: str = Field(min_length=2, max_length=200)
    unit: PriceUnit
    material_rate: float = Field(ge=0.0)
    labor_rate: float = Field(ge=0.0)
    waste_factor_pct: float = Field(default=5.0, ge=0.0, le=50.0)
    embodied_carbon_kg_per_unit: float = Field(default=0.0, ge=0.0)

    @property
    def unit_rate(self) -> float:
        return round(self.material_rate + self.labor_rate, 2)


class RegionalPriceBook(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    code: str = Field(min_length=2, max_length=40)
    name: str = Field(min_length=2, max_length=160)
    region_code: str = Field(min_length=2, max_length=32)
    currency: str = Field(min_length=3, max_length=3)
    version: str = Field(default="2026.1", max_length=32)
    source: Literal["builtin", "organization"] = "builtin"
    fx_per_usd: float = Field(default=1.0, gt=0.0)
    material_multiplier: float = Field(default=1.0, gt=0.0)
    labor_multiplier: float = Field(default=1.0, gt=0.0)
    default_overhead_pct: float = Field(default=10.0, ge=0.0, le=40.0)
    default_contingency_pct: float = Field(default=8.0, ge=0.0, le=35.0)
    items: dict[str, PriceItem] = Field(default_factory=dict)


class BOQLineItem(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    line_no: int = Field(ge=1)
    item_code: str
    trade: TradeCode
    description: str
    unit: PriceUnit
    net_quantity: float = Field(ge=0.0)
    waste_factor_pct: float = Field(ge=0.0)
    gross_quantity: float = Field(ge=0.0)
    material_rate: float = Field(ge=0.0)
    labor_rate: float = Field(ge=0.0)
    unit_rate: float = Field(ge=0.0)
    material_cost: float = Field(ge=0.0)
    labor_cost: float = Field(ge=0.0)
    total_cost: float = Field(ge=0.0)
    embodied_carbon_kg: float = Field(default=0.0, ge=0.0)
    level_id: str | None = None
    source_entity_ids: list[str] = Field(default_factory=list)
    formula_note: str = ""


class QTOBreakdown(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    level_count: int = Field(ge=0)
    gross_floor_area_m2: float = Field(ge=0.0)
    net_room_area_m2: float = Field(ge=0.0)
    footprint_area_m2: float = Field(ge=0.0)
    footprint_perimeter_m: float = Field(ge=0.0)
    exterior_wall_gross_area_m2: float = Field(ge=0.0)
    exterior_wall_net_area_m2: float = Field(ge=0.0)
    exterior_wall_volume_m3: float = Field(ge=0.0)
    interior_wall_net_area_m2: float = Field(ge=0.0)
    interior_wall_volume_m3: float = Field(ge=0.0)
    total_wall_length_m: float = Field(ge=0.0)
    slab_area_m2: float = Field(ge=0.0)
    slab_volume_m3: float = Field(ge=0.0)
    roof_area_m2: float = Field(ge=0.0)
    structural_concrete_m3: float = Field(ge=0.0)
    door_count: int = Field(ge=0)
    door_area_m2: float = Field(ge=0.0)
    window_count: int = Field(ge=0)
    window_area_m2: float = Field(ge=0.0)
    staircase_count: int = Field(ge=0)
    wet_room_count: int = Field(ge=0)
    assumptions: list[str] = Field(default_factory=list)


class TradeSubtotal(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    trade: TradeCode
    material_cost: float = Field(ge=0.0)
    labor_cost: float = Field(ge=0.0)
    total_cost: float = Field(ge=0.0)
    share_pct: float = Field(ge=0.0, le=100.0)


class LevelSubtotal(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    level_id: str
    level_name: str
    net_area_m2: float = Field(ge=0.0)
    direct_cost: float = Field(ge=0.0)


class CostEstimateReport(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    advisory_only: Literal[True] = True
    disclaimer: str = (
        "Preliminary parametric quantity takeoff and cost estimate derived from the Canonical "
        "Building Model. Verify with local licensed quantity surveyors and contractor bids."
    )
    model_id: str
    model_revision: int
    content_hash: str
    price_book_code: str
    price_book_name: str
    region_code: str
    currency: str
    qto: QTOBreakdown
    lines: list[BOQLineItem]
    trade_breakdown: list[TradeSubtotal]
    level_breakdown: list[LevelSubtotal]
    direct_material_cost: float = Field(ge=0.0)
    direct_labor_cost: float = Field(ge=0.0)
    direct_subtotal: float = Field(ge=0.0)
    overhead_pct: float = Field(ge=0.0)
    overhead_amount: float = Field(ge=0.0)
    contingency_pct: float = Field(ge=0.0)
    contingency_amount: float = Field(ge=0.0)
    tax_pct: float = Field(default=0.0, ge=0.0)
    tax_amount: float = Field(default=0.0, ge=0.0)
    estimated_low: float = Field(ge=0.0)
    estimated_mid: float = Field(ge=0.0)
    estimated_high: float = Field(ge=0.0)
    cost_per_m2: float = Field(ge=0.0)
    total_embodied_carbon_kg: float = Field(ge=0.0)
    assumptions: list[str] = Field(default_factory=list)


class BudgetOption(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    option_id: str
    category: str
    title: str
    description: str
    estimated_savings: float = Field(ge=0.0)
    savings_pct: float = Field(ge=0.0)
    trade_off: str
    affected_entity_ids: list[str] = Field(default_factory=list)


class BudgetOptimizationReport(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    advisory_only: Literal[True] = True
    currency: str
    current_mid_cost: float = Field(ge=0.0)
    target_budget: float = Field(gt=0.0)
    budget_gap: float
    total_identified_savings: float = Field(ge=0.0)
    projected_optimized_cost: float = Field(ge=0.0)
    target_achievable: bool
    options: list[BudgetOption]


class ScheduleTask(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    task_id: str
    wbs_code: str
    name: str
    trade: TradeCode
    level_id: str | None = None
    predecessors: list[str] = Field(default_factory=list)
    duration_days: int = Field(ge=1)
    early_start_day: int = Field(ge=0)
    early_finish_day: int = Field(ge=1)
    late_start_day: int = Field(ge=0)
    late_finish_day: int = Field(ge=1)
    total_float_days: int = Field(ge=0)
    is_critical: bool
    start_date: date
    end_date: date
    crew_size: int = Field(ge=1)
    quantity_basis: str = ""


class ConstructionSchedule(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    advisory_only: Literal[True] = True
    disclaimer: str = (
        "Preliminary Critical Path Method (CPM) construction schedule derived from BOQ quantities "
        "and standard crew productivities (5-day week). Validate against site logistics and permits."
    )
    model_id: str
    model_revision: int
    start_date: date
    projected_end_date: date
    total_working_days: int = Field(ge=1)
    total_calendar_days: int = Field(ge=1)
    critical_path_task_ids: list[str]
    tasks: list[ScheduleTask]
