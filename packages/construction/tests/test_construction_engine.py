"""Comprehensive unit tests for Phase 7 Construction Engine (QTO, BOQ, pricing, VE, CPM)."""

from __future__ import annotations

import csv
import io
from datetime import date

import pytest

from archon_cbm import BuildingModel, EntityKind, ModelMetadata, new_id
from archon_cbm.entities import (
    Beam,
    Building,
    BuildingUse,
    Column,
    Door,
    DoorKind,
    Level,
    Plot,
    Point2D,
    Polygon2D,
    Polyline2D,
    RectProfile,
    Roof,
    RoofKind,
    Room,
    RoomBoundaryMode,
    RoomFunction,
    Site,
    Slab,
    SlabKind,
    Staircase,
    StairKind,
    Wall,
    WallJoint,
    WallKind,
    Window,
    WindowKind,
)
from archon_construction import (
    BUILTIN_PRICE_BOOKS,
    PriceItem,
    PriceUnit,
    TradeCode,
    build_custom_price_book,
    compute_qto_and_boq,
    estimate_construction_cost,
    export_boq_csv,
    generate_construction_schedule,
    get_builtin_price_book,
    list_material_catalog,
    optimize_budget,
)
from archon_construction.scheduler import _RawTask, _topological_order


def _sample_two_room_house(*, pitched_roof: bool = True, tall_ceiling: bool = False) -> BuildingModel:
    """Build a deterministic 10 m x 8 m residence with explicit slab, roof, rooms, openings, structure."""
    site_id = new_id(EntityKind.SITE)
    plot_id = new_id(EntityKind.PLOT)
    bld_id = new_id(EntityKind.BUILDING)
    lv0_id = new_id(EntityKind.LEVEL)
    lv1_id = new_id(EntityKind.LEVEL)

    j0 = WallJoint(id=new_id(EntityKind.WALL_JOINT), level_id=lv0_id, position=Point2D(x=0, y=0))
    j1 = WallJoint(id=new_id(EntityKind.WALL_JOINT), level_id=lv0_id, position=Point2D(x=10000, y=0))
    j2 = WallJoint(id=new_id(EntityKind.WALL_JOINT), level_id=lv0_id, position=Point2D(x=10000, y=8000))
    j3 = WallJoint(id=new_id(EntityKind.WALL_JOINT), level_id=lv0_id, position=Point2D(x=0, y=8000))
    j4 = WallJoint(id=new_id(EntityKind.WALL_JOINT), level_id=lv0_id, position=Point2D(x=6000, y=0))
    j5 = WallJoint(id=new_id(EntityKind.WALL_JOINT), level_id=lv0_id, position=Point2D(x=6000, y=8000))

    wall_h = 3400 if tall_ceiling else 3000
    w_s1 = Wall(
        id=new_id(EntityKind.WALL),
        level_id=lv0_id,
        start_joint_id=j0.id,
        end_joint_id=j4.id,
        kind=WallKind.EXTERIOR,
        thickness_mm=250,
    )
    w_s2 = Wall(
        id=new_id(EntityKind.WALL),
        level_id=lv0_id,
        start_joint_id=j4.id,
        end_joint_id=j1.id,
        kind=WallKind.EXTERIOR,
        thickness_mm=250,
    )
    w_e = Wall(
        id=new_id(EntityKind.WALL),
        level_id=lv0_id,
        start_joint_id=j1.id,
        end_joint_id=j2.id,
        kind=WallKind.EXTERIOR,
        thickness_mm=250,
    )
    w_n1 = Wall(
        id=new_id(EntityKind.WALL),
        level_id=lv0_id,
        start_joint_id=j2.id,
        end_joint_id=j5.id,
        kind=WallKind.EXTERIOR,
        thickness_mm=250,
    )
    w_n2 = Wall(
        id=new_id(EntityKind.WALL),
        level_id=lv0_id,
        start_joint_id=j5.id,
        end_joint_id=j3.id,
        kind=WallKind.EXTERIOR,
        thickness_mm=250,
    )
    w_w = Wall(
        id=new_id(EntityKind.WALL),
        level_id=lv0_id,
        start_joint_id=j3.id,
        end_joint_id=j0.id,
        kind=WallKind.EXTERIOR,
        thickness_mm=250,
    )
    w_int = Wall(
        id=new_id(EntityKind.WALL),
        level_id=lv0_id,
        start_joint_id=j4.id,
        end_joint_id=j5.id,
        kind=WallKind.INTERIOR,
        thickness_mm=150,
        is_load_bearing=False,
    )

    d_ext = Door(
        id=new_id(EntityKind.DOOR),
        wall_id=w_s1.id,
        center_offset_mm=1800,
        width_mm=1000,
        height_mm=2100,
        kind=DoorKind.SINGLE_SWING,
    )
    d_int = Door(
        id=new_id(EntityKind.DOOR),
        wall_id=w_int.id,
        center_offset_mm=4000,
        width_mm=900,
        height_mm=2100,
        kind=DoorKind.SINGLE_SWING,
    )
    win1 = Window(
        id=new_id(EntityKind.WINDOW),
        wall_id=w_s1.id,
        center_offset_mm=4200,
        width_mm=2000,
        height_mm=1500,
        kind=WindowKind.CASEMENT,
    )
    win2 = Window(
        id=new_id(EntityKind.WINDOW),
        wall_id=w_e.id,
        center_offset_mm=4000,
        width_mm=2400,
        height_mm=1500,
        kind=WindowKind.CASEMENT,
    )
    win3 = Window(
        id=new_id(EntityKind.WINDOW),
        wall_id=w_n2.id,
        center_offset_mm=3000,
        width_mm=2000,
        height_mm=1500,
        kind=WindowKind.CASEMENT,
    )
    win4 = Window(
        id=new_id(EntityKind.WINDOW),
        wall_id=w_w.id,
        center_offset_mm=4000,
        width_mm=1800,
        height_mm=1500,
        kind=WindowKind.FIXED,
    )

    rm_living = Room(
        id=new_id(EntityKind.ROOM),
        level_id=lv0_id,
        name="Living Hall",
        function=RoomFunction.LIVING,
        boundary_mode=RoomBoundaryMode.WALLS,
        anchor=Point2D(x=3000, y=4000),
    )
    rm_bath = Room(
        id=new_id(EntityKind.ROOM),
        level_id=lv0_id,
        name="Kitchen & Bath",
        function=RoomFunction.KITCHEN,
        boundary_mode=RoomBoundaryMode.WALLS,
        anchor=Point2D(x=8000, y=4000),
    )

    footprint = Polygon2D(
        outer=[
            Point2D(x=0, y=0),
            Point2D(x=10000, y=0),
            Point2D(x=10000, y=8000),
            Point2D(x=0, y=8000),
        ]
    )
    slab = Slab(
        id=new_id(EntityKind.SLAB),
        level_id=lv0_id,
        kind=SlabKind.FLOOR,
        boundary=footprint,
        thickness_mm=180,
    )
    col = Column(
        id=new_id(EntityKind.COLUMN),
        level_id=lv0_id,
        position=Point2D(x=6000, y=4000),
        profile=RectProfile(width_mm=300, depth_mm=300),
    )
    beam = Beam(
        id=new_id(EntityKind.BEAM),
        level_id=lv0_id,
        start=Point2D(x=0, y=4000),
        end=Point2D(x=10000, y=4000),
        width_mm=250,
        depth_mm=400,
    )
    stair = Staircase(
        id=new_id(EntityKind.STAIRCASE),
        base_level_id=lv0_id,
        top_level_id=lv1_id,
        kind=StairKind.STRAIGHT,
        walkline=Polyline2D(points=[Point2D(x=1000, y=1000), Point2D(x=4000, y=1000)]),
        width_mm=1000,
        riser_count=16,
        tread_depth_mm=280,
    )
    roof = Roof(
        id=new_id(EntityKind.ROOF),
        level_id=lv0_id,
        kind=RoofKind.GABLE if pitched_roof else RoofKind.FLAT,
        boundary=footprint,
        slope_deg=25.0 if pitched_roof else 0.0,
        ridge_direction_deg=0.0 if pitched_roof else None,
        overhang_mm=500,
        thickness_mm=220,
    )

    return BuildingModel(
        model_id=new_id(EntityKind.MODEL),
        project_id="prj_test_construction",
        revision=4,
        metadata=ModelMetadata(name="Construction Reference Villa"),
        site=Site(
            id=site_id,
            name="Test Site",
            plot=Plot(
                id=plot_id,
                boundary=Polygon2D(
                    outer=[
                        Point2D(x=-2000, y=-2000),
                        Point2D(x=14000, y=-2000),
                        Point2D(x=14000, y=12000),
                        Point2D(x=-2000, y=12000),
                    ]
                ),
            ),
        ),
        buildings={bld_id: Building(id=bld_id, site_id=site_id, name="Main", use=BuildingUse.RESIDENTIAL)},
        levels={
            lv0_id: Level(
                id=lv0_id,
                building_id=bld_id,
                name="Ground Floor",
                index=0,
                elevation_mm=0,
                height_mm=wall_h + 200,
                default_wall_height_mm=wall_h,
            ),
            lv1_id: Level(
                id=lv1_id,
                building_id=bld_id,
                name="First Floor",
                index=1,
                elevation_mm=wall_h + 200,
                height_mm=3000,
                default_wall_height_mm=2800,
            ),
        },
        wall_joints={j.id: j for j in (j0, j1, j2, j3, j4, j5)},
        walls={w.id: w for w in (w_s1, w_s2, w_e, w_n1, w_n2, w_w, w_int)},
        doors={d.id: d for d in (d_ext, d_int)},
        windows={w.id: w for w in (win1, win2, win3, win4)},
        rooms={r.id: r for r in (rm_living, rm_bath)},
        slabs={slab.id: slab},
        columns={col.id: col},
        beams={beam.id: beam},
        staircases={stair.id: stair},
        roofs={roof.id: roof},
    )


