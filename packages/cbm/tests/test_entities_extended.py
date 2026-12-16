from __future__ import annotations

from typing import Any

import pytest
from pydantic import ValidationError

from archon_cbm import BuildingModel, EntityKind, IssueCode, validate_integrity
from archon_cbm.entities import Roof, RoofKind
from archon_cbm.primitives import Polygon2D
from factories import IDS, fid, jid, make_two_room_house, pt

SQUARE = Polygon2D.from_coords([(0, 0), (4000, 0), (4000, 4000), (0, 4000)])


def _with_first_floor(data: dict[str, Any]) -> str:
    first_id = fid(EntityKind.LEVEL, 1)
    data["levels"][first_id] = {
        **data["levels"][IDS["ground"]],
        "id": first_id,
        "name": "First",
        "index": 1,
        "elevation_mm": 3200,
    }
    return first_id


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"kind": RoofKind.FLAT, "slope_deg": 10.0}, "flat roofs"),
        ({"kind": RoofKind.HIP, "slope_deg": 0.0}, "need slope_deg"),
        ({"kind": RoofKind.GABLE, "slope_deg": 30.0}, "ridge_direction_deg"),
    ],
)
def test_roof_kind_rules(kwargs: dict[str, Any], message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        Roof(id=fid(EntityKind.ROOF, 1), level_id=IDS["ground"], boundary=SQUARE, thickness_mm=150, **kwargs)


def test_valid_pitched_roof() -> None:
    roof = Roof(
        id=fid(EntityKind.ROOF, 1),
        level_id=IDS["ground"],
        kind=RoofKind.GABLE,
        boundary=SQUARE,
        slope_deg=30.0,
        ridge_direction_deg=90.0,
        thickness_mm=150,
    )
    assert roof.overhang_mm == 0


def test_furniture_room_on_other_level() -> None:
    data = make_two_room_house().model_dump(mode="json")
    first_id = _with_first_floor(data)
    fur_id = fid(EntityKind.FURNITURE, 1)
    data["furniture"][fur_id] = {
        "id": fur_id,
        "level_id": first_id,
        "room_id": IDS["bedroom"],
        "catalog_key": "bed.queen",
        "position": pt(7500, 4000).model_dump(),
        "size": {"width_mm": 1600, "depth_mm": 2000, "height_mm": 500},
    }
    report = validate_integrity(BuildingModel.model_validate(data))
    assert any(i.code is IssueCode.LEVEL_MISMATCH and i.entity_id == fur_id for i in report.errors)


def test_dimension_joint_anchor_checks() -> None:
    data = make_two_room_house().model_dump(mode="json")
    first_id = _with_first_floor(data)
    dim_id = fid(EntityKind.DIMENSION, 1)
    data["dimensions"][dim_id] = {
        "id": dim_id,
        "level_id": first_id,
        "start": {"kind": "joint", "joint_id": jid(1)},
        "end": {"kind": "joint", "joint_id": fid(EntityKind.WALL_JOINT, 99)},
    }
    report = validate_integrity(BuildingModel.model_validate(data))
    dim_codes = {i.code for i in report.errors if i.entity_id == dim_id}
    assert dim_codes == {IssueCode.LEVEL_MISMATCH, IssueCode.REF_MISSING}


def test_stair_between_buildings_and_cross_level_adjacency() -> None:
    data = make_two_room_house().model_dump(mode="json")
    other_building = fid(EntityKind.BUILDING, 2)
    data["buildings"][other_building] = {**data["buildings"][IDS["building"]], "id": other_building}
    first_id = _with_first_floor(data)
    data["levels"][first_id]["building_id"] = other_building
    stair_id = fid(EntityKind.STAIRCASE, 1)
    data["staircases"][stair_id] = {
        "id": stair_id,
        "base_level_id": IDS["ground"],
        "top_level_id": first_id,
        "kind": "straight",
        "walkline": {"points": [{"x": 2500, "y": 3500}, {"x": 2500, "y": 7000}]},
        "width_mm": 1000,
        "riser_count": 18,
        "tread_depth_mm": 250,
    }
    room_id = fid(EntityKind.ROOM, 3)
    data["rooms"][room_id] = {
        "id": room_id,
        "level_id": first_id,
        "name": "Upper",
        "function": "study",
        "boundary_mode": "manual",
        "boundary": SQUARE.model_dump(),
    }
    cst_id = fid(EntityKind.CONSTRAINT, 2)
    data["constraints"][cst_id] = {
        "id": cst_id,
        "kind": "adjacency",
        "room_a_id": IDS["living"],
        "room_b_id": room_id,
        "relation": "connected",
    }
    report = validate_integrity(BuildingModel.model_validate(data))
    assert any(i.code is IssueCode.BUILDING_MISMATCH and i.entity_id == stair_id for i in report.errors)
    assert any(i.code is IssueCode.LEVEL_MISMATCH and i.entity_id == cst_id for i in report.warnings)


def test_room_area_constraint_bounds() -> None:
    data = make_two_room_house().model_dump(mode="json")
    data["constraints"][IDS["cst_bed_area"]].update(min_mm2=10, max_mm2=5)
    with pytest.raises(ValidationError, match="min_mm2 must be <= max_mm2"):
        BuildingModel.model_validate(data)
    data["constraints"][IDS["cst_bed_area"]].update(min_mm2=None, max_mm2=None, target_mm2=None)
    with pytest.raises(ValidationError, match="at least one"):
        BuildingModel.model_validate(data)


def test_manual_room_must_not_lack_boundary() -> None:
    data = make_two_room_house().model_dump(mode="json")
    data["rooms"][IDS["living"]].update(boundary_mode="manual", anchor=None)
    with pytest.raises(ValidationError, match="manual"):
        BuildingModel.model_validate(data)
