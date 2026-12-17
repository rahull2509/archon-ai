"""Phase 6 Advanced Intelligence: What-If Simulation, Local-Search Optimization, Memory & Plan Extraction."""

from __future__ import annotations

import math
import re
import xml.etree.ElementTree as ET
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from archon_ai.analysis import (
    FullPerformanceReport,
    analyze_daylight,
    run_full_performance_analysis,
)
from archon_ai.safety import MANDATED_ADVISORY_NOTICE
from archon_ai.schemas import (
    CandidateProposal,
    DesignBrief,
    LayoutCandidateMetrics,
    RoomRequirement,
    SolvedRoomBox,
)
from archon_ai.solver import GRID_MM, STRATEGIES, boxes_to_cbm_candidate
from archon_cbm import BuildingModel, EntityKind, make_changeset, new_id
from archon_cbm.entities import RoomFunction, WallKind, Window, WindowKind
from archon_geometry import analyze_plot, derive, validate_geometry


class WhatIfScenario(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(default="Custom What-If Scenario", min_length=2, max_length=120)
    glazing_scale_pct: float = Field(default=0.0, ge=-50.0, le=100.0)
    exterior_wall_thickness_delta_mm: int = Field(default=0, ge=-50, le=200)
    ceiling_height_mm: int | None = Field(default=None, ge=2400, le=5000)
    true_north_deg: float | None = Field(default=None, ge=0.0, lt=360.0)
    upgrade_windows_to_casement: bool = False


class WhatIfMetricDeltas(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    delta_performance_score: float
    delta_daylight_factor_pct: float
    delta_cross_vent_ratio: float
    delta_eui_kwh_m2_yr: float
    delta_advisory_fails: int
    delta_estimated_cost_usd: float


class WhatIfSimulationResult(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    scenario_name: str
    geometry_valid: bool
    advisory_notice: str = MANDATED_ADVISORY_NOTICE
    before: FullPerformanceReport
    after: FullPerformanceReport
    deltas: WhatIfMetricDeltas
    summary: str
    changeset: dict[str, Any]


def _estimate_model_cost_usd(model: BuildingModel) -> float:
    d = derive(model)
    net_m2 = sum(rt.area_m2 for dl in d.levels.values() for rt in dl.rooms.values())
    wall_vol = 0.0
    for w in model.walls.values():
        ja = model.wall_joints[w.start_joint_id].position
        jb = model.wall_joints[w.end_joint_id].position
        lv = model.levels[w.level_id]
        length_m = math.hypot(jb.x - ja.x, jb.y - ja.y) / 1000.0
        h_m = (w.height_mm or lv.default_wall_height_mm) / 1000.0
        wall_vol += length_m * h_m * (w.thickness_mm / 1000.0)
    return round(
        net_m2 * 1350.0 + wall_vol * 280.0 + len(model.doors) * 650.0 + len(model.windows) * 520.0, 2
    )


def _wall_span_mm(model: BuildingModel, wall_id: str) -> int:
    w = model.walls[wall_id]
    ja = model.wall_joints[w.start_joint_id].position
    jb = model.wall_joints[w.end_joint_id].position
    return round(math.hypot(jb.x - ja.x, jb.y - ja.y))


def simulate_what_if(model: BuildingModel, scenario: WhatIfScenario) -> WhatIfSimulationResult:
    """Non-destructively simulate architectural parameter changes and compute exact before/after deltas."""
    before_report = run_full_performance_analysis(model)
    before_cost = _estimate_model_cost_usd(model)

    data = model.model_dump(mode="json")

    if scenario.true_north_deg is not None:
        data["site"]["true_north_deg"] = scenario.true_north_deg

    if scenario.ceiling_height_mm is not None:
        for lv in data["levels"].values():
            lv["default_wall_height_mm"] = scenario.ceiling_height_mm
            lv["height_mm"] = max(scenario.ceiling_height_mm + 200, lv["height_mm"])

    if scenario.exterior_wall_thickness_delta_mm != 0:
        for w in data["walls"].values():
            if w["kind"] == WallKind.EXTERIOR.value:
                w["thickness_mm"] = max(
                    120, min(600, int(w["thickness_mm"]) + scenario.exterior_wall_thickness_delta_mm)
                )

    if scenario.glazing_scale_pct != 0.0 or scenario.upgrade_windows_to_casement:
        factor = 1.0 + (scenario.glazing_scale_pct / 100.0)
        for win in data["windows"].values():
            if scenario.upgrade_windows_to_casement:
                win["kind"] = WindowKind.CASEMENT.value
            if scenario.glazing_scale_pct != 0.0:
                span = _wall_span_mm(model, win["wall_id"])
                center = int(win["center_offset_mm"])
                max_half = max(250, min(center - 250, span - center - 250))
                new_w = max(500, min(max_half * 2, round((int(win["width_mm"]) * factor) / 50.0) * 50))
                win["width_mm"] = int(new_w)

    candidate = BuildingModel.model_validate(data)
    geom_report = validate_geometry(candidate)
    after_report = run_full_performance_analysis(candidate)
    after_cost = _estimate_model_cost_usd(candidate)

    deltas = WhatIfMetricDeltas(
        delta_performance_score=round(
            after_report.overall_performance_score - before_report.overall_performance_score, 1
        ),
        delta_daylight_factor_pct=round(
            after_report.daylight.average_daylight_factor_pct
            - before_report.daylight.average_daylight_factor_pct,
            2,
        ),
        delta_cross_vent_ratio=round(
            after_report.ventilation.cross_ventilated_ratio
            - before_report.ventilation.cross_ventilated_ratio,
            3,
        ),
        delta_eui_kwh_m2_yr=round(
            after_report.energy.estimated_eui_kwh_m2_yr - before_report.energy.estimated_eui_kwh_m2_yr, 1
        ),
        delta_advisory_fails=(
            after_report.advisory_compliance.fail_count - before_report.advisory_compliance.fail_count
        ),
        delta_estimated_cost_usd=round(after_cost - before_cost, 2),
    )

    cs = make_changeset(
        model,
        candidate,
        changeset_id=f"whatif-{abs(hash(scenario.name)) % 100_000}",
        summary=f"What-If: {scenario.name}",
        command_type="ai.what_if",
    )

    summary = (
        f"Scenario '{scenario.name}': performance score {before_report.overall_performance_score:.1f} -> "
        f"{after_report.overall_performance_score:.1f} ({deltas.delta_performance_score:+.1f}), "
        f"daylight DF {deltas.delta_daylight_factor_pct:+.2f}%, "
        f"EUI {deltas.delta_eui_kwh_m2_yr:+.1f} kWh/m²·yr, "
        f"est. cost {deltas.delta_estimated_cost_usd:+,.0f} USD."
    )
    return WhatIfSimulationResult(
        scenario_name=scenario.name,
        geometry_valid=geom_report.ok,
        before=before_report,
        after=after_report,
        deltas=deltas,
        summary=summary,
        changeset=cs.model_dump(mode="json"),
    )


def optimize_model_performance(model: BuildingModel, *, level_id: str) -> CandidateProposal:
    """Deterministic local-search optimizer upgrading glazing, operable airflow, and egress widths."""
    before = run_full_performance_analysis(model)
    data = model.model_dump(mode="json")
    improvements: list[str] = []

    # 1. Upgrade fixed windows on active level to operable casement & widen undersized windows where safe
    walls_with_opening: set[str] = {d["wall_id"] for d in data["doors"].values()} | {
        w["wall_id"] for w in data["windows"].values()
    }
    for win in data["windows"].values():
        w = model.walls.get(win["wall_id"])
        if w is None or w.level_id != level_id:
            continue
        if win["kind"] == WindowKind.FIXED.value:
            win["kind"] = WindowKind.CASEMENT.value
            improvements.append(f"converted fixed window {win['id']} to operable casement")
        span = _wall_span_mm(model, w.id)
        center = int(win["center_offset_mm"])
        max_half = min(center - 250, span - center - 250)
        target_w = min(1800, max_half * 2)
        if target_w > int(win["width_mm"]) + 100 and int(win["width_mm"]) < 1500:
            win["width_mm"] = int((target_w // 50) * 50)
            improvements.append(f"widened window {win['id']} to {win['width_mm']} mm")

    # 2. Add operable casement windows on bare exterior walls >= 1800 mm when daylight is below target
    dl_before = analyze_daylight(model)
    needs_light = dl_before.overall_window_to_floor_ratio < 0.12 or any(
        r.rating != "good" for r in dl_before.rooms
    )
    if needs_light:
        for w in model.walls.values():
            if w.level_id != level_id or w.kind is not WallKind.EXTERIOR or w.id in walls_with_opening:
                continue
            span = _wall_span_mm(model, w.id)
            if span < 1800:
                continue
            win_w = min(1500, ((span - 700) // 100) * 100)
            if win_w < 900:
                continue
            wid = new_id(EntityKind.WINDOW)
            data["windows"][wid] = Window(
                id=wid,
                wall_id=w.id,
                center_offset_mm=span // 2,
                width_mm=win_w,
                height_mm=1300,
                sill_height_mm=850,
                kind=WindowKind.CASEMENT,
            ).model_dump(mode="json")
            walls_with_opening.add(w.id)
            improvements.append(f"added {win_w} mm casement window on exterior wall {w.id}")

    # 3. Widen narrow doors (< 800 mm) up to 900 mm where host wall permits
    for door in data["doors"].values():
        w = model.walls.get(door["wall_id"])
        if w is None or w.level_id != level_id or int(door["width_mm"]) >= 800:
            continue
        span = _wall_span_mm(model, w.id)
        center = int(door["center_offset_mm"])
        max_w = min(900, min(center - 200, span - center - 200) * 2)
        if max_w >= 800:
            door["width_mm"] = int(max_w)
            improvements.append(f"widened door {door['id']} to {door['width_mm']} mm")

    candidate = BuildingModel.model_validate(data)
    geom = validate_geometry(candidate)
    after = run_full_performance_analysis(candidate)
    cs = make_changeset(
        model,
        candidate,
        changeset_id=f"opt-{level_id[-8:]}",
        summary="Performance Optimization (Daylight, Ventilation & Egress)",
        command_type="ai.optimize_performance",
    )

    metrics = LayoutCandidateMetrics(
        geometry_valid=geom.ok,
        error_count=len(geom.errors),
        warning_count=len(geom.warnings),
        room_count=len(candidate.rooms),
        total_net_area_m2=after.energy.total_conditioned_area_m2,
        footprint_area_m2=max(after.energy.total_conditioned_area_m2, 1.0),
        compactness_ratio=1.0,
        area_accuracy_score=1.0,
        adjacency_satisfaction=1.0,
        daylight_access_ratio=min(1.0, after.daylight.average_daylight_factor_pct / 2.5),
        window_to_floor_ratio=after.daylight.overall_window_to_floor_ratio,
        estimated_cost_usd=_estimate_model_cost_usd(candidate),
        overall_score=after.overall_performance_score,
    )
    delta_score = round(after.overall_performance_score - before.overall_performance_score, 1)
    rationale = (
        f"Performance score {before.overall_performance_score:.1f} -> {after.overall_performance_score:.1f} "
        f"({delta_score:+.1f}): "
        + (
            "; ".join(improvements[:5])
            if improvements
            else "current envelope openings already meet target thresholds."
        )
    )
    return CandidateProposal(
        proposal_key="optimize-performance-1",
        title="Envelope Daylight & Ventilation Optimization",
        strategy="local_search_envelope",
        seed=0,
        rationale=rationale,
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
            for i in geom.issues
        ],
    )


def retrieve_relevant_memories(
    memories: list[dict[str, Any]],
    query: str,
    *,
    top_k: int = 5,
) -> list[dict[str, Any]]:
    """Deterministic lexical + tag relevance retrieval over single-project design memories."""
    q_tokens = set(re.findall(r"[a-z0-9]{3,}", query.lower()))
    scored: list[tuple[float, dict[str, Any]]] = []
    for mem in memories:
        content = str(mem.get("content", "")).lower()
        tags = [str(t).lower() for t in (mem.get("tags") or [])]
        m_tokens = set(re.findall(r"[a-z0-9]{3,}", content)) | set(tags)
        overlap = len(q_tokens & m_tokens)
        tag_boost = sum(1.5 for t in tags if t in q_tokens)
        score = (overlap / max(1, len(q_tokens))) + tag_boost + 0.05
        scored.append((score, mem))
    scored.sort(key=lambda item: item[0], reverse=True)
    return [m for _, m in scored[:top_k]]


class ExtractedPlanResult(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    source_filename: str
    extractor: str
    confidence: float = Field(ge=0.0, le=1.0)
    requires_human_confirmation: bool = True
    warnings: list[str] = Field(default_factory=list)
    extracted_rooms: list[SolvedRoomBox]
    proposal: CandidateProposal


def _infer_room_function(label: str) -> RoomFunction:
    lower = label.lower()
    mapping: tuple[tuple[tuple[str, ...], RoomFunction], ...] = (
        (("living", "lounge", "hall"), RoomFunction.LIVING),
        (("kitchen", "pantry"), RoomFunction.KITCHEN),
        (("dining",), RoomFunction.DINING),
        (("bed", "master", "suite"), RoomFunction.BEDROOM),
        (("bath", "shower"), RoomFunction.BATHROOM),
        (("toilet", "wc", "powder"), RoomFunction.TOILET),
        (("study", "office", "den"), RoomFunction.STUDY),
        (("utility", "laundry"), RoomFunction.UTILITY),
        (("garage", "car"), RoomFunction.GARAGE),
        (("balcony",), RoomFunction.BALCONY),
    )
    for keys, fn in mapping:
        if any(k in lower for k in keys):
            return fn
    return RoomFunction.OTHER


def _parse_svg_primitives(
    svg_content: str,
) -> tuple[list[tuple[float, float, float, float, str]], list[tuple[float, float, str]]]:
    try:
        root = ET.fromstring(svg_content)  # noqa: S314
    except ET.ParseError as exc:
        raise ValueError(f"Could not parse uploaded SVG floor plan: {exc}") from exc

    raw_rects: list[tuple[float, float, float, float, str]] = []
    texts: list[tuple[float, float, str]] = []
    for elem in root.iter():
        tag = elem.tag.split("}")[-1].lower()
        if tag == "rect":
            try:
                rx = float(elem.attrib.get("x", "0"))
                ry = float(elem.attrib.get("y", "0"))
                rw = float(elem.attrib.get("width", "0"))
                rh = float(elem.attrib.get("height", "0"))
            except ValueError:
                continue
            if rw > 0 and rh > 0:
                label = elem.attrib.get("data-name") or elem.attrib.get("id") or ""
                raw_rects.append((rx, ry, rw, rh, label))
        elif tag == "text" and elem.text and elem.text.strip():
            try:
                texts.append(
                    (float(elem.attrib.get("x", "0")), float(elem.attrib.get("y", "0")), elem.text.strip())
                )
            except ValueError:
                continue
    return raw_rects, texts


def extract_plan_from_svg(
    model: BuildingModel,
    *,
    level_id: str,
    svg_content: str,
    source_filename: str = "uploaded_plan.svg",
) -> ExtractedPlanResult:
    """Deterministically parse an uploaded vector SVG floor-plan into a validated CBM draft proposal."""
    raw_rects, texts = _parse_svg_primitives(svg_content)
    if not raw_rects:
        raise ValueError("No rectangular room regions (<rect>) found in uploaded SVG floor plan.")

    plot_res = analyze_plot(model)
    ring = (
        plot_res.buildable_rings[0]
        if plot_res.buildable_rings
        else [(p.x, p.y) for p in model.site.plot.boundary.outer]
    )
    env_min_x = ((round(min(p[0] for p in ring)) + 300) // GRID_MM) * GRID_MM
    env_max_x = ((round(max(p[0] for p in ring)) - 300) // GRID_MM) * GRID_MM
    env_min_y = ((round(min(p[1] for p in ring)) + 300) // GRID_MM) * GRID_MM
    env_max_y = ((round(max(p[1] for p in ring)) - 300) // GRID_MM) * GRID_MM
    env_w, env_h = max(3000, env_max_x - env_min_x), max(3000, env_max_y - env_min_y)

    svg_min_x = min(r[0] for r in raw_rects)
    svg_min_y = min(r[1] for r in raw_rects)
    svg_max_x = max(r[0] + r[2] for r in raw_rects)
    svg_max_y = max(r[1] + r[3] for r in raw_rects)
    scale = min(env_w / max(1e-3, svg_max_x - svg_min_x), env_h / max(1e-3, svg_max_y - svg_min_y))

    boxes: list[SolvedRoomBox] = []
    warnings: list[str] = []
    labeled_count = 0

    for idx, (rx, ry, rw, rh, attr_label) in enumerate(raw_rects):
        label = attr_label or next(
            (txt for tx, ty, txt in texts if rx <= tx <= rx + rw and ry <= ty <= ry + rh), ""
        )
        if label:
            labeled_count += 1
        else:
            label = f"Extracted Room {idx + 1}"

        x0 = env_min_x + round(((rx - svg_min_x) * scale) / GRID_MM) * GRID_MM
        x1 = env_min_x + round(((rx + rw - svg_min_x) * scale) / GRID_MM) * GRID_MM
        y0 = env_min_y + round(((svg_max_y - (ry + rh)) * scale) / GRID_MM) * GRID_MM
        y1 = env_min_y + round(((svg_max_y - ry) * scale) / GRID_MM) * GRID_MM
        w_mm, d_mm = max(1200, x1 - x0), max(1200, y1 - y0)
        fn = _infer_room_function(label)
        boxes.append(
            SolvedRoomBox(
                name=label,
                function=fn,
                zone="public" if fn in (RoomFunction.LIVING, RoomFunction.DINING) else "private",
                x_mm=x0,
                y_mm=y0,
                width_mm=w_mm,
                depth_mm=d_mm,
                target_area_m2=round((w_mm * d_mm) / 1_000_000.0, 2),
            )
        )

    brief = DesignBrief(
        summary=f"Extracted from {source_filename} ({len(boxes)} rooms)",
        rooms=[
            RoomRequirement(name=b.name, function=b.function, target_area_m2=max(2.0, b.area_m2), zone=b.zone)
            for b in boxes
        ],
    )
    _cand, _cs, proposal = boxes_to_cbm_candidate(
        model, level_id=level_id, boxes=boxes, brief=brief, strategy=STRATEGIES[0], seed=0
    )
    label_ratio = labeled_count / max(1, len(boxes))
    confidence = max(
        0.1,
        min(0.95, round(0.65 + 0.30 * label_ratio - (0.0 if proposal.metrics.geometry_valid else 0.35), 2)),
    )
    if label_ratio < 1.0:
        warnings.append(
            "Some room regions had no text labels and received generic names; verify before approving."
        )
    if not proposal.metrics.geometry_valid:
        warnings.append(
            "Extracted geometry contains validation issues; inspect and adjust before committing."
        )

    return ExtractedPlanResult(
        source_filename=source_filename,
        extractor="deterministic_svg_vector_v1",
        confidence=confidence,
        requires_human_confirmation=True,
        warnings=warnings,
        extracted_rooms=boxes,
        proposal=proposal.model_copy(
            update={
                "proposal_key": f"extract-{len(boxes)}rm",
                "title": f"Imported Plan: {source_filename}",
                "strategy": "multimodal_svg_extraction",
            }
        ),
    )