def test_qto_subtracts_openings_and_computes_deterministic_quantities() -> None:
    model = _sample_two_room_house()
    pb = get_builtin_price_book("US-NAT")
    qto_a, lines_a = compute_qto_and_boq(model, pb)
    qto_b, lines_b = compute_qto_and_boq(model, pb)

    # Exact determinism
    assert qto_a == qto_b
    assert lines_a == lines_b

    # Exterior perimeter = 36 m, height = 3.0 m -> gross = 108.0 m²
    assert qto_a.exterior_wall_gross_area_m2 == pytest.approx(108.0, abs=0.1)
    # Subtract 1 exterior door (2.1 m²) + 4 windows (3.0 + 3.6 + 3.0 + 2.7 = 12.3 m²) = 14.4 m²
    assert qto_a.exterior_wall_net_area_m2 == pytest.approx(93.6, abs=0.1)
    # Interior wall = 8 m * 3 m = 24 m² minus 1 interior door (0.9 * 2.1 = 1.89 m²) = 22.11 m²
    assert qto_a.interior_wall_net_area_m2 == pytest.approx(22.11, abs=0.1)
    # Slab = 10 * 8 = 80 m², thickness 0.18 m -> 14.4 m³
    assert qto_a.slab_area_m2 == pytest.approx(80.0, abs=0.1)
    assert qto_a.slab_volume_m3 == pytest.approx(14.4, abs=0.1)
    # Pitched roof (25 deg + 0.5 m overhang around 36 m perimeter) > flat footprint
    assert qto_a.roof_area_m2 > 100.0
    assert qto_a.door_count == 2
    assert qto_a.window_count == 4
    assert qto_a.wet_room_count == 1
    assert qto_a.staircase_count == 1
    assert len(lines_a) >= 12


