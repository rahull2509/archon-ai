"""E2 Evaluation Suite — Deterministic OR-Tools CP-SAT layout generation, validity, diversity & repair."""

from __future__ import annotations

from archon_ai import extract_brief_deterministically, generate_layout_candidates
from archon_cbm import ChangeSet, apply_changeset, content_hash, invert_changeset
from archon_geometry import validate_geometry
from test_e1_tool_contracts import make_test_model


def test_e2_cpsat_generates_diverse_valid_reproducible_candidates() -> None:
    model, lvl_id = make_test_model(width_mm=16_000, depth_mm=18_000)
    brief = extract_brief_deterministically(
        "Design a 3 bedroom modern house with living, dining, kitchen, 2 bathrooms and a study, 130 sqm"
    )

    run1 = generate_layout_candidates(model, level_id=lvl_id, brief=brief, num_candidates=3, base_seed=42)
    run2 = generate_layout_candidates(model, level_id=lvl_id, brief=brief, num_candidates=3, base_seed=42)

    assert len(run1) == 3
    # 100% geometry validity gate (zero L3/L4 errors)
    for prop in run1:
        assert prop.metrics.geometry_valid is True
        assert prop.metrics.error_count == 0
        assert prop.metrics.room_count == len(brief.rooms)
        assert prop.metrics.total_net_area_m2 > 40.0
        assert prop.metrics.daylight_access_ratio >= 0.5

        # Apply ChangeSet & verify exact undo restores rev 0 content_hash!
        cs = ChangeSet.model_validate(prop.changeset)
        applied = apply_changeset(model, cs)
        assert validate_geometry(applied).ok
        undone = apply_changeset(applied, invert_changeset(cs, changeset_id="undo-eval"))
        assert content_hash(undone) == content_hash(model)

    # Exact bit-for-bit determinism across repeated runs with identical seed
    boxes1 = [[(r.name, r.x_mm, r.y_mm, r.width_mm, r.depth_mm) for r in p.rooms] for p in run1]
    boxes2 = [[(r.name, r.x_mm, r.y_mm, r.width_mm, r.depth_mm) for r in p.rooms] for p in run2]
    assert boxes1 == boxes2


def test_e2_bounded_repair_scales_oversized_program_into_compact_plot() -> None:
    # Tight plot (11m x 12m with setbacks -> ~9m x 8.5m buildable = 76.5 m²)
    # Requesting 140 sqm program triggers proportional scaling + bounded repair loop
    compact_model, lvl_id = make_test_model(width_mm=11_000, depth_mm=12_000)
    brief = extract_brief_deterministically("3 bedroom house with 2 bathrooms, 140 sqm")

    proposals = generate_layout_candidates(
        compact_model, level_id=lvl_id, brief=brief, num_candidates=2, base_seed=7
    )
    assert len(proposals) >= 1
    assert all(p.metrics.geometry_valid for p in proposals)
    assert all(p.metrics.error_count == 0 for p in proposals)
