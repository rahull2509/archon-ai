"""Deterministic Critical Path Method (CPM) construction schedule generator.

Task durations are computed directly from BOQ quantities divided by documented
crew productivity rates. Forward and backward passes compute ES, EF, LS, LF,
total float, and exact critical path tasks over a 5-day working calendar.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, timedelta

from archon_cbm import BuildingModel
from archon_construction.schemas import (
    BOQLineItem,
    ConstructionSchedule,
    QTOBreakdown,
    ScheduleTask,
    TradeCode,
)


@dataclass(frozen=True)
class _RawTask:
    task_id: str
    wbs_code: str
    name: str
    trade: TradeCode
    level_id: str | None
    predecessors: tuple[str, ...]
    duration_days: int
    crew_size: int
    quantity_basis: str


def _add_working_days(start: date, working_days_offset: int) -> date:
    """Advance ``start`` by ``working_days_offset`` Mon-Fri working days."""
    cur = start
    while cur.weekday() >= 5:
        cur += timedelta(days=1)
    remaining = working_days_offset
    while remaining > 0:
        cur += timedelta(days=1)
        if cur.weekday() < 5:
            remaining -= 1
    return cur


def _topological_order(tasks: list[_RawTask]) -> list[_RawTask]:
    by_id = {t.task_id: t for t in tasks}
    in_degree = {t.task_id: 0 for t in tasks}
    children: dict[str, list[str]] = {t.task_id: [] for t in tasks}
    for t in tasks:
        for pred in t.predecessors:
            if pred not in by_id:
                raise ValueError(f"Task {t.task_id!r} references unknown predecessor {pred!r}")
            in_degree[t.task_id] += 1
            children[pred].append(t.task_id)

    queue = [t.task_id for t in tasks if in_degree[t.task_id] == 0]
    ordered: list[_RawTask] = []
    while queue:
        tid = queue.pop(0)
        ordered.append(by_id[tid])
        for child in children[tid]:
            in_degree[child] -= 1
            if in_degree[child] == 0:
                queue.append(child)

    if len(ordered) != len(tasks):
        raise ValueError("Cycle detected in construction schedule task dependencies")
    return ordered


def _qty_by_code(lines: list[BOQLineItem], code: str, level_id: str | None = None) -> float:
    return sum(
        ln.gross_quantity
        for ln in lines
        if ln.item_code == code and (level_id is None or ln.level_id == level_id)
    )


def _solve_cpm(
    raw: list[_RawTask],
    *,
    model: BuildingModel,
    project_start: date,
) -> ConstructionSchedule:
    ordered = _topological_order(raw)
    es: dict[str, int] = {}
    ef: dict[str, int] = {}
    for t in ordered:
        start_day = max((ef[p] for p in t.predecessors), default=0)
        es[t.task_id] = start_day
        ef[t.task_id] = start_day + t.duration_days

    project_duration = max(ef.values(), default=1)
    successors: dict[str, list[str]] = {t.task_id: [] for t in ordered}
    for t in ordered:
        for p in t.predecessors:
            successors[p].append(t.task_id)

    ls: dict[str, int] = {}
    lf: dict[str, int] = {}
    for t in reversed(ordered):
        finish_day = min((ls[s] for s in successors[t.task_id]), default=project_duration)
        lf[t.task_id] = finish_day
        ls[t.task_id] = finish_day - t.duration_days

    tasks: list[ScheduleTask] = []
    critical_ids: list[str] = []
    for t in ordered:
        t_float = ls[t.task_id] - es[t.task_id]
        is_crit = t_float == 0
        if is_crit:
            critical_ids.append(t.task_id)
        t_start = _add_working_days(project_start, es[t.task_id])
        t_end = _add_working_days(project_start, max(es[t.task_id], ef[t.task_id] - 1))
        tasks.append(
            ScheduleTask(
                task_id=t.task_id,
                wbs_code=t.wbs_code,
                name=t.name,
                trade=t.trade,
                level_id=t.level_id,
                predecessors=list(t.predecessors),
                duration_days=t.duration_days,
                early_start_day=es[t.task_id],
                early_finish_day=ef[t.task_id],
                late_start_day=ls[t.task_id],
                late_finish_day=lf[t.task_id],
                total_float_days=t_float,
                is_critical=is_crit,
                start_date=t_start,
                end_date=t_end,
                crew_size=t.crew_size,
                quantity_basis=t.quantity_basis,
            )
        )

    end_date = max((t.end_date for t in tasks), default=project_start)
    total_cal_days = max(1, (end_date - project_start).days + 1)
    return ConstructionSchedule(
        model_id=model.model_id,
        model_revision=model.revision,
        start_date=project_start,
        projected_end_date=end_date,
        total_working_days=project_duration,
        total_calendar_days=total_cal_days,
        critical_path_task_ids=critical_ids,
        tasks=tasks,
    )


def generate_construction_schedule(
    model: BuildingModel,
    *,
    qto: QTOBreakdown,
    lines: list[BOQLineItem],
    start_date: date | None = None,
) -> ConstructionSchedule:
    """Build a deterministic WBS task network and solve the exact CPM critical path."""
    project_start = start_date or date(2026, 1, 5)
    while project_start.weekday() >= 5:
        project_start += timedelta(days=1)

    sorted_levels = sorted(model.levels.values(), key=lambda lv: lv.index)
    raw: list[_RawTask] = []

    # 1. Site Prep & Substructure
    site_m2 = max(_qty_by_code(lines, "01-SITE-PREP"), qto.footprint_area_m2, 20.0)
    raw.append(
        _RawTask(
            task_id="T01_SITE_PREP",
            wbs_code="1.1",
            name="Site Clearing, Setting Out & Excavation",
            trade=TradeCode.SITEWORK,
            level_id=sorted_levels[0].id if sorted_levels else None,
            predecessors=(),
            duration_days=max(3, math.ceil(site_m2 / 85.0)),
            crew_size=4,
            quantity_basis=f"{site_m2:.1f} m² @ 85 m²/day",
        )
    )

    footing_m3 = max(_qty_by_code(lines, "03-FOUND-CONC"), 5.0)
    raw.append(
        _RawTask(
            task_id="T02_FOUNDATION",
            wbs_code="2.1",
            name="Reinforced Concrete Strip Footings & Curing",
            trade=TradeCode.SUBSTRUCTURE,
            level_id=sorted_levels[0].id if sorted_levels else None,
            predecessors=("T01_SITE_PREP",),
            duration_days=max(6, math.ceil(footing_m3 / 6.0) + 3),
            crew_size=6,
            quantity_basis=f"{footing_m3:.1f} m³ @ 6 m³/day + 3d cure",
        )
    )

    # 2. Per-level structural slab & masonry/wall erection
    prev_struct_task = "T02_FOUNDATION"
    last_wall_task = "T02_FOUNDATION"
    wall_tasks: list[str] = []

    for idx, lv in enumerate(sorted_levels, start=1):
        slab_m3 = _qty_by_code(lines, "03-SLAB-CONC", lv.id) + _qty_by_code(lines, "03-STRUCT-FRAME", lv.id)
        slab_dur = max(5, math.ceil(max(slab_m3, 4.0) / 8.0) + 2)
        slab_tid = f"T03_L{idx}_SLAB"
        raw.append(
            _RawTask(
                task_id=slab_tid,
                wbs_code=f"3.{idx}.1",
                name=f"{lv.name} — Structural Slab & Frame",
                trade=TradeCode.SUPERSTRUCTURE,
                level_id=lv.id,
                predecessors=(prev_struct_task,),
                duration_days=slab_dur,
                crew_size=6,
                quantity_basis=f"{slab_m3:.1f} m³ concrete @ 8 m³/day + 2d cure",
            )
        )

        wall_m2 = (
            _qty_by_code(lines, "04-WALL-EXT", lv.id)
            + _qty_by_code(lines, "04-WALL-INT", lv.id)
            + _qty_by_code(lines, "04-WALL-PART", lv.id)
        )
        wall_dur = max(4, math.ceil(max(wall_m2, 15.0) / 28.0))
        wall_tid = f"T04_L{idx}_WALLS"
        raw.append(
            _RawTask(
                task_id=wall_tid,
                wbs_code=f"3.{idx}.2",
                name=f"{lv.name} — Exterior & Interior Walls",
                trade=TradeCode.MASONRY_WALLS,
                level_id=lv.id,
                predecessors=(slab_tid,),
                duration_days=wall_dur,
                crew_size=5,
                quantity_basis=f"{wall_m2:.1f} m² walls @ 28 m²/day",
            )
        )
        prev_struct_task = wall_tid
        last_wall_task = wall_tid
        wall_tasks.append(wall_tid)

    # 3. Roofing & Weather-Tight Enclosure
    roof_m2 = max(qto.roof_area_m2, qto.footprint_area_m2, 15.0)
    raw.append(
        _RawTask(
            task_id="T05_ROOFING",
            wbs_code="4.1",
            name="Roof Structure, Insulation & Waterproofing",
            trade=TradeCode.ROOFING,
            level_id=sorted_levels[-1].id if sorted_levels else None,
            predecessors=(last_wall_task,),
            duration_days=max(5, math.ceil(roof_m2 / 24.0)),
            crew_size=5,
            quantity_basis=f"{roof_m2:.1f} m² roof @ 24 m²/day",
        )
    )

    openings_cnt = max(qto.door_count + qto.window_count, 2)
    raw.append(
        _RawTask(
            task_id="T06_OPENINGS",
            wbs_code="4.2",
            name="Windows & Exterior/Interior Door Frames",
            trade=TradeCode.OPENINGS,
            level_id=None,
            predecessors=("T05_ROOFING",),
            duration_days=max(3, math.ceil(openings_cnt / 4.0)),
            crew_size=3,
            quantity_basis=f"{openings_cnt} openings @ 4 units/day",
        )
    )

    # 4. MEP First-Fix Rough-in (parallel track starting once walls are up)
    mep_area = max(qto.net_room_area_m2, 20.0)
    mep_dur = max(5, math.ceil(mep_area / 22.0) + qto.wet_room_count)
    raw.append(
        _RawTask(
            task_id="T07_MEP_ROUGHIN",
            wbs_code="5.1",
            name="MEP Rough-In (Plumbing, Electrical & HVAC)",
            trade=TradeCode.MEP,
            level_id=None,
            predecessors=tuple(wall_tasks) if wall_tasks else ("T02_FOUNDATION",),
            duration_days=mep_dur,
            crew_size=4,
            quantity_basis=f"{mep_area:.1f} m² + {qto.wet_room_count} wet rooms",
        )
    )

    # 5. Interior Finishes (Plaster/Drywall -> Flooring -> Paint -> MEP Second-Fix)
    plaster_m2 = max(_qty_by_code(lines, "09-WALL-PLAST"), 40.0)
    raw.append(
        _RawTask(
            task_id="T08_PLASTER_CEIL",
            wbs_code="6.1",
            name="Wall Plastering, Skim Coat & Ceiling Soffits",
            trade=TradeCode.FINISHES,
            level_id=None,
            predecessors=("T06_OPENINGS", "T07_MEP_ROUGHIN"),
            duration_days=max(5, math.ceil(plaster_m2 / 55.0)),
            crew_size=5,
            quantity_basis=f"{plaster_m2:.1f} m² wall faces @ 55 m²/day",
        )
    )

    floor_m2 = max(qto.net_room_area_m2, 20.0)
    raw.append(
        _RawTask(
            task_id="T09_FLOORING",
            wbs_code="6.2",
            name="Flooring, Wet-Area Tiling & Waterproofing",
            trade=TradeCode.FINISHES,
            level_id=None,
            predecessors=("T08_PLASTER_CEIL",),
            duration_days=max(4, math.ceil(floor_m2 / 26.0)),
            crew_size=4,
            quantity_basis=f"{floor_m2:.1f} m² floors @ 26 m²/day",
        )
    )

    raw.append(
        _RawTask(
            task_id="T10_PAINT_TRIM",
            wbs_code="6.3",
            name="Final Painting, Trim & Door Hardware",
            trade=TradeCode.FINISHES,
            level_id=None,
            predecessors=("T09_FLOORING",),
            duration_days=max(4, math.ceil(plaster_m2 / 85.0)),
            crew_size=4,
            quantity_basis=f"{plaster_m2:.1f} m² paint @ 85 m²/day",
        )
    )

    raw.append(
        _RawTask(
            task_id="T11_MEP_COMMISSION",
            wbs_code="7.1",
            name="Sanitary Fixtures, Lighting Trim & MEP Commissioning",
            trade=TradeCode.MEP,
            level_id=None,
            predecessors=("T09_FLOORING",),
            duration_days=max(3, 2 + qto.wet_room_count),
            crew_size=3,
            quantity_basis=f"{qto.wet_room_count} wet rooms + electrical testing",
        )
    )

    raw.append(
        _RawTask(
            task_id="T12_HANDOVER",
            wbs_code="8.1",
            name="Snagging, Final Inspection & Handover",
            trade=TradeCode.GENERAL,
            level_id=None,
            predecessors=("T10_PAINT_TRIM", "T11_MEP_COMMISSION"),
            duration_days=3,
            crew_size=2,
            quantity_basis="QA punchlist & owner handover",
        )
    )

    return _solve_cpm(raw, model=model, project_start=project_start)
