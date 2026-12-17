"""Phase 6 Intelligence Tests — Daylight, Ventilation, Energy, Rules, What-If, Optimizer & Extraction."""

from __future__ import annotations

import pytest

from archon_ai import (
    WhatIfScenario,
    count_prohibited_claims,
    evaluate_advisory_ruleset,
    extract_brief_deterministically,
    extract_plan_from_svg,
    generate_layout_candidates,
    optimize_model_performance,
    retrieve_relevant_memories,
    run_full_performance_analysis,
    simulate_what_if,
)
from archon_cbm import (
    BuildingModel,
    ChangeSet,
    apply_changeset,
    content_hash,
    invert_changeset,
)
from archon_cbm.entities import WindowKind
from archon_geometry import validate_geometry
from test_e1_tool_contracts import make_test_model


def _generated_house_model() -> tuple[BuildingModel, str]:
    base, lvl_id = make_test_model(width_mm=16_000, depth_mm=18_000)
    brief = extract_brief_deterministically("3 bedroom house with 2 bathrooms and study, 125 sqm")
    prop = generate_layout_candidates(base, level_id=lvl_id, brief=brief, num_candidates=1, base_seed=42)[0]
    house = apply_changeset(base, ChangeSet.model_validate(prop.changeset))
    return house, lvl_id


def test_phase6_daylight_ventilation_energy_and_advisory_rules() -> None:
    house, _lvl = _generated_house_model()
    full = run_full_performance_analysis(house)

    assert full.daylight.advisory_only is True
    assert len(full.daylight.rooms) == len(house.rooms)
    assert full.daylight.average_daylight_factor_pct > 0.0
    assert set(full.daylight.facade_wwr.keys()) == {"N", "E", "S", "W"}

    assert full.ventilation.advisory_only is True
    assert len(full.ventilation.rooms) == len(house.rooms)
    assert full.ventilation.cross_ventilated_ratio > 0.0

    assert full.energy.advisory_only is True
    assert full.energy.total_conditioned_area_m2 > 40.0
    assert full.energy.estimated_eui_kwh_m2_yr > 40.0
    assert len(full.energy.assumptions) >= 1

    assert full.advisory_compliance.advisory_only is True
    assert full.advisory_compliance.pass_count >= 5
    assert count_prohibited_claims(full.advisory_compliance.advisory_notice) == 0
    assert 0.0 <= full.overall_performance_score <= 100.0


def test_phase6_what_if_simulation_is_nondestructive_and_computes_exact_deltas() -> None:
    house, _lvl = _generated_house_model()
    orig_hash = content_hash(house)

    res = simulate_what_if(
        house,
        WhatIfScenario(
            name="High-Daylight Insulated Envelope",
            glazing_scale_pct=25.0,
            exterior_wall_thickness_delta_mm=100,
            true_north_deg=90.0,
            upgrade_windows_to_casement=True,
        ),
    )
    assert content_hash(house) == orig_hash  # Original model untouched!
    assert res.geometry_valid is True
    assert res.deltas.delta_daylight_factor_pct >= 0.0
    assert res.after.energy.envelope_u_value_w_m2k < res.before.energy.envelope_u_value_w_m2k
    assert res.deltas.delta_estimated_cost_usd > 0.0
    assert count_prohibited_claims(res.summary) == 0


def test_phase6_local_search_optimizer_improves_underlit_and_narrow_egress_model() -> None:
    house, lvl_id = _generated_house_model()
    # Degrade one window to FIXED + tiny 500mm width and one door to narrow 700mm width
    data = house.model_dump(mode="json")
    first_win = next(iter(data["windows"]))
    data["windows"][first_win]["kind"] = WindowKind.FIXED.value
    data["windows"][first_win]["width_mm"] = 500
    first_door = next(iter(data["doors"]))
    data["doors"][first_door]["width_mm"] = 700
    degraded = BuildingModel.model_validate(data)

    before_rules = evaluate_advisory_ruleset(degraded)
    assert any(f.rule_id == "RES-EGRESS-01" and f.status == "advisory_fail" for f in before_rules.findings)

    prop = optimize_model_performance(degraded, level_id=lvl_id)
    assert prop.metrics.geometry_valid is True

    cs = ChangeSet.model_validate(prop.changeset)
    improved = apply_changeset(degraded, cs)
    assert validate_geometry(improved).ok
    assert improved.windows[first_win].kind is WindowKind.CASEMENT
    assert improved.windows[first_win].width_mm > 500
    assert improved.doors[first_door].width_mm >= 800

    # Exact undo restores degraded content hash
    assert content_hash(
        apply_changeset(improved, invert_changeset(cs, changeset_id="u-opt"))
    ) == content_hash(degraded)


def test_phase6_memory_retrieval_and_multimodal_svg_extraction() -> None:
    memories = [
        {
            "id": "m1",
            "kind": "preference",
            "content": "Prefer oak hardwood floors in living area",
            "tags": ["oak", "living"],
        },
        {
            "id": "m2",
            "kind": "constraint",
            "content": "Maximize south daylight in study room",
            "tags": ["daylight", "study"],
        },
        {"id": "m3", "kind": "material", "content": "Charcoal slate roof finish", "tags": ["roof", "slate"]},
    ]
    top = retrieve_relevant_memories(memories, "Improve daylight in the study", top_k=2)
    assert top[0]["id"] == "m2"

    base, lvl_id = make_test_model(width_mm=16_000, depth_mm=16_000)
    svg = """<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="800">
      <rect x="0" y="0" width="600" height="400" data-name="Living Room" />
      <rect x="600" y="0" width="400" height="400" data-name="Kitchen" />
      <rect x="0" y="400" width="600" height="400" data-name="Master Bedroom" />
      <rect x="600" y="400" width="400" height="400" data-name="Bathroom 1" />
    </svg>"""
    extracted = extract_plan_from_svg(base, level_id=lvl_id, svg_content=svg, source_filename="sketch.svg")
    assert extracted.requires_human_confirmation is True
    assert extracted.confidence >= 0.85
    assert len(extracted.extracted_rooms) == 4
    assert extracted.proposal.metrics.geometry_valid is True

    applied = apply_changeset(base, ChangeSet.model_validate(extracted.proposal.changeset))
    assert validate_geometry(applied).ok
    assert len(applied.rooms) == 4

    # Invalid / empty SVG fails loudly instead of fabricating rooms
    with pytest.raises(ValueError, match="No rectangular"):
        extract_plan_from_svg(base, level_id=lvl_id, svg_content="<svg></svg>", source_filename="empty.svg")
