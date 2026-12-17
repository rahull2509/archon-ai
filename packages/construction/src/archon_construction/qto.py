"""Deterministic geometry-driven Quantity Takeoff (QTO) and BOQ generator.

Every quantity is derived strictly from the Canonical Building Model (mm) and
``archon_geometry.derive(model)``. Openings are subtracted from host walls so
masonry/plaster quantities are never double-counted. Any parametric fallback
(e.g. when a preliminary model has rooms but no explicit Slab/Roof entity yet)
is explicitly documented in ``assumptions``.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from archon_cbm import BuildingModel
from archon_cbm.entities import (
    CircleProfile,
    RectProfile,
    RoofKind,
    RoomFunction,
    WallKind,
    WindowKind,
)
from archon_cbm.primitives import Polygon2D
from archon_construction.schemas import (
    BOQLineItem,
    PriceItem,
    QTOBreakdown,
    RegionalPriceBook,
)
from archon_geometry import DerivedModel, derive

WET_ROOM_FUNCTIONS: frozenset[RoomFunction] = frozenset(
    {
        RoomFunction.BATHROOM,
        RoomFunction.TOILET,
        RoomFunction.KITCHEN,
        RoomFunction.UTILITY,
    }
)


def _polygon_area_m2(poly: Polygon2D) -> float:
    pts = poly.outer
    n = len(pts)
    if n < 3:
        return 0.0
    area2 = 0
    for i in range(n):
        p1 = pts[i]
        p2 = pts[(i + 1) % n]
        area2 += p1.x * p2.y - p2.x * p1.y
    outer_mm2 = abs(area2) / 2.0
    holes_mm2 = 0.0
    for hole in poly.holes:
        m = len(hole)
        if m >= 3:
            h2 = sum(hole[i].x * hole[(i + 1) % m].y - hole[(i + 1) % m].x * hole[i].y for i in range(m))
            holes_mm2 += abs(h2) / 2.0
    return max(0.0, (outer_mm2 - holes_mm2) / 1_000_000.0)


def _polygon_perimeter_m(poly: Polygon2D) -> float:
    pts = poly.outer
    n = len(pts)
    if n < 2:
        return 0.0
    total_mm = 0.0
    for i in range(n):
        p1 = pts[i]
        p2 = pts[(i + 1) % n]
        total_mm += math.hypot(p2.x - p1.x, p2.y - p1.y)
    return total_mm / 1000.0


@dataclass
class _LevelQuantities:
    level_id: str
    ext_wall_gross_m2: float = 0.0
    ext_wall_net_m2: float = 0.0
    ext_wall_vol_m3: float = 0.0
    ext_wall_ids: list[str] = field(default_factory=list)
    int_wall_net_m2: float = 0.0
    int_wall_vol_m3: float = 0.0
    int_wall_ids: list[str] = field(default_factory=list)
    part_wall_net_m2: float = 0.0
    part_wall_ids: list[str] = field(default_factory=list)
    total_wall_len_m: float = 0.0
    slab_area_m2: float = 0.0
    slab_vol_m3: float = 0.0
    slab_ids: list[str] = field(default_factory=list)
    struct_vol_m3: float = 0.0
    struct_ids: list[str] = field(default_factory=list)
    roof_flat_m2: float = 0.0
    roof_pitch_m2: float = 0.0
    roof_ids: list[str] = field(default_factory=list)
    ext_door_count: int = 0
    ext_door_ids: list[str] = field(default_factory=list)
    int_door_count: int = 0
    int_door_ids: list[str] = field(default_factory=list)
    door_area_m2: float = 0.0
    oper_win_area_m2: float = 0.0
    oper_win_count: int = 0
    oper_win_ids: list[str] = field(default_factory=list)
    fixed_win_area_m2: float = 0.0
    fixed_win_count: int = 0
    fixed_win_ids: list[str] = field(default_factory=list)
    std_floor_m2: float = 0.0
    std_room_ids: list[str] = field(default_factory=list)
    wet_floor_m2: float = 0.0
    wet_room_count: int = 0
    wet_room_ids: list[str] = field(default_factory=list)
    net_room_area_m2: float = 0.0
    ext_perimeter_m: float = 0.0


def _collect_openings_qto(
    model: BuildingModel,
    per_level: dict[str, _LevelQuantities],
) -> dict[str, float]:
    opening_area_by_wall: dict[str, float] = {}
    for door in model.doors.values():
        area = (door.width_mm * door.height_mm) / 1_000_000.0
        opening_area_by_wall[door.wall_id] = opening_area_by_wall.get(door.wall_id, 0.0) + area
        wall = model.walls.get(door.wall_id)
        if wall and wall.level_id in per_level:
            lq = per_level[wall.level_id]
            lq.door_area_m2 += area
            if wall.kind is WallKind.EXTERIOR:
                lq.ext_door_count += 1
                lq.ext_door_ids.append(door.id)
            else:
                lq.int_door_count += 1
                lq.int_door_ids.append(door.id)

    for win in model.windows.values():
        area = (win.width_mm * win.height_mm) / 1_000_000.0
        opening_area_by_wall[win.wall_id] = opening_area_by_wall.get(win.wall_id, 0.0) + area
        wall = model.walls.get(win.wall_id)
        if wall and wall.level_id in per_level:
            lq = per_level[wall.level_id]
            if win.kind is WindowKind.FIXED:
                lq.fixed_win_count += 1
                lq.fixed_win_area_m2 += area
                lq.fixed_win_ids.append(win.id)
            else:
                lq.oper_win_count += 1
                lq.oper_win_area_m2 += area
                lq.oper_win_ids.append(win.id)
    return opening_area_by_wall


def _collect_wall_and_opening_qto(
    model: BuildingModel,
    per_level: dict[str, _LevelQuantities],
) -> None:
    opening_area_by_wall = _collect_openings_qto(model, per_level)

    for wall in model.walls.values():
        lq = per_level.get(wall.level_id)
        ja = model.wall_joints.get(wall.start_joint_id)
        jb = model.wall_joints.get(wall.end_joint_id)
        lv = model.levels.get(wall.level_id)
        if not (lq and ja and jb and lv):
            continue
        length_m = math.hypot(jb.position.x - ja.position.x, jb.position.y - ja.position.y) / 1000.0
        height_m = (wall.height_mm or lv.default_wall_height_mm) / 1000.0
        thick_m = wall.thickness_mm / 1000.0
        gross_m2 = length_m * height_m
        net_m2 = max(0.0, gross_m2 - opening_area_by_wall.get(wall.id, 0.0))
        vol_m3 = net_m2 * thick_m
        lq.total_wall_len_m += length_m

        if wall.kind in (WallKind.EXTERIOR, WallKind.PARAPET, WallKind.BOUNDARY):
            lq.ext_wall_gross_m2 += gross_m2
            lq.ext_wall_net_m2 += net_m2
            lq.ext_wall_vol_m3 += vol_m3
            lq.ext_wall_ids.append(wall.id)
            if wall.kind is WallKind.EXTERIOR:
                lq.ext_perimeter_m += length_m
        elif wall.kind is WallKind.PARTITION:
            lq.part_wall_net_m2 += net_m2
            lq.int_wall_vol_m3 += vol_m3
            lq.part_wall_ids.append(wall.id)
        else:
            lq.int_wall_net_m2 += net_m2
            lq.int_wall_vol_m3 += vol_m3
            lq.int_wall_ids.append(wall.id)


def _collect_rooms_and_slabs(
    model: BuildingModel,
    derived: DerivedModel,
    per_level: dict[str, _LevelQuantities],
) -> None:
    for level_id, lq in per_level.items():
        dl = derived.levels.get(level_id)
        if dl:
            for rid, rtopo in dl.rooms.items():
                room = model.rooms.get(rid)
                if not room:
                    continue
                area = rtopo.area_m2
                lq.net_room_area_m2 += area
                if room.function in WET_ROOM_FUNCTIONS:
                    lq.wet_floor_m2 += area
                    lq.wet_room_count += 1
                    lq.wet_room_ids.append(rid)
                else:
                    lq.std_floor_m2 += area
                    lq.std_room_ids.append(rid)

    for slab in model.slabs.values():
        slab_lq = per_level.get(slab.level_id)
        if not slab_lq:
            continue
        area = _polygon_area_m2(slab.boundary)
        slab_lq.slab_area_m2 += area
        slab_lq.slab_vol_m3 += area * (slab.thickness_mm / 1000.0)
        slab_lq.slab_ids.append(slab.id)


def _apply_parametric_fallbacks(
    model: BuildingModel,
    per_level: dict[str, _LevelQuantities],
    assumptions: list[str],
) -> None:
    sorted_levels = sorted(model.levels.values(), key=lambda lv: lv.index)
    for lv in sorted_levels:
        lq = per_level[lv.id]
        if lq.slab_area_m2 <= 0.0 and lq.net_room_area_m2 > 0.0:
            inferred_area = lq.net_room_area_m2 * 1.08
            lq.slab_area_m2 = inferred_area
            lq.slab_vol_m3 = inferred_area * 0.15
            assumptions.append(
                f"Level '{lv.name}': no explicit Slab entity; inferred 150 mm concrete floor slab "
                f"({inferred_area:.1f} m² = 1.08x net room area)."
            )

    if not model.roofs and sorted_levels:
        top_lv = sorted_levels[-1]
        top_lq = per_level[top_lv.id]
        if top_lq.slab_area_m2 > 0.0:
            top_lq.roof_flat_m2 = top_lq.slab_area_m2 * 1.05
            assumptions.append(
                f"No explicit Roof entity; inferred flat insulated roof deck over '{top_lv.name}' "
                f"({top_lq.roof_flat_m2:.1f} m²)."
            )


def _collect_structure_roof_and_rooms(
    model: BuildingModel,
    derived: DerivedModel,
    per_level: dict[str, _LevelQuantities],
    assumptions: list[str],
) -> None:
    _collect_rooms_and_slabs(model, derived, per_level)

    for col in model.columns.values():
        col_lq = per_level.get(col.level_id)
        lv = model.levels.get(col.level_id)
        if not (col_lq and lv):
            continue
        h_m = (col.height_mm or lv.height_mm) / 1000.0
        if isinstance(col.profile, RectProfile):
            sec_m2 = (col.profile.width_mm / 1000.0) * (col.profile.depth_mm / 1000.0)
        elif isinstance(col.profile, CircleProfile):
            r_m = (col.profile.diameter_mm / 1000.0) / 2.0
            sec_m2 = math.pi * r_m * r_m
        else:
            sec_m2 = 0.09
        col_lq.struct_vol_m3 += sec_m2 * h_m
        col_lq.struct_ids.append(col.id)

    for beam in model.beams.values():
        beam_lq = per_level.get(beam.level_id)
        if not beam_lq:
            continue
        span_m = math.hypot(beam.end.x - beam.start.x, beam.end.y - beam.start.y) / 1000.0
        beam_lq.struct_vol_m3 += span_m * (beam.width_mm / 1000.0) * (beam.depth_mm / 1000.0)
        beam_lq.struct_ids.append(beam.id)

    for stair in model.staircases.values():
        stair_lq = per_level.get(stair.base_level_id)
        if not stair_lq:
            continue
        w_m = stair.width_mm / 1000.0
        run_m = stair.riser_count * (stair.tread_depth_mm / 1000.0)
        stair_lq.struct_vol_m3 += w_m * run_m * 0.27
        stair_lq.struct_ids.append(stair.id)

    for roof in model.roofs.values():
        roof_lq = per_level.get(roof.level_id)
        if not roof_lq:
            continue
        base_area = _polygon_area_m2(roof.boundary)
        perim = _polygon_perimeter_m(roof.boundary)
        expanded_area = base_area + perim * (roof.overhang_mm / 1000.0)
        slope_rad = math.radians(min(max(roof.slope_deg, 0.0), 65.0))
        sloped_area = expanded_area / max(math.cos(slope_rad), 0.35)
        if roof.kind is RoofKind.FLAT:
            roof_lq.roof_flat_m2 += sloped_area
        else:
            roof_lq.roof_pitch_m2 += sloped_area
        roof_lq.roof_ids.append(roof.id)

    _apply_parametric_fallbacks(model, per_level, assumptions)


def _make_line(
    line_no: int,
    price_item: PriceItem,
    net_qty: float,
    *,
    level_id: str | None = None,
    entity_ids: list[str] | None = None,
    formula_note: str = "",
) -> BOQLineItem:
    net_r = round(net_qty, 3)
    gross_r = round(net_qty * (1.0 + price_item.waste_factor_pct / 100.0), 3)
    mat_cost = round(gross_r * price_item.material_rate, 2)
    lab_cost = round(gross_r * price_item.labor_rate, 2)
    tot_cost = round(mat_cost + lab_cost, 2)
    carbon = round(gross_r * price_item.embodied_carbon_kg_per_unit, 2)
    return BOQLineItem(
        line_no=line_no,
        item_code=price_item.item_code,
        trade=price_item.trade,
        description=price_item.description,
        unit=price_item.unit,
        net_quantity=net_r,
        waste_factor_pct=price_item.waste_factor_pct,
        gross_quantity=gross_r,
        material_rate=price_item.material_rate,
        labor_rate=price_item.labor_rate,
        unit_rate=price_item.unit_rate,
        material_cost=mat_cost,
        labor_cost=lab_cost,
        total_cost=tot_cost,
        embodied_carbon_kg=carbon,
        level_id=level_id,
        source_entity_ids=sorted(set(entity_ids or [])),
        formula_note=formula_note,
    )


def compute_qto_and_boq(
    model: BuildingModel,
    price_book: RegionalPriceBook,
    *,
    derived: DerivedModel | None = None,
) -> tuple[QTOBreakdown, list[BOQLineItem]]:
    """Run deterministic Quantity Takeoff and generate priced BOQ line items."""
    dm = derived or derive(model)
    assumptions: list[str] = []
    sorted_levels = sorted(model.levels.values(), key=lambda lv: lv.index)
    per_level: dict[str, _LevelQuantities] = {lv.id: _LevelQuantities(level_id=lv.id) for lv in sorted_levels}

    _collect_wall_and_opening_qto(model, per_level)
    _collect_structure_roof_and_rooms(model, dm, per_level, assumptions)

    ground_lq = per_level[sorted_levels[0].id] if sorted_levels else None
    footprint_m2 = ground_lq.slab_area_m2 if ground_lq else 0.0
    footprint_perim_m = (
        ground_lq.ext_perimeter_m
        if ground_lq and ground_lq.ext_perimeter_m > 0.0
        else (4.0 * math.sqrt(footprint_m2) if footprint_m2 > 0.0 else 0.0)
    )

    lines: list[BOQLineItem] = []

    def add_line(
        code: str,
        qty: float,
        *,
        level_id: str | None = None,
        entity_ids: list[str] | None = None,
        note: str = "",
    ) -> None:
        if qty <= 0.0 or code not in price_book.items:
            return
        lines.append(
            _make_line(
                len(lines) + 1,
                price_book.items[code],
                qty,
                level_id=level_id,
                entity_ids=entity_ids,
                formula_note=note,
            )
        )

    # 1. Sitework & Substructure (ground level)
    if footprint_m2 > 0.0 and ground_lq is not None:
        add_line(
            "01-SITE-PREP",
            footprint_m2 * 1.15,
            level_id=ground_lq.level_id,
            entity_ids=ground_lq.slab_ids or ground_lq.ext_wall_ids,
            note="1.15× ground footprint area (working perimeter allowance)",
        )
        # Strip footing: 0.60 m wide x 0.50 m deep along exterior perimeter + 20% bearing allowance
        footing_vol_m3 = footprint_perim_m * 0.60 * 0.50 * 1.20
        add_line(
            "03-FOUND-CONC",
            footing_vol_m3,
            level_id=ground_lq.level_id,
            entity_ids=ground_lq.ext_wall_ids,
            note=f"Perimeter {footprint_perim_m:.1f} m × 0.60 m × 0.50 m × 1.20 bearing factor",
        )
        assumptions.append(
            "Strip footings estimated parametrically (600×500 mm continuous footing + 20% internal bearing); "
            "geotechnical soil report required for final foundation engineering."
        )

    # 2. Per-level superstructure, walls, roofing, openings, finishes & MEP
    for lv in sorted_levels:
        lq = per_level[lv.id]
        add_line(
            "03-SLAB-CONC",
            lq.slab_vol_m3,
            level_id=lv.id,
            entity_ids=lq.slab_ids,
            note=f"{lv.name}: slab area {lq.slab_area_m2:.1f} m² × thickness",
        )
        add_line(
            "03-STRUCT-FRAME",
            lq.struct_vol_m3,
            level_id=lv.id,
            entity_ids=lq.struct_ids,
            note=f"{lv.name}: explicit columns, beams & staircases concrete volume",
        )
        add_line(
            "04-WALL-EXT",
            lq.ext_wall_net_m2,
            level_id=lv.id,
            entity_ids=lq.ext_wall_ids,
            note=f"{lv.name}: exterior walls gross {lq.ext_wall_gross_m2:.1f} m² minus openings",
        )
        add_line(
            "04-WALL-INT",
            lq.int_wall_net_m2,
            level_id=lv.id,
            entity_ids=lq.int_wall_ids,
            note=f"{lv.name}: interior masonry walls net of openings",
        )
        add_line(
            "04-WALL-PART",
            lq.part_wall_net_m2,
            level_id=lv.id,
            entity_ids=lq.part_wall_ids,
            note=f"{lv.name}: lightweight gypsum partitions net of openings",
        )
        add_line(
            "07-ROOF-FLAT",
            lq.roof_flat_m2,
            level_id=lv.id,
            entity_ids=lq.roof_ids,
            note=f"{lv.name}: flat roof area including overhangs",
        )
        add_line(
            "07-ROOF-PITCH",
            lq.roof_pitch_m2,
            level_id=lv.id,
            entity_ids=lq.roof_ids,
            note=f"{lv.name}: pitched roof sloped area = plan / cos(slope)",
        )
        add_line(
            "08-DOOR-EXT",
            float(lq.ext_door_count),
            level_id=lv.id,
            entity_ids=lq.ext_door_ids,
            note=f"{lv.name}: exterior door assemblies",
        )
        add_line(
            "08-DOOR-INT",
            float(lq.int_door_count),
            level_id=lv.id,
            entity_ids=lq.int_door_ids,
            note=f"{lv.name}: interior door assemblies",
        )
        add_line(
            "08-WIN-OPER",
            lq.oper_win_area_m2,
            level_id=lv.id,
            entity_ids=lq.oper_win_ids,
            note=f"{lv.name}: {lq.oper_win_count} operable glazed windows",
        )
        add_line(
            "08-WIN-FIXED",
            lq.fixed_win_area_m2,
            level_id=lv.id,
            entity_ids=lq.fixed_win_ids,
            note=f"{lv.name}: {lq.fixed_win_count} fixed glazed windows",
        )
        add_line(
            "09-FLOOR-STD",
            lq.std_floor_m2,
            level_id=lv.id,
            entity_ids=lq.std_room_ids,
            note=f"{lv.name}: habitable room net floor finish area",
        )
        add_line(
            "09-FLOOR-WET",
            lq.wet_floor_m2,
            level_id=lv.id,
            entity_ids=lq.wet_room_ids,
            note=f"{lv.name}: wet-area porcelain tile & waterproofing",
        )
        # Plaster & paint on both faces of all net walls
        wall_finish_m2 = 2.0 * (lq.ext_wall_net_m2 + lq.int_wall_net_m2 + lq.part_wall_net_m2)
        add_line(
            "09-WALL-PLAST",
            wall_finish_m2,
            level_id=lv.id,
            entity_ids=lq.ext_wall_ids + lq.int_wall_ids + lq.part_wall_ids,
            note=f"{lv.name}: 2× net wall surface area (both faces)",
        )
        add_line(
            "09-CEIL-FIN",
            lq.net_room_area_m2,
            level_id=lv.id,
            entity_ids=lq.std_room_ids + lq.wet_room_ids,
            note=f"{lv.name}: net room ceiling finish area",
        )
        add_line(
            "22-MEP-WET",
            float(lq.wet_room_count),
            level_id=lv.id,
            entity_ids=lq.wet_room_ids,
            note=f"{lv.name}: wet-room plumbing rough-in & fixtures",
        )
        add_line(
            "26-MEP-ELEC",
            lq.net_room_area_m2,
            level_id=lv.id,
            entity_ids=lq.std_room_ids + lq.wet_room_ids,
            note=f"{lv.name}: electrical & HVAC parametric allowance",
        )

    qto = QTOBreakdown(
        level_count=len(sorted_levels),
        gross_floor_area_m2=round(sum(lq.slab_area_m2 for lq in per_level.values()), 2),
        net_room_area_m2=round(sum(lq.net_room_area_m2 for lq in per_level.values()), 2),
        footprint_area_m2=round(footprint_m2, 2),
        footprint_perimeter_m=round(footprint_perim_m, 2),
        exterior_wall_gross_area_m2=round(sum(lq.ext_wall_gross_m2 for lq in per_level.values()), 2),
        exterior_wall_net_area_m2=round(sum(lq.ext_wall_net_m2 for lq in per_level.values()), 2),
        exterior_wall_volume_m3=round(sum(lq.ext_wall_vol_m3 for lq in per_level.values()), 2),
        interior_wall_net_area_m2=round(
            sum(lq.int_wall_net_m2 + lq.part_wall_net_m2 for lq in per_level.values()), 2
        ),
        interior_wall_volume_m3=round(sum(lq.int_wall_vol_m3 for lq in per_level.values()), 2),
        total_wall_length_m=round(sum(lq.total_wall_len_m for lq in per_level.values()), 2),
        slab_area_m2=round(sum(lq.slab_area_m2 for lq in per_level.values()), 2),
        slab_volume_m3=round(sum(lq.slab_vol_m3 for lq in per_level.values()), 2),
        roof_area_m2=round(sum(lq.roof_flat_m2 + lq.roof_pitch_m2 for lq in per_level.values()), 2),
        structural_concrete_m3=round(
            sum(lq.slab_vol_m3 + lq.struct_vol_m3 for lq in per_level.values())
            + (footprint_perim_m * 0.60 * 0.50 * 1.20 if footprint_m2 > 0.0 else 0.0),
            2,
        ),
        door_count=len(model.doors),
        door_area_m2=round(sum(lq.door_area_m2 for lq in per_level.values()), 2),
        window_count=len(model.windows),
        window_area_m2=round(sum(lq.oper_win_area_m2 + lq.fixed_win_area_m2 for lq in per_level.values()), 2),
        staircase_count=len(model.staircases),
        wet_room_count=sum(lq.wet_room_count for lq in per_level.values()),
        assumptions=assumptions,
    )
    return qto, lines
