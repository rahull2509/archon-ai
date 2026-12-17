"""Deterministic cost estimation, CSV BOQ export, and budget optimization engine."""

from __future__ import annotations

import csv
import io

from archon_cbm import BuildingModel, content_hash
from archon_cbm.entities import RoofKind, RoomFunction, WallKind
from archon_construction.catalog import get_builtin_price_book
from archon_construction.qto import compute_qto_and_boq
from archon_construction.schemas import (
    BOQLineItem,
    BudgetOptimizationReport,
    BudgetOption,
    CostEstimateReport,
    LevelSubtotal,
    RegionalPriceBook,
    TradeCode,
    TradeSubtotal,
)
from archon_geometry import DerivedModel, derive


def estimate_construction_cost(
    model: BuildingModel,
    *,
    price_book: RegionalPriceBook | None = None,
    region_code: str = "US-NAT",
    overhead_pct: float | None = None,
    contingency_pct: float | None = None,
    tax_pct: float = 0.0,
    derived: DerivedModel | None = None,
) -> CostEstimateReport:
    """Compute a complete, auditable BOQ & construction cost estimate for a CBM model."""
    pb = price_book or get_builtin_price_book(region_code)
    dm = derived or derive(model)
    qto, lines = compute_qto_and_boq(model, pb, derived=dm)

    direct_mat = round(sum(line.material_cost for line in lines), 2)
    direct_lab = round(sum(line.labor_cost for line in lines), 2)
    direct_sub = round(direct_mat + direct_lab, 2)

    ovh_pct = pb.default_overhead_pct if overhead_pct is None else overhead_pct
    cont_pct = pb.default_contingency_pct if contingency_pct is None else contingency_pct

    overhead_amt = round(direct_sub * (ovh_pct / 100.0), 2)
    contingency_amt = round((direct_sub + overhead_amt) * (cont_pct / 100.0), 2)
    pre_tax = round(direct_sub + overhead_amt + contingency_amt, 2)
    tax_amt = round(pre_tax * (tax_pct / 100.0), 2)
    mid = round(pre_tax + tax_amt, 2)

    # Low (-10%) and High (+15%) deterministic Class-3 parametric estimate band
    low = round(mid * 0.90, 2)
    high = round(mid * 1.15, 2)

    area_basis = qto.net_room_area_m2 if qto.net_room_area_m2 > 0.0 else qto.gross_floor_area_m2
    cost_per_m2 = round(mid / area_basis, 2) if area_basis > 0.0 else 0.0
    total_carbon = round(sum(line.embodied_carbon_kg for line in lines), 2)

    # Trade subtotals
    trade_map: dict[TradeCode, list[BOQLineItem]] = {}
    for line in lines:
        trade_map.setdefault(line.trade, []).append(line)
    trade_breakdown = [
        TradeSubtotal(
            trade=trade,
            material_cost=round(sum(x.material_cost for x in items), 2),
            labor_cost=round(sum(x.labor_cost for x in items), 2),
            total_cost=round(sum(x.total_cost for x in items), 2),
            share_pct=round((sum(x.total_cost for x in items) / direct_sub) * 100.0, 2)
            if direct_sub > 0.0
            else 0.0,
        )
        for trade, items in sorted(
            trade_map.items(),
            key=lambda kv: sum(x.total_cost for x in kv[1]),
            reverse=True,
        )
    ]

    # Level subtotals
    level_breakdown: list[LevelSubtotal] = []
    for lv in sorted(model.levels.values(), key=lambda item: item.index):
        dl = dm.levels.get(lv.id)
        lv_area = round(sum(r.area_m2 for r in dl.rooms.values()), 2) if dl else 0.0
        lv_cost = round(sum(x.total_cost for x in lines if x.level_id == lv.id), 2)
        level_breakdown.append(
            LevelSubtotal(level_id=lv.id, level_name=lv.name, net_area_m2=lv_area, direct_cost=lv_cost)
        )

    assumptions = [
        *qto.assumptions,
        f"Price book: {pb.name} ({pb.code} v{pb.version}, currency {pb.currency}).",
        f"Overhead {ovh_pct:.1f}%, contingency {cont_pct:.1f}%, tax {tax_pct:.1f}%; "
        "Class-3 estimate range -10% / +15%.",
    ]

    return CostEstimateReport(
        model_id=model.model_id,
        model_revision=model.revision,
        content_hash=content_hash(model),
        price_book_code=pb.code,
        price_book_name=pb.name,
        region_code=pb.region_code,
        currency=pb.currency,
        qto=qto,
        lines=lines,
        trade_breakdown=trade_breakdown,
        level_breakdown=level_breakdown,
        direct_material_cost=direct_mat,
        direct_labor_cost=direct_lab,
        direct_subtotal=direct_sub,
        overhead_pct=ovh_pct,
        overhead_amount=overhead_amt,
        contingency_pct=cont_pct,
        contingency_amount=contingency_amt,
        tax_pct=tax_pct,
        tax_amount=tax_amt,
        estimated_low=low,
        estimated_mid=mid,
        estimated_high=high,
        cost_per_m2=cost_per_m2,
        total_embodied_carbon_kg=total_carbon,
        assumptions=assumptions,
    )


