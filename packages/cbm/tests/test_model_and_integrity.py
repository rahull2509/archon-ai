from __future__ import annotations

from typing import Any

import pytest
from pydantic import ValidationError

from archon_cbm import BuildingModel, EntityKind, IssueCode, Severity, validate_integrity
from factories import IDS, fid, jid, make_empty_plot_model, make_two_room_house, rebuild, wid


def _dump(model: BuildingModel) -> dict[str, Any]:
    return model.model_dump(mode="json")


# ------------------------------------------------------------------ document shape


def test_empty_plot_is_a_valid_model() -> None:
    model = make_empty_plot_model()
    report = validate_integrity(model)
    assert report.ok
    assert report.issues == []
    assert model.units == "mm"
    assert model.schema_version == "1.0.0"


def test_two_room_house_is_valid_without_warnings() -> None:
    report = validate_integrity(make_two_room_house())
    assert report.ok, report.issues
    assert report.issues == []


def test_collection_key_must_match_entity_id() -> None:
    data = _dump(make_two_room_house())
    wall = data["walls"].pop(wid(1))
    data["walls"][wid(99)] = wall
    with pytest.raises(ValidationError, match="does not match entity id"):
        BuildingModel.model_validate(data)


def test_id_prefix_must_match_collection() -> None:
    data = _dump(make_two_room_house())
    wall = data["walls"].pop(wid(1))
    bad_id = fid(EntityKind.ROOM, 77)
    wall["id"] = bad_id
    data["walls"][bad_id] = wall
    with pytest.raises(ValidationError, match="expected id prefix 'wal'"):
        BuildingModel.model_validate(data)


def test_unknown_fields_are_rejected() -> None:
    data = _dump(make_two_room_house())
    data["walls"][wid(1)]["colour"] = "red"
    with pytest.raises(ValidationError, match="Extra inputs"):
        BuildingModel.model_validate(data)


def test_units_are_fixed_to_millimetres() -> None:
    data = _dump(make_empty_plot_model())
    data["units"] = "m"
    with pytest.raises(ValidationError):
        BuildingModel.model_validate(data)


def test_room_modes_are_enforced() -> None:
    data = _dump(make_two_room_house())
    data["rooms"][IDS["living"]]["anchor"] = None
    with pytest.raises(ValidationError, match="anchor"):
        BuildingModel.model_validate(data)


def test_wall_needs_distinct_joints() -> None:
    data = _dump(make_two_room_house())
    data["walls"][wid(1)]["end_joint_id"] = jid(1)
    with pytest.raises(ValidationError, match="must differ"):
        BuildingModel.model_validate(data)


def test_plot_edge_index_range() -> None:
    data = _dump(make_empty_plot_model())
    data["site"]["plot"]["road_edge_indices"] = [4]
    with pytest.raises(ValidationError, match="out of range"):
        BuildingModel.model_validate(data)


# ------------------------------------------------------------------ integrity


def _codes(model: BuildingModel) -> set[IssueCode]:
    return validate_integrity(model).codes()


def test_missing_reference_is_reported() -> None:
    m = make_two_room_house()
    data = _dump(m)
    data["doors"][IDS["door"]]["wall_id"] = wid(42)
    report = validate_integrity(BuildingModel.model_validate(data))
    assert not report.ok
    assert [i.code for i in report.errors] == [IssueCode.REF_MISSING]
    assert report.errors[0].entity_id == IDS["door"]


def test_opening_out_of_bounds_and_overlap() -> None:
    data = _dump(make_two_room_house())
    # wall 2 is 5000 mm long; window centred at 4800 with width 1500 overruns the end
    data["windows"][IDS["window"]]["center_offset_mm"] = 4800
    report = validate_integrity(BuildingModel.model_validate(data))
    assert IssueCode.OPENING_OUT_OF_BOUNDS in report.codes()

    data = _dump(make_two_room_house())
    second = dict(data["windows"][IDS["window"]])
    second_id = fid(EntityKind.WINDOW, 2)
    second.update(id=second_id, center_offset_mm=3000)  # overlaps the window at 2500 +/- 750
    data["windows"][second_id] = second
    assert IssueCode.OPENING_OVERLAP in _codes(BuildingModel.model_validate(data))


def test_openings_may_touch_but_not_overlap() -> None:
    data = _dump(make_two_room_house())
    second = dict(data["windows"][IDS["window"]])
    second_id = fid(EntityKind.WINDOW, 2)
    second.update(id=second_id, center_offset_mm=1000, width_mm=500)  # [750, 1250] vs [1750, 3250]
    data["windows"][second_id] = second
    second2 = dict(second)
    third_id = fid(EntityKind.WINDOW, 3)
    second2.update(id=third_id, center_offset_mm=1500, width_mm=500)  # [1250, 1750] touches both
    data["windows"][third_id] = second2
    assert IssueCode.OPENING_OVERLAP not in _codes(BuildingModel.model_validate(data))


def test_opening_taller_than_wall() -> None:
    data = _dump(make_two_room_house())
    data["windows"][IDS["window"]]["height_mm"] = 2500  # sill 900 + 2500 > 3000
    assert IssueCode.OPENING_TOO_TALL in _codes(BuildingModel.model_validate(data))