def test_material_database_and_regional_price_books_and_custom_overrides() -> None:
    all_mats = list_material_catalog()
    assert len(all_mats) >= 18
    concrete_mats = list_material_catalog(category="concrete")
    assert len(concrete_mats) >= 3
    tile_mats = list_material_catalog(query="porcelain")
    assert len(tile_mats) == 1

    # Verify all 6 built-in regions exist with expected currencies
    assert {"US-NAT", "US-CA", "EU-DE", "UK-LON", "IN-BLR", "AE-DXB"} <= set(BUILTIN_PRICE_BOOKS)
    with pytest.raises(KeyError):
        get_builtin_price_book("ZZ-UNKNOWN")

    model = _sample_two_room_house()
    est_nat = estimate_construction_cost(model, region_code="US-NAT")
    est_ca = estimate_construction_cost(model, region_code="US-CA")
    est_inr = estimate_construction_cost(model, region_code="IN-BLR")

    assert est_nat.advisory_only is True
    assert est_ca.estimated_mid > est_nat.estimated_mid  # California multipliers > US National
    assert est_inr.currency == "INR"
    assert est_nat.estimated_low < est_nat.estimated_mid < est_nat.estimated_high
    assert est_nat.direct_subtotal == pytest.approx(
        est_nat.direct_material_cost + est_nat.direct_labor_cost, abs=0.05
    )
    assert sum(t.total_cost for t in est_nat.trade_breakdown) == pytest.approx(
        est_nat.direct_subtotal, abs=0.1
    )

    # Custom org price book with multiplier & explicit item rate override
    custom_pb = build_custom_price_book(
        code="ORG-TX",
        name="Austin Custom 2026",
        region_code="US-TX",
        currency="USD",
        base_region_code="US-NAT",
        material_multiplier=0.95,
        labor_multiplier=0.90,
        overrides=[
            PriceItem(
                item_code="04-WALL-EXT",
                trade=TradeCode.MASONRY_WALLS,
                description="Custom Insulated CMU Block",
                unit=PriceUnit.M2,
                material_rate=80.0,
                labor_rate=60.0,
                waste_factor_pct=5.0,
                embodied_carbon_kg_per_unit=55.0,
            )
        ],
    )
    est_custom = estimate_construction_cost(model, price_book=custom_pb)
    assert est_custom.price_book_code == "ORG-TX"
    assert est_custom.estimated_mid < est_nat.estimated_mid
    ext_line = next(ln for ln in est_custom.lines if ln.item_code == "04-WALL-EXT")
    assert ext_line.unit_rate == 140.0

    # Verify RFC-4180 CSV export parses cleanly and includes totals
    csv_text = export_boq_csv(est_nat)
    rows = list(csv.reader(io.StringIO(csv_text)))
    assert rows[0][0] == "Line"
    assert any("Estimated Mid Total" in cell for row in rows for cell in row)