def export_boq_csv(report: CostEstimateReport) -> str:
    """Serialize a CostEstimateReport's Bill of Quantities to RFC-4180 CSV."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "Line",
            "Item Code",
            "Trade",
            "Description",
            "Unit",
            "Net Qty",
            "Waste %",
            "Gross Qty",
            f"Material Rate ({report.currency})",
            f"Labor Rate ({report.currency})",
            f"Unit Rate ({report.currency})",
            f"Material Cost ({report.currency})",
            f"Labor Cost ({report.currency})",
            f"Total Cost ({report.currency})",
            "Embodied Carbon (kgCO2e)",
            "Level ID",
            "Formula / Basis",
        ]
    )
    for line in report.lines:
        writer.writerow(
            [
                line.line_no,
                line.item_code,
                line.trade.value,
                line.description,
                line.unit.value,
                f"{line.net_quantity:.3f}",
                f"{line.waste_factor_pct:.1f}",
                f"{line.gross_quantity:.3f}",
                f"{line.material_rate:.2f}",
                f"{line.labor_rate:.2f}",
                f"{line.unit_rate:.2f}",
                f"{line.material_cost:.2f}",
                f"{line.labor_cost:.2f}",
                f"{line.total_cost:.2f}",
                f"{line.embodied_carbon_kg:.2f}",
                line.level_id or "",
                line.formula_note,
            ]
        )
    writer.writerow([])
    writer.writerow(
        ["", "", "", "Direct Subtotal", "", "", "", "", "", "", "", "", "", f"{report.direct_subtotal:.2f}"]
    )
    writer.writerow(
        [
            "",
            "",
            "",
            f"Overhead ({report.overhead_pct:.1f}%)",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            f"{report.overhead_amount:.2f}",
        ]
    )
    writer.writerow(
        [
            "",
            "",
            "",
            f"Contingency ({report.contingency_pct:.1f}%)",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            f"{report.contingency_amount:.2f}",
        ]
    )
    writer.writerow(
        [
            "",
            "",
            "",
            f"Estimated Mid Total ({report.currency})",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            f"{report.estimated_mid:.2f}",
        ]
    )
    return buf.getvalue()


def _collect_envelope_ve_options(
    model: BuildingModel,
    estimate: CostEstimateReport,
    pb: RegionalPriceBook,
    multiplier: float,
) -> list[BudgetOption]:
    current = estimate.estimated_mid
    options: list[BudgetOption] = []

    int_masonry_ids = [
        w.id for w in model.walls.values() if w.kind is WallKind.INTERIOR and not w.is_load_bearing
    ]
    int_lines = [ln for ln in estimate.lines if ln.item_code == "04-WALL-INT"]
    if int_masonry_ids and int_lines and "04-WALL-PART" in pb.items and "04-WALL-INT" in pb.items:
        int_rate = pb.items["04-WALL-INT"].unit_rate
        part_rate = pb.items["04-WALL-PART"].unit_rate
        if int_rate > part_rate:
            qty = sum(ln.gross_quantity for ln in int_lines)
            savings = round(qty * (int_rate - part_rate) * multiplier, 2)
            if savings > 0:
                options.append(
                    BudgetOption(
                        option_id="ve_lightweight_partitions",
                        category="Walls & Partitions",
                        title="Switch non-load-bearing interior walls to gypsum partitions",
                        description=(
                            f"Replace {qty:.1f} m² of interior masonry walls with acoustic metal-stud "
                            "gypsum partitions to cut material and framing labor costs."
                        ),
                        estimated_savings=savings,
                        savings_pct=round((savings / current) * 100.0, 2) if current > 0 else 0.0,
                        trade_off=(
                            "Lower thermal mass and wall-hung load capacity; "
                            "requires stud blocking for heavy cabinetry."
                        ),
                        affected_entity_ids=sorted(int_masonry_ids),
                    )
                )

    win_lines = [ln for ln in estimate.lines if ln.item_code in ("08-WIN-OPER", "08-WIN-FIXED")]
    ext_gross = estimate.qto.exterior_wall_gross_area_m2
    wwr = (estimate.qto.window_area_m2 / ext_gross) if ext_gross > 0 else 0.0
    if win_lines and (wwr > 0.22 or len(model.windows) >= 4):
        oper_total = sum(ln.total_cost for ln in estimate.lines if ln.item_code == "08-WIN-OPER")
        if oper_total > 0:
            savings = round(oper_total * 0.14 * multiplier, 2)
            options.append(
                BudgetOption(
                    option_id="ve_glazing_mix",
                    category="Fenestration",
                    title="Optimize operable-to-fixed glazing mix",
                    description=(
                        f"Current WWR is {wwr * 100:.1f}%. Retain operable casements for cross-ventilation "
                        "while converting secondary picture bays to lower-cost fixed insulated units."
                    ),
                    estimated_savings=savings,
                    savings_pct=round((savings / current) * 100.0, 2) if current > 0 else 0.0,
                    trade_off=("Slightly reduces operable ventilation area; verify room ventilation ratios."),
                    affected_entity_ids=sorted(model.windows.keys()),
                )
            )

    pitched_roofs = [r for r in model.roofs.values() if r.kind is not RoofKind.FLAT]
    pitch_lines = [ln for ln in estimate.lines if ln.item_code == "07-ROOF-PITCH"]
    if pitched_roofs and pitch_lines and "07-ROOF-FLAT" in pb.items and "07-ROOF-PITCH" in pb.items:
        delta_rate = pb.items["07-ROOF-PITCH"].unit_rate - pb.items["07-ROOF-FLAT"].unit_rate
        if delta_rate > 0:
            qty = sum(ln.gross_quantity for ln in pitch_lines)
            savings = round(qty * delta_rate * 0.85 * multiplier, 2)
            if savings > 0:
                options.append(
                    BudgetOption(
                        option_id="ve_roof_geometry",
                        category="Roofing",
                        title="Simplify pitched roof to insulated flat roof deck",
                        description=(
                            f"Replacing pitched truss framing across {qty:.1f} m² with an insulated "
                            "flat roof reduces framing labor and roof surface area."
                        ),
                        estimated_savings=savings,
                        savings_pct=round((savings / current) * 100.0, 2) if current > 0 else 0.0,
                        trade_off=("Changes silhouette and requires positive drainage/scupper detailing."),
                        affected_entity_ids=sorted(r.id for r in pitched_roofs),
                    )
                )
    return options


def _collect_interior_ve_options(
    model: BuildingModel,
    dm: DerivedModel,
    estimate: CostEstimateReport,
    multiplier: float,
) -> list[BudgetOption]:
    current = estimate.estimated_mid
    options: list[BudgetOption] = []

    std_floor_lines = [ln for ln in estimate.lines if ln.item_code == "09-FLOOR-STD"]
    if std_floor_lines:
        floor_total = sum(ln.total_cost for ln in std_floor_lines)
        savings = round(floor_total * 0.28 * multiplier, 2)
        if savings > 0:
            options.append(
                BudgetOption(
                    option_id="ve_floor_finishes",
                    category="Interior Finishes",
                    title="Specify mid-grade architectural laminate / vitrified tile flooring",
                    description=(
                        f"Value-engineering floor finishes across {estimate.qto.net_room_area_m2:.1f} m² "
                        "saves ~28% on flooring supply and installation."
                    ),
                    estimated_savings=savings,
                    savings_pct=round((savings / current) * 100.0, 2) if current > 0 else 0.0,
                    trade_off="Shorter refinishing lifespan compared to solid/engineered hardwood.",
                    affected_entity_ids=sorted(rid for ln in std_floor_lines for rid in ln.source_entity_ids),
                )
            )

    circ_ids = [
        r.id for r in model.rooms.values() if r.function in (RoomFunction.CIRCULATION, RoomFunction.LOBBY)
    ]
    circ_area = sum(
        dm.levels[model.rooms[rid].level_id].rooms[rid].area_m2
        for rid in circ_ids
        if model.rooms[rid].level_id in dm.levels and rid in dm.levels[model.rooms[rid].level_id].rooms
    )
    if estimate.qto.net_room_area_m2 > 0 and circ_area / estimate.qto.net_room_area_m2 > 0.14:
        reducible_m2 = circ_area * 0.25
        savings = round(reducible_m2 * estimate.cost_per_m2, 2)
        if savings > 0:
            pct = (circ_area / estimate.qto.net_room_area_m2) * 100.0
            options.append(
                BudgetOption(
                    option_id="ve_circulation_compaction",
                    category="Spatial Efficiency",
                    title="Compact circulation / hallway area by 25%",
                    description=(
                        f"Circulation is {pct:.1f}% of area ({circ_area:.1f} m²). "
                        f"Trimming ~{reducible_m2:.1f} m² directly reduces shell & finish cost."
                    ),
                    estimated_savings=savings,
                    savings_pct=round((savings / current) * 100.0, 2) if current > 0 else 0.0,
                    trade_off="Requires re-optimizing room adjacencies in 2D/AI Studio.",
                    affected_entity_ids=sorted(circ_ids),
                )
            )

    tall_levels = [lv for lv in model.levels.values() if lv.default_wall_height_mm > 3000]
    if tall_levels:
        wall_total = sum(
            ln.total_cost
            for ln in estimate.lines
            if ln.item_code in ("04-WALL-EXT", "04-WALL-INT", "04-WALL-PART", "09-WALL-PLAST")
        )
        avg_h = sum(lv.default_wall_height_mm for lv in tall_levels) / len(tall_levels)
        reduction_ratio = min(0.18, max(0.04, (avg_h - 2900.0) / avg_h))
        savings = round(wall_total * reduction_ratio * multiplier, 2)
        if savings > 0:
            options.append(
                BudgetOption(
                    option_id="ve_ceiling_height",
                    category="Envelope Geometry",
                    title="Standardize floor-to-ceiling height to 2,900 mm",
                    description=(
                        f"Reducing level height from {avg_h:.0f} mm to 2,900 mm lowers masonry, "
                        "plaster/paint, and vertical MEP riser quantities."
                    ),
                    estimated_savings=savings,
                    savings_pct=round((savings / current) * 100.0, 2) if current > 0 else 0.0,
                    trade_off="Reduces vertical room volume and daylight penetration depth slightly.",
                    affected_entity_ids=sorted(lv.id for lv in tall_levels),
                )
            )
    return options


def optimize_budget(
    model: BuildingModel,
    *,
    target_budget: float,
    price_book: RegionalPriceBook | None = None,
    region_code: str = "US-NAT",
    derived: DerivedModel | None = None,
) -> BudgetOptimizationReport:
    """Identify deterministic, model-grounded value engineering options toward a target budget."""
    pb = price_book or get_builtin_price_book(region_code)
    dm = derived or derive(model)
    estimate = estimate_construction_cost(model, price_book=pb, derived=dm)
    current = estimate.estimated_mid
    gap = round(current - target_budget, 2)
    multiplier = (1.0 + estimate.overhead_pct / 100.0) * (1.0 + estimate.contingency_pct / 100.0)

    options = [
        *_collect_envelope_ve_options(model, estimate, pb, multiplier),
        *_collect_interior_ve_options(model, dm, estimate, multiplier),
    ]
    options.sort(key=lambda o: o.estimated_savings, reverse=True)
    total_savings = round(sum(o.estimated_savings for o in options), 2)
    projected = round(max(0.0, current - total_savings), 2)

    return BudgetOptimizationReport(
        currency=pb.currency,
        current_mid_cost=current,
        target_budget=round(target_budget, 2),
        budget_gap=gap,
        total_identified_savings=total_savings,
        projected_optimized_cost=projected,
        target_achievable=projected <= target_budget,
        options=options,
    )
