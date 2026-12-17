"""Deterministic engineering performance analyses: Daylight, Ventilation, Energy, and Advisory Rules."""

from __future__ import annotations

import math
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from archon_ai.safety import MANDATED_ADVISORY_NOTICE
from archon_cbm import BuildingModel
from archon_cbm.entities import RoomFunction, WallKind, WindowKind
from archon_geometry import DerivedModel, analyze_plot, derive

HABITABLE_FUNCTIONS = frozenset(
    {
        RoomFunction.LIVING,
        RoomFunction.DINING,
        RoomFunction.KITCHEN,
        RoomFunction.BEDROOM,
        RoomFunction.STUDY,
        RoomFunction.OFFICE,
    }
)

OPERABLE_WINDOW_KINDS = frozenset(
    {WindowKind.CASEMENT, WindowKind.SLIDING, WindowKind.AWNING, WindowKind.LOUVERED}
)


class RoomDaylightMetric(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    room_id: str
    room_name: str
    function: str
    net_area_m2: float
    glazing_area_m2: float
    window_to_floor_ratio: float
    daylight_factor_pct: float
    rating: Literal["good", "marginal", "insufficient"]
    recommendation: str | None = None


class DaylightReport(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    advisory_only: bool = True
    average_daylight_factor_pct: float
    overall_window_to_floor_ratio: float
    facade_wwr: dict[str, float]
    rooms: list[RoomDaylightMetric]


class RoomVentilationMetric(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    room_id: str
    room_name: str
    net_area_m2: float
    operable_area_m2: float
    ventilation_ratio: float
    ventilation_mode: Literal["cross_ventilated", "single_sided", "indirect_connected", "unventilated"]
    rating: Literal["good", "marginal", "insufficient"]
    recommendation: str | None = None


class VentilationReport(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    advisory_only: bool = True
    cross_ventilated_ratio: float
    average_ventilation_ratio: float
    rooms: list[RoomVentilationMetric]


class EnergyReport(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    advisory_only: bool = True
    total_conditioned_area_m2: float
    exterior_wall_area_m2: float
    total_glazing_area_m2: float
    overall_wwr: float
    west_south_glazing_share: float
    envelope_u_value_w_m2k: float
    surface_to_volume_ratio: float
    estimated_eui_kwh_m2_yr: float
    rating: Literal["efficient", "moderate", "high_load"]
    assumptions: list[str]


class AdvisoryRuleFinding(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    rule_id: str
    ruleset: str
    citation: str
    entity_id: str
    status: Literal["pass", "advisory_warning", "advisory_fail"]
    measured_value: str
    threshold: str
    message: str
    remediation: str | None = None


class AdvisoryComplianceReport(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    advisory_only: bool = True
    ruleset_id: str
    ruleset_name: str
    pass_count: int
    warning_count: int
    fail_count: int
    findings: list[AdvisoryRuleFinding]
    advisory_notice: str = MANDATED_ADVISORY_NOTICE


class FullPerformanceReport(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    advisory_notice: str = MANDATED_ADVISORY_NOTICE
    daylight: DaylightReport
    ventilation: VentilationReport
    energy: EnergyReport
    advisory_compliance: AdvisoryComplianceReport
    overall_performance_score: float = Field(ge=0.0, le=100.0)


def _wall_length_mm(model: BuildingModel, wall_id: str) -> float:
    w = model.walls[wall_id]
    ja = model.wall_joints[w.start_joint_id].position
    jb = model.wall_joints[w.end_joint_id].position
    return math.hypot(jb.x - ja.x, jb.y - ja.y)


def _cardinal_facade(dx: float, dy: float, true_north_deg: float) -> str:
    """Map a wall's outward normal orientation (rotated by true_north_deg) to N/E/S/W."""
    # Outward normal of edge (dx, dy) is (dy, -dx); convert angle to compass bearing
    nx, ny = dy, -dx
    angle_deg = (math.degrees(math.atan2(nx, ny)) - true_north_deg) % 360.0
    if angle_deg < 45.0 or angle_deg >= 315.0:
        return "N"
    if angle_deg < 135.0:
        return "E"
    if angle_deg < 225.0:
        return "S"
    return "W"


def _room_associated_walls(model: BuildingModel, derived: DerivedModel) -> dict[str, set[str]]:
    """Map each room_id to wall_ids lying on or adjacent to its net boundary."""
    out: dict[str, set[str]] = {rid: set() for rid in model.rooms}
    for dl in derived.levels.values():
        for rid, rt in dl.rooms.items():
            ring = rt.net_rings[0] if rt.net_rings else ()
            if not ring:
                continue
            r_xs = [p[0] for p in ring]
            r_ys = [p[1] for p in ring]
            min_x, max_x = min(r_xs) - 300.0, max(r_xs) + 300.0
            min_y, max_y = min(r_ys) - 300.0, max(r_ys) + 300.0
            for w in model.walls.values():
                if w.level_id != rt.level_id:
                    continue
                ja = model.wall_joints[w.start_joint_id].position
                jb = model.wall_joints[w.end_joint_id].position
                mx, my = (ja.x + jb.x) * 0.5, (ja.y + jb.y) * 0.5
                if min_x <= mx <= max_x and min_y <= my <= max_y:
                    out[rid].add(w.id)
    return out


def analyze_daylight(model: BuildingModel, derived: DerivedModel | None = None) -> DaylightReport:
    """Compute deterministic per-room WFR, simplified Daylight Factor (DF%), and facade WWR."""
    d = derived or derive(model)
    room_walls = _room_associated_walls(model, d)

    facade_wall_m2 = {"N": 0.0, "E": 0.0, "S": 0.0, "W": 0.0}
    facade_win_m2 = {"N": 0.0, "E": 0.0, "S": 0.0, "W": 0.0}
    win_area_by_wall: dict[str, float] = {}

    for win in model.windows.values():
        area = (win.width_mm * win.height_mm) / 1_000_000.0
        win_area_by_wall[win.wall_id] = win_area_by_wall.get(win.wall_id, 0.0) + area

    for w in model.walls.values():
        if w.kind is not WallKind.EXTERIOR:
            continue
        ja = model.wall_joints[w.start_joint_id].position
        jb = model.wall_joints[w.end_joint_id].position
        lv = model.levels[w.level_id]
        h_m = (w.height_mm or lv.default_wall_height_mm) / 1000.0
        w_area = (math.hypot(jb.x - ja.x, jb.y - ja.y) / 1000.0) * h_m
        fac = _cardinal_facade(jb.x - ja.x, jb.y - ja.y, model.site.true_north_deg)
        facade_wall_m2[fac] += w_area
        facade_win_m2[fac] += win_area_by_wall.get(w.id, 0.0)

    facade_wwr = {
        f: round(facade_win_m2[f] / facade_wall_m2[f], 3) if facade_wall_m2[f] > 0 else 0.0
        for f in ("N", "E", "S", "W")
    }

    room_metrics: list[RoomDaylightMetric] = []
    total_glazing = 0.0
    total_floor = 0.0
    for dl in d.levels.values():
        for rid, rt in dl.rooms.items():
            room = model.rooms[rid]
            lv = model.levels[room.level_id]
            glazing = sum(win_area_by_wall.get(wid, 0.0) for wid in room_walls.get(rid, set()))
            total_glazing += glazing
            total_floor += rt.area_m2
            wfr = glazing / max(0.5, rt.area_m2)

            # Simplified BRE average Daylight Factor formula: DF = (A_g * T * theta) / (A_surf * (1 - R^2))
            ceil_h = lv.default_wall_height_mm / 1000.0
            a_surf = 2.0 * rt.area_m2 + (rt.perimeter_mm / 1000.0) * ceil_h
            transmittance = 0.72  # standard double-glazed clear glass
            sky_angle_deg = 70.0  # unobstructed suburban sky view angle
            mean_reflectance = 0.50
            df_pct = (glazing * transmittance * sky_angle_deg) / max(
                0.5, a_surf * (1.0 - mean_reflectance**2)
            )

            is_hab = room.function in HABITABLE_FUNCTIONS
            if not is_hab:
                rating: Literal["good", "marginal", "insufficient"] = "good"
                rec = None
            elif df_pct >= 2.0 and wfr >= 0.08:
                rating = "good"
                rec = None
            elif df_pct >= 1.0 and wfr >= 0.05:
                rating = "marginal"
                rec = f"Consider enlarging glazing in {room.name} to reach >= 8% WFR and >= 2.0% DF."
            else:
                rating = "insufficient"
                rec = (
                    f"Add or widen exterior windows in {room.name} "
                    f"(current WFR {wfr * 100:.1f}%, target >= 8%)."
                )

            room_metrics.append(
                RoomDaylightMetric(
                    room_id=rid,
                    room_name=room.name,
                    function=room.function.value,
                    net_area_m2=round(rt.area_m2, 2),
                    glazing_area_m2=round(glazing, 2),
                    window_to_floor_ratio=round(wfr, 3),
                    daylight_factor_pct=round(df_pct, 2),
                    rating=rating,
                    recommendation=rec,
                )
            )

    avg_df = (
        round(sum(r.daylight_factor_pct for r in room_metrics) / len(room_metrics), 2)
        if room_metrics
        else 0.0
    )
    return DaylightReport(
        average_daylight_factor_pct=avg_df,
        overall_window_to_floor_ratio=round(total_glazing / max(1.0, total_floor), 3) if total_floor else 0.0,
        facade_wwr=facade_wwr,
        rooms=room_metrics,
    )


def analyze_ventilation(model: BuildingModel, derived: DerivedModel | None = None) -> VentilationReport:
    """Analyze natural operable ventilation ratios and cross-ventilation paths per room."""
    d = derived or derive(model)
    room_walls = _room_associated_walls(model, d)

    operable_by_wall: dict[str, float] = {}
    facade_by_wall: dict[str, str] = {}
    for w in model.walls.values():
        ja = model.wall_joints[w.start_joint_id].position
        jb = model.wall_joints[w.end_joint_id].position
        facade_by_wall[w.id] = _cardinal_facade(jb.x - ja.x, jb.y - ja.y, model.site.true_north_deg)

    for win in model.windows.values():
        if win.kind not in OPERABLE_WINDOW_KINDS:
            continue
        # Casement opens ~85% free area; sliding opens ~48%
        open_frac = 0.48 if win.kind is WindowKind.SLIDING else 0.80
        area = ((win.width_mm * win.height_mm) / 1_000_000.0) * open_frac
        operable_by_wall[win.wall_id] = operable_by_wall.get(win.wall_id, 0.0) + area

    room_metrics: list[RoomVentilationMetric] = []
    cross_count = 0
    for dl in d.levels.values():
        for rid, rt in dl.rooms.items():
            room = model.rooms[rid]
            wids = room_walls.get(rid, set())
            op_area = sum(operable_by_wall.get(wid, 0.0) for wid in wids)
            op_facades = {facade_by_wall[wid] for wid in wids if operable_by_wall.get(wid, 0.0) > 0}
            vent_ratio = op_area / max(0.5, rt.area_m2)

            if len(op_facades) >= 2:
                mode: Literal["cross_ventilated", "single_sided", "indirect_connected", "unventilated"] = (
                    "cross_ventilated"
                )
                cross_count += 1
            elif len(op_facades) == 1 and rt.connected_room_ids:
                # Door connection to adjacent ventilated space enables cross-draft path
                mode = "cross_ventilated"
                cross_count += 1
            elif len(op_facades) == 1:
                mode = "single_sided"
            elif rt.connected_room_ids:
                mode = "indirect_connected"
            else:
                mode = "unventilated"

            if vent_ratio >= 0.04 and mode == "cross_ventilated":
                rating: Literal["good", "marginal", "insufficient"] = "good"
                rec = None
            elif vent_ratio >= 0.04 or (room.function not in HABITABLE_FUNCTIONS and op_area > 0):
                rating = "marginal"
                rec = (
                    f"Add an opposing operable window or transom in {room.name} "
                    "for stronger cross-ventilation."
                )
            else:
                rating = "insufficient" if room.function in HABITABLE_FUNCTIONS else "marginal"
                rec = (
                    f"Increase operable window area in {room.name} "
                    f"(current {vent_ratio * 100:.1f}%, target >= 4%)."
                )

            room_metrics.append(
                RoomVentilationMetric(
                    room_id=rid,
                    room_name=room.name,
                    net_area_m2=round(rt.area_m2, 2),
                    operable_area_m2=round(op_area, 2),
                    ventilation_ratio=round(vent_ratio, 3),
                    ventilation_mode=mode,
                    rating=rating,
                    recommendation=rec,
                )
            )

    avg_vr = (
        round(sum(r.ventilation_ratio for r in room_metrics) / len(room_metrics), 3) if room_metrics else 0.0
    )
    cross_ratio = round(cross_count / len(room_metrics), 3) if room_metrics else 0.0
    return VentilationReport(
        cross_ventilated_ratio=cross_ratio,
        average_ventilation_ratio=avg_vr,
        rooms=room_metrics,
    )


def _compute_wall_envelope_u(model: BuildingModel) -> tuple[float, float, bool]:
    ext_wall_area = 0.0
    weighted_u_num = 0.0
    default_u_used = False
    for w in model.walls.values():
        if w.kind is not WallKind.EXTERIOR:
            continue
        lv = model.levels[w.level_id]
        h_m = (w.height_mm or lv.default_wall_height_mm) / 1000.0
        area = (_wall_length_mm(model, w.id) / 1000.0) * h_m
        ext_wall_area += area
        r_total = 0.17
        computed = False
        if w.assembly_id and w.assembly_id in model.wall_assemblies:
            layer_r = 0.0
            for layer in model.wall_assemblies[w.assembly_id].layers:
                mat = model.materials.get(layer.material_id)
                k = mat.thermal_conductivity_w_mk if (mat and mat.thermal_conductivity_w_mk) else None
                if k:
                    layer_r += (layer.thickness_mm / 1000.0) / k
            if layer_r > 0:
                r_total += layer_r
                computed = True
        if not computed:
            r_total += (w.thickness_mm / 1000.0) / 0.12
            default_u_used = True
        weighted_u_num += area * (1.0 / r_total)
    avg_u = round(weighted_u_num / ext_wall_area, 2) if ext_wall_area > 0 else 0.55
    return ext_wall_area, avg_u, default_u_used


def analyze_energy(model: BuildingModel, derived: DerivedModel | None = None) -> EnergyReport:
    """Compute deterministic building-envelope thermal U-value, compactness, and advisory EUI."""
    d = derived or derive(model)
    total_area_m2 = sum(rt.area_m2 for dl in d.levels.values() for rt in dl.rooms.values())
    total_vol_m3 = sum(
        rt.area_m2 * (model.levels[rt.level_id].default_wall_height_mm / 1000.0)
        for dl in d.levels.values()
        for rt in dl.rooms.values()
    )

    ext_wall_area, avg_u, default_u_used = _compute_wall_envelope_u(model)
    assumptions: list[str] = []
    if default_u_used:
        assumptions.append(
            "Assumed baseline masonry-insulated conductivity (0.12 W/m·K) where material k-values were unset."
        )

    total_glazing = 0.0
    ws_glazing = 0.0
    for win in model.windows.values():
        area = (win.width_mm * win.height_mm) / 1_000_000.0
        total_glazing += area
        w = model.walls[win.wall_id]
        ja = model.wall_joints[w.start_joint_id].position
        jb = model.wall_joints[w.end_joint_id].position
        if _cardinal_facade(jb.x - ja.x, jb.y - ja.y, model.site.true_north_deg) in ("W", "S"):
            ws_glazing += area

    wwr = round(total_glazing / ext_wall_area, 3) if ext_wall_area > 0 else 0.0
    ws_share = round(ws_glazing / total_glazing, 3) if total_glazing > 0 else 0.0
    sv_ratio = round((ext_wall_area + total_area_m2) / max(1.0, total_vol_m3), 3) if total_vol_m3 > 0 else 0.0
    eui = round(42.0 + avg_u * 48.0 + wwr * 55.0 + ws_share * 14.0 + sv_ratio * 12.0, 1)
    rating: Literal["efficient", "moderate", "high_load"] = (
        "efficient" if eui <= 85.0 else ("moderate" if eui <= 115.0 else "high_load")
    )
    assumptions.append(
        "Advisory steady-state EUI proxy (temperate mixed climate, double-glazed U=1.8 W/m²·K); "
        "not an EnergyPlus certification."
    )
    return EnergyReport(
        total_conditioned_area_m2=round(total_area_m2, 2),
        exterior_wall_area_m2=round(ext_wall_area, 2),
        total_glazing_area_m2=round(total_glazing, 2),
        overall_wwr=wwr,
        west_south_glazing_share=ws_share,
        envelope_u_value_w_m2k=avg_u,
        surface_to_volume_ratio=sv_ratio,
        estimated_eui_kwh_m2_yr=eui,
        rating=rating,
        assumptions=assumptions,
    )


def evaluate_advisory_ruleset(
    model: BuildingModel,
    *,
    derived: DerivedModel | None = None,
    daylight: DaylightReport | None = None,
    ventilation: VentilationReport | None = None,
    ruleset_id: str = "archon-residential-baseline-v1",
) -> AdvisoryComplianceReport:
    """Evaluate deterministic advisory residential design rules (IBC/NBC inspired baseline)."""
    d = derived or derive(model)
    dl_rep = daylight or analyze_daylight(model, d)
    vt_rep = ventilation or analyze_ventilation(model, d)
    findings: list[AdvisoryRuleFinding] = []

    # Rule 1: Ceiling height >= 2400 mm
    for lv in model.levels.values():
        ok = lv.default_wall_height_mm >= 2400
        findings.append(
            AdvisoryRuleFinding(
                rule_id="RES-HT-01",
                ruleset=ruleset_id,
                citation="Baseline Residential §R305.1 (Minimum Ceiling Height)",
                entity_id=lv.id,
                status="pass" if ok else "advisory_fail",
                measured_value=f"{lv.default_wall_height_mm} mm",
                threshold=">= 2400 mm",
                message=f"Level '{lv.name}' clear wall height is {lv.default_wall_height_mm} mm.",
                remediation=None if ok else "Increase level default_wall_height_mm to at least 2400 mm.",
            )
        )

    # Rule 2 & 3: Habitable room minimum area (>= 7.0 m²) and min width (>= 2100 mm)
    for dl in d.levels.values():
        for rid, rt in dl.rooms.items():
            rm = model.rooms[rid]
            if rm.function not in HABITABLE_FUNCTIONS:
                continue
            min_area = 4.5 if rm.function is RoomFunction.KITCHEN else 7.0
            area_ok = rt.area_m2 >= min_area
            findings.append(
                AdvisoryRuleFinding(
                    rule_id="RES-AREA-01",
                    ruleset=ruleset_id,
                    citation="Baseline Residential §R304.1 (Minimum Habitable Room Area)",
                    entity_id=rid,
                    status="pass" if area_ok else "advisory_fail",
                    measured_value=f"{rt.area_m2:.2f} m²",
                    threshold=f">= {min_area:.1f} m²",
                    message=f"Room '{rm.name}' net area is {rt.area_m2:.2f} m².",
                    remediation=None if area_ok else f"Expand '{rm.name}' to at least {min_area:.1f} m².",
                )
            )
            width_ok = rt.min_width_mm >= 2100.0
            findings.append(
                AdvisoryRuleFinding(
                    rule_id="RES-DIM-01",
                    ruleset=ruleset_id,
                    citation="Baseline Residential §R304.2 (Minimum Habitable Room Width)",
                    entity_id=rid,
                    status="pass" if width_ok else "advisory_warning",
                    measured_value=f"{rt.min_width_mm:.0f} mm",
                    threshold=">= 2100 mm",
                    message=f"Room '{rm.name}' minimum clear width is {rt.min_width_mm:.0f} mm.",
                    remediation=None if width_ok else f"Widen '{rm.name}' to >= 2100 mm clear dimension.",
                )
            )

    # Rule 4: Natural light WFR >= 8% & operable ventilation >= 4% for habitable rooms
    vt_by_id = {r.room_id: r for r in vt_rep.rooms}
    for rm_dl in dl_rep.rooms:
        if rm_dl.function not in {f.value for f in HABITABLE_FUNCTIONS}:
            continue
        light_ok = rm_dl.window_to_floor_ratio >= 0.08
        findings.append(
            AdvisoryRuleFinding(
                rule_id="RES-LIGHT-01",
                ruleset=ruleset_id,
                citation="Baseline Residential §R303.1 (Natural Glazing >= 8% Floor Area)",
                entity_id=rm_dl.room_id,
                status="pass" if light_ok else "advisory_warning",
                measured_value=f"{rm_dl.window_to_floor_ratio * 100:.1f}%",
                threshold=">= 8.0%",
                message=(
                    f"Room '{rm_dl.room_name}' window-to-floor ratio is "
                    f"{rm_dl.window_to_floor_ratio * 100:.1f}%."
                ),
                remediation=rm_dl.recommendation,
            )
        )
        rm_vt = vt_by_id.get(rm_dl.room_id)
        if rm_vt is not None:
            vent_ok = rm_vt.ventilation_ratio >= 0.04
            findings.append(
                AdvisoryRuleFinding(
                    rule_id="RES-VENT-01",
                    ruleset=ruleset_id,
                    citation="Baseline Residential §R303.1 (Operable Ventilation >= 4% Floor Area)",
                    entity_id=rm_vt.room_id,
                    status="pass" if vent_ok else "advisory_warning",
                    measured_value=f"{rm_vt.ventilation_ratio * 100:.1f}%",
                    threshold=">= 4.0%",
                    message=(
                        f"Room '{rm_vt.room_name}' operable ventilation is "
                        f"{rm_vt.ventilation_ratio * 100:.1f}% ({rm_vt.ventilation_mode})."
                    ),
                    remediation=rm_vt.recommendation,
                )
            )

    # Rule 5: Door clear width >= 800 mm
    for door in model.doors.values():
        ok = door.width_mm >= 800
        findings.append(
            AdvisoryRuleFinding(
                rule_id="RES-EGRESS-01",
                ruleset=ruleset_id,
                citation="Baseline Residential §R311.2 (Minimum Door Width)",
                entity_id=door.id,
                status="pass" if ok else "advisory_fail",
                measured_value=f"{door.width_mm} mm",
                threshold=">= 800 mm",
                message=f"Door {door.id} width is {door.width_mm} mm.",
                remediation=None
                if ok
                else "Increase door width_mm to at least 800 mm (900 mm recommended for main entry).",
            )
        )

    # Rule 6: Plot buildable setback containment
    plot_res = analyze_plot(model)
    if plot_res.buildable_rings:
        ring = plot_res.buildable_rings[0]
        bmin_x, bmax_x = min(p[0] for p in ring) - 10, max(p[0] for p in ring) + 10
        bmin_y, bmax_y = min(p[1] for p in ring) - 10, max(p[1] for p in ring) + 10
        outside_joints = [
            j.id
            for j in model.wall_joints.values()
            if not (bmin_x <= j.position.x <= bmax_x and bmin_y <= j.position.y <= bmax_y)
        ]
        findings.append(
            AdvisoryRuleFinding(
                rule_id="RES-SETBACK-01",
                ruleset=ruleset_id,
                citation="Site Envelope (Declared Setback Containment)",
                entity_id=outside_joints[0] if outside_joints else model.site.plot.id,
                status="pass" if not outside_joints else "advisory_fail",
                measured_value=f"{len(outside_joints)} joint(s) outside setbacks",
                threshold="0 joints outside setbacks",
                message=(
                    "All wall joints lie within the declared buildable setback envelope."
                    if not outside_joints
                    else f"{len(outside_joints)} wall joint(s) encroach outside declared plot setbacks."
                ),
                remediation=None
                if not outside_joints
                else "Shift encroaching walls inward inside the dashed buildable setback envelope.",
            )
        )

    pass_c = sum(1 for f in findings if f.status == "pass")
    warn_c = sum(1 for f in findings if f.status == "advisory_warning")
    fail_c = sum(1 for f in findings if f.status == "advisory_fail")
    return AdvisoryComplianceReport(
        ruleset_id=ruleset_id,
        ruleset_name="ARCHON Residential Baseline (Advisory Only)",
        pass_count=pass_c,
        warning_count=warn_c,
        fail_count=fail_c,
        findings=findings,
    )


def run_full_performance_analysis(model: BuildingModel) -> FullPerformanceReport:
    """Run all deterministic Phase 6 engineering analyses in a single pass."""
    derived = derive(model)
    dl = analyze_daylight(model, derived)
    vt = analyze_ventilation(model, derived)
    en = analyze_energy(model, derived)
    comp = evaluate_advisory_ruleset(model, derived=derived, daylight=dl, ventilation=vt)

    dl_score = min(100.0, dl.average_daylight_factor_pct * 35.0) if dl.rooms else 50.0
    vt_score = (
        min(100.0, vt.cross_ventilated_ratio * 60.0 + min(1.0, vt.average_ventilation_ratio / 0.06) * 40.0)
        if vt.rooms
        else 50.0
    )
    en_score = max(0.0, min(100.0, 145.0 - en.estimated_eui_kwh_m2_yr))
    total_rules = max(1, comp.pass_count + comp.warning_count + comp.fail_count)
    rule_score = (comp.pass_count / total_rules) * 100.0
    overall = round(dl_score * 0.28 + vt_score * 0.24 + en_score * 0.24 + rule_score * 0.24, 1)

    return FullPerformanceReport(
        daylight=dl,
        ventilation=vt,
        energy=en,
        advisory_compliance=comp,
        overall_performance_score=overall,
    )