def test_budget_optimization_identifies_model_grounded_savings() -> None:
    model = _sample_two_room_house(pitched_roof=True, tall_ceiling=True)
    est = estimate_construction_cost(model, region_code="US-NAT")
    target = round(est.estimated_mid * 0.90, 2)

    ve = optimize_budget(model, target_budget=target, region_code="US-NAT")
    assert ve.advisory_only is True
    assert ve.current_mid_cost == est.estimated_mid
    assert ve.budget_gap > 0
    option_ids = {o.option_id for o in ve.options}
    assert "ve_lightweight_partitions" in option_ids
    assert "ve_roof_geometry" in option_ids
    assert "ve_floor_finishes" in option_ids
    assert "ve_ceiling_height" in option_ids
    assert ve.total_identified_savings > 0
    assert ve.projected_optimized_cost < ve.current_mid_cost
    # Options sorted descending by estimated_savings
    savings_list = [o.estimated_savings for o in ve.options]
    assert savings_list == sorted(savings_list, reverse=True)


def test_cpm_schedule_solves_critical_path_and_rejects_cycles() -> None:
    model = _sample_two_room_house()
    pb = get_builtin_price_book("US-NAT")
    qto, lines = compute_qto_and_boq(model, pb)

    # Start on a Saturday -> must roll forward to Monday 2026-02-02
    sched = generate_construction_schedule(model, qto=qto, lines=lines, start_date=date(2026, 1, 31))
    assert sched.advisory_only is True
    assert sched.start_date == date(2026, 2, 2)
    assert sched.start_date.weekday() == 0
    assert sched.total_working_days >= 30
    assert sched.total_calendar_days >= sched.total_working_days
    assert len(sched.critical_path_task_ids) >= 5

    by_id = {t.task_id: t for t in sched.tasks}
    for task in sched.tasks:
        assert task.early_finish_day == task.early_start_day + task.duration_days
        assert task.late_finish_day == task.late_start_day + task.duration_days
        assert task.total_float_days == task.late_start_day - task.early_start_day
        assert task.is_critical == (task.total_float_days == 0)
        assert task.start_date.weekday() < 5
        assert task.end_date.weekday() < 5
        for pred in task.predecessors:
            assert task.early_start_day >= by_id[pred].early_finish_day

    # Verify cycle detection in topological sort
    cyclic = [
        _RawTask("A", "1", "A", TradeCode.GENERAL, None, ("B",), 2, 2, ""),
        _RawTask("B", "2", "B", TradeCode.GENERAL, None, ("A",), 2, 2, ""),
    ]
    with pytest.raises(ValueError, match="Cycle"):
        _topological_order(cyclic)