def test_assembly_thickness_mismatch() -> None:
    data = _dump(make_two_room_house())
    data["walls"][wid(1)]["thickness_mm"] = 250
    assert IssueCode.ASSEMBLY_THICKNESS_MISMATCH in _codes(BuildingModel.model_validate(data))


def test_duplicate_wall_and_coincident_joint_and_orphan() -> None:
    m = make_two_room_house()
    data = _dump(m)
    dup = dict(data["walls"][wid(7)])
    dup.update(id=wid(8), start_joint_id=jid(5), end_joint_id=jid(2))  # reversed duplicate
    data["walls"][wid(8)] = dup
    extra = dict(data["wall_joints"][jid(1)])
    extra.update(id=jid(9))  # same position as joint 1, unused
    data["wall_joints"][jid(9)] = extra
    report = validate_integrity(BuildingModel.model_validate(data))
    codes = report.codes()
    assert {IssueCode.WALL_DUPLICATE, IssueCode.JOINT_COINCIDENT, IssueCode.JOINT_ORPHAN} <= codes
    orphan = next(i for i in report.issues if i.code is IssueCode.JOINT_ORPHAN)
    assert orphan.severity is Severity.WARNING


def test_zero_length_wall() -> None:
    data = _dump(make_two_room_house())
    # Move joint 2 onto joint 1's position via a second level-less trick is impossible; build directly.
    data["wall_joints"][jid(2)]["position"] = dict(data["wall_joints"][jid(1)]["position"])
    codes = _codes(BuildingModel.model_validate(data))
    assert IssueCode.WALL_ZERO_LENGTH in codes
    assert IssueCode.JOINT_COINCIDENT in codes


def test_wall_joint_on_other_level() -> None:
    m = make_two_room_house()
    data = _dump(m)
    first_id = fid(EntityKind.LEVEL, 1)
    data["levels"][first_id] = {
        **data["levels"][IDS["ground"]],
        "id": first_id,
        "name": "First",
        "index": 1,
        "elevation_mm": 3200,
    }
    data["wall_joints"][jid(1)]["level_id"] = first_id
    assert IssueCode.LEVEL_MISMATCH in _codes(BuildingModel.model_validate(data))


def test_level_index_and_elevation_order() -> None:
    m = make_two_room_house()
    data = _dump(m)
    dup_id = fid(EntityKind.LEVEL, 1)
    data["levels"][dup_id] = {**data["levels"][IDS["ground"]], "id": dup_id, "name": "Dup"}
    assert IssueCode.LEVEL_INDEX_DUPLICATE in _codes(BuildingModel.model_validate(data))

    data = _dump(m)
    up_id = fid(EntityKind.LEVEL, 2)
    data["levels"][up_id] = {
        **data["levels"][IDS["ground"]],
        "id": up_id,
        "name": "Up",
        "index": 1,
        "elevation_mm": -100,
    }
    assert IssueCode.LEVEL_ELEVATION_ORDER in _codes(BuildingModel.model_validate(data))


def test_staircase_must_go_up() -> None:
    m = make_two_room_house()
    data = _dump(m)
    first_id = fid(EntityKind.LEVEL, 1)
    data["levels"][first_id] = {
        **data["levels"][IDS["ground"]],
        "id": first_id,
        "name": "First",
        "index": 1,
        "elevation_mm": 3200,
    }
    stair_id = fid(EntityKind.STAIRCASE, 1)
    stair = {
        "id": stair_id,
        "base_level_id": first_id,  # reversed: base above top
        "top_level_id": IDS["ground"],
        "kind": "straight",
        "walkline": {"points": [{"x": 2500, "y": 3500}, {"x": 2500, "y": 7000}]},
        "width_mm": 1000,
        "riser_count": 18,
        "tread_depth_mm": 250,
    }
    data["staircases"][stair_id] = stair
    assert IssueCode.STAIR_ELEVATION in _codes(BuildingModel.model_validate(data))


def test_constraint_reference_checked() -> None:
    m = make_two_room_house()
    data = _dump(m)
    del data["rooms"][IDS["bedroom"]]
    report = validate_integrity(BuildingModel.model_validate(data))
    assert any(i.code is IssueCode.REF_MISSING and i.entity_id == IDS["cst_bed_area"] for i in report.errors)


def test_report_is_deterministic_regardless_of_insertion_order() -> None:
    data = _dump(make_two_room_house())
    data["doors"][IDS["door"]]["wall_id"] = wid(42)
    data["windows"][IDS["window"]]["wall_id"] = wid(43)
    a = BuildingModel.model_validate(data)
    data["walls"] = dict(reversed(list(data["walls"].items())))
    data["windows"], data["doors"] = data["windows"], data["doors"]
    b = BuildingModel.model_validate(data)
    assert validate_integrity(a).issues == validate_integrity(b).issues


def test_rebuild_helper_validates() -> None:
    m = make_two_room_house()
    with pytest.raises(ValidationError):
        rebuild(m, units="ft")
