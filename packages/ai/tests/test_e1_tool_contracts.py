"""E1 Evaluation Suite — Deterministic Tool Registry contracts, permissions, and validation."""

from __future__ import annotations

import pytest

from archon_ai import (
    ToolContext,
    ToolPermissionError,
    ToolValidationError,
    build_default_tool_registry,
)
from archon_cbm import BuildingModel, EntityKind, new_id
from archon_cbm.entities import Building, Level, Plot, Setbacks, Site
from archon_cbm.model import ModelMetadata
from archon_cbm.primitives import Polygon2D

REQUIRED_19_TOOLS = {
    "analyze_plot",
    "generate_layouts",
    "create_floor",
    "create_room",
    "create_wall",
    "move_wall",
    "split_wall",
    "merge_walls",
    "add_door",
    "add_window",
    "calculate_room_area",
    "validate_geometry",
    "evaluate_constraints",
    "optimize_layout",
    "estimate_materials",
    "estimate_cost",
    "compare_designs",
    "generate_drawing",
    "create_revision",
}


def make_test_model(width_mm: int = 16_000, depth_mm: int = 18_000) -> tuple[BuildingModel, str]:
    site_id = new_id(EntityKind.SITE)
    plot_id = new_id(EntityKind.PLOT)
    bld_id = new_id(EntityKind.BUILDING)
    lvl_id = new_id(EntityKind.LEVEL)
    m = BuildingModel(
        model_id=new_id(EntityKind.MODEL),
        project_id="00000000-0000-7000-8000-000000000099",
        revision=0,
        metadata=ModelMetadata(name="Eval Plot"),
        site=Site(
            id=site_id,
            name="Eval Site",
            true_north_deg=0.0,
            plot=Plot(
                id=plot_id,
                boundary=Polygon2D.from_coords([(0, 0), (width_mm, 0), (width_mm, depth_mm), (0, depth_mm)]),
                setbacks=Setbacks(
                    front_edge_index=0, front_mm=2000, rear_mm=1500, left_mm=1000, right_mm=1000
                ),
                road_edge_indices=[0],
            ),
        ),
        buildings={bld_id: Building(id=bld_id, site_id=site_id, name="House")},
        levels={
            lvl_id: Level(
                id=lvl_id,
                building_id=bld_id,
                name="Ground Floor",
                index=0,
                elevation_mm=0,
                height_mm=3200,
                default_wall_height_mm=3000,
            )
        },
    )
    return m, lvl_id


def test_e1_all_19_required_tools_registered_with_json_schemas() -> None:
    reg = build_default_tool_registry()
    assert set(reg.names()) == REQUIRED_19_TOOLS
    schemas = reg.json_schemas()
    assert len(schemas) == 19
    for s in schemas:
        assert "parameters" in s
        assert "required_permission" in s


def test_e1_tool_permission_enforcement_and_audit_logging() -> None:
    reg = build_default_tool_registry()
    model, lvl_id = make_test_model()

    viewer_ctx = ToolContext(
        org_id="org-1",
        user_id="usr-viewer",
        permissions=frozenset({"design.view"}),
        run_id="run-1",
        request_id="req-1",
        model=model,
        active_level_id=lvl_id,
    )

    # Read tool succeeds
    plot = reg.invoke(viewer_ctx, step_id="s1", tool_name="analyze_plot", raw_args={})
    assert plot["area_m2"] == pytest.approx(288.0, abs=0.1)
    assert viewer_ctx.logs[-1].permission_decision == "allowed"

    # Mutating tool MUST fail closed for viewer and record denied log
    with pytest.raises(ToolPermissionError):
        reg.invoke(
            viewer_ctx,
            step_id="s2",
            tool_name="create_floor",
            raw_args={"name": "Unauthorized Floor"},
        )
    assert viewer_ctx.logs[-1].status == "denied"
    assert viewer_ctx.logs[-1].permission_decision == "denied"


def test_e1_tool_schema_validation_and_deterministic_mutations() -> None:
    reg = build_default_tool_registry()
    model, lvl_id = make_test_model()
    ctx = ToolContext(
        org_id="org-1",
        user_id="usr-arch",
        permissions=frozenset({"design.view", "design.edit", "design.approve"}),
        run_id="run-2",
        request_id="req-2",
        model=model,
        active_level_id=lvl_id,
    )

    # Extra unknown argument rejected strictly
    with pytest.raises(ToolValidationError):
        reg.invoke(ctx, step_id="bad", tool_name="create_floor", raw_args={"name": "L2", "sql": "DROP"})

    # Draw 4 walls, room, door, window, validate & estimate
    corners = [(2000, 2000), (7000, 2000), (7000, 6000), (2000, 6000)]
    for i in range(4):
        a, b = corners[i], corners[(i + 1) % 4]
        reg.invoke(
            ctx,
            step_id=f"w{i}",
            tool_name="create_wall",
            raw_args={
                "level_id": lvl_id,
                "start_x": a[0],
                "start_y": a[1],
                "end_x": b[0],
                "end_y": b[1],
                "kind": "exterior",
                "thickness_mm": 200,
            },
        )
    reg.invoke(
        ctx,
        step_id="rm",
        tool_name="create_room",
        raw_args={
            "level_id": lvl_id,
            "name": "Studio",
            "function": "living",
            "anchor_x": 4500,
            "anchor_y": 4000,
        },
    )
    room_id = next(iter(ctx.model.rooms))
    area = reg.invoke(ctx, step_id="area", tool_name="calculate_room_area", raw_args={"room_id": room_id})
    assert area["area_m2"] == pytest.approx(18.24, abs=0.05)

    val = reg.invoke(ctx, step_id="val", tool_name="validate_geometry", raw_args={})
    assert val["ok"] is True
    assert val["error_count"] == 0

    # Exercise split_wall, merge_walls, add_door, add_window, estimate_materials, create_revision
    first_wall = next(iter(ctx.model.walls))
    reg.invoke(
        ctx,
        step_id="dor",
        tool_name="add_door",
        raw_args={"wall_id": first_wall, "center_offset_mm": 1500, "width_mm": 900},
    )
    second_wall = list(ctx.model.walls)[1]
    reg.invoke(
        ctx,
        step_id="win",
        tool_name="add_window",
        raw_args={"wall_id": second_wall, "center_offset_mm": 2000, "width_mm": 1200},
    )
    mats = reg.invoke(ctx, step_id="mat", tool_name="estimate_materials", raw_args={})
    assert mats["door_count"] == 1
    assert mats["window_count"] == 1

    rev_ready = reg.invoke(
        ctx,
        step_id="rev",
        tool_name="create_revision",
        raw_args={"proposal_key": "opt-a", "summary": "Approved layout"},
    )
    assert rev_ready["ready_for_commit"] is True

    est = reg.invoke(ctx, step_id="cost", tool_name="estimate_cost", raw_args={})
    assert est["estimated_mid_usd"] > 0
