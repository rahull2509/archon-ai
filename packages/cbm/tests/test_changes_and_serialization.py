from __future__ import annotations

import json
from pathlib import Path

import pytest

from archon_cbm import (
    BuildingModel,
    ChangeConflictError,
    ChangeSet,
    EntityKind,
    EntityOp,
    InvalidChangeError,
    StaleRevisionError,
    apply_changeset,
    content_hash,
    diff_models,
    from_json,
    invert_changeset,
    make_changeset,
    to_canonical_json,
    validate_integrity,
)
from archon_cbm.schema_export import build_schemas
from archon_cbm.schema_export import main as schema_main
from factories import IDS, fid, jid, make_empty_plot_model, make_two_room_house, wid

SCHEMA_DIR = Path(__file__).resolve().parents[1] / "schema"


def _move_joint(model: BuildingModel, joint_n: int, dx: int, dy: int) -> ChangeSet:
    joint = model.wall_joints[jid(joint_n)]
    before = joint.model_dump(mode="json")
    after = {**before, "position": {"x": joint.position.x + dx, "y": joint.position.y + dy}}
    return ChangeSet(
        changeset_id="cs-move",
        base_revision=model.revision,
        summary="move joint",
        command_type="move_joint",
        ops=[EntityOp(op="update", section="wall_joints", id=joint.id, before=before, after=after)],
    )


def test_apply_update_increments_revision_and_is_pure() -> None:
    m0 = make_two_room_house()
    m1 = apply_changeset(m0, _move_joint(m0, 4, 500, 0))
    assert m1.revision == m0.revision + 1
    assert m1.wall_joints[jid(4)].position.x == m0.wall_joints[jid(4)].position.x + 500
    assert m0.wall_joints[jid(4)].position.x == 2000 + 10000  # original untouched


def test_stale_revision_is_rejected() -> None:
    m0 = make_two_room_house()
    cs = _move_joint(m0, 4, 500, 0)
    m1 = apply_changeset(m0, cs)
    with pytest.raises(StaleRevisionError):
        apply_changeset(m1, cs)


def test_conflicting_before_state_is_rejected() -> None:
    m0 = make_two_room_house()
    cs = _move_joint(m0, 4, 500, 0)
    tampered = cs.model_copy(update={"base_revision": 0})
    other = apply_changeset(m0, _move_joint(m0, 4, 1, 0))
    tampered = ChangeSet(changeset_id="x", base_revision=other.revision, ops=cs.ops)
    with pytest.raises(ChangeConflictError):
        apply_changeset(other, tampered)


def test_add_existing_and_remove_missing_conflict() -> None:
    m0 = make_two_room_house()
    door = m0.doors[IDS["door"]].model_dump(mode="json")
    with pytest.raises(ChangeConflictError, match="already exists"):
        apply_changeset(
            m0,
            ChangeSet(
                changeset_id="a",
                base_revision=0,
                ops=[EntityOp(op="add", section="doors", id=IDS["door"], after=door)],
            ),
        )
    ghost = {**door, "id": fid(EntityKind.DOOR, 9)}
    with pytest.raises(ChangeConflictError, match="does not exist"):
        apply_changeset(
            m0,
            ChangeSet(
                changeset_id="r",
                base_revision=0,
                ops=[EntityOp(op="remove", section="doors", id=ghost["id"], before=ghost)],
            ),
        )


def test_entity_op_validates_entity_shape_and_id() -> None:
    with pytest.raises(ValueError, match="width_mm"):
        EntityOp(
            op="add",
            section="doors",
            id=IDS["door"],
            after={
                "id": IDS["door"],
                "wall_id": wid(7),
                "center_offset_mm": 100,
                "width_mm": -1,
                "height_mm": 2100,
            },
        )
    door = make_two_room_house().doors[IDS["door"]].model_dump(mode="json")
    with pytest.raises(ValueError, match="does not match op id"):
        EntityOp(op="add", section="doors", id=fid(EntityKind.DOOR, 5), after=door)
    with pytest.raises(ValueError, match="only supports 'update'"):
        EntityOp(op="remove", section="site", id=IDS["site"], before={})


def test_entity_op_canonicalises_defaults() -> None:
    op = EntityOp(
        op="add",
        section="doors",
        id=IDS["door"],
        after={
            "id": IDS["door"],
            "wall_id": wid(7),
            "center_offset_mm": 4000,
            "width_mm": 900,
            "height_mm": 2100,
        },
    )
    assert op.after is not None
    assert op.after["kind"] == "single_swing"
    assert op.after["tags"] == []


def test_singleton_update_requires_matching_id() -> None:
    m0 = make_empty_plot_model()
    site = m0.site.model_dump(mode="json")
    renamed = {**site, "name": "Renamed"}
    with pytest.raises(InvalidChangeError):
        apply_changeset(
            m0,
            ChangeSet(
                changeset_id="s",
                base_revision=0,
                ops=[EntityOp(op="update", section="site", id=IDS["plot"], before=site, after=renamed)],
            ),
        )
    m1 = apply_changeset(
        m0,
        ChangeSet(
            changeset_id="s",
            base_revision=0,
            ops=[EntityOp(op="update", section="site", id=IDS["site"], before=site, after=renamed)],
        ),
    )
    assert m1.site.name == "Renamed"


def test_undo_restores_exact_content() -> None:
    m0 = make_two_room_house()
    cs = _move_joint(m0, 4, 500, 250)
    m1 = apply_changeset(m0, cs)
    m2 = apply_changeset(m1, invert_changeset(cs, changeset_id="undo-1"))
    assert m2.revision == 2
    assert content_hash(m2) == content_hash(m0)
    assert content_hash(m2, include_revision=True) != content_hash(m0, include_revision=True)


def test_diff_roundtrip_from_empty_plot_to_house() -> None:
    empty = make_empty_plot_model()
    house = make_two_room_house()
    cs = make_changeset(
        empty, house, changeset_id="gen-1", summary="AI candidate", command_type="generate_layout"
    )
    built = apply_changeset(empty, cs)
    assert content_hash(built) == content_hash(house)
    assert validate_integrity(built).ok
    # undo of a large multi-op change set
    undone = apply_changeset(built, invert_changeset(cs, changeset_id="undo-gen-1"))
    assert content_hash(undone) == content_hash(empty)


def test_diff_is_deterministic_and_minimal() -> None:
    m0 = make_two_room_house()
    m1 = apply_changeset(m0, _move_joint(m0, 4, 500, 0))
    ops = diff_models(m0, m1)
    assert [(o.op, o.section, o.id) for o in ops] == [("update", "wall_joints", jid(4))]
    assert diff_models(m0, m0) == []
    with pytest.raises(InvalidChangeError):
        make_changeset(m0, m0, changeset_id="noop")


def test_removal_that_breaks_references_is_detected_by_integrity() -> None:
    m0 = make_two_room_house()
    wall = m0.walls[wid(7)].model_dump(mode="json")
    m1 = apply_changeset(
        m0,
        ChangeSet(
            changeset_id="rm",
            base_revision=0,
            ops=[EntityOp(op="remove", section="walls", id=wid(7), before=wall)],
        ),
    )
    report = validate_integrity(m1)
    assert not report.ok
    assert any(i.entity_id == IDS["door"] for i in report.errors)


def test_canonical_json_roundtrip_and_stability() -> None:
    m = make_two_room_house()
    text = to_canonical_json(m)
    again = from_json(text)
    assert again == m
    assert to_canonical_json(again) == text
    assert json.loads(text)["units"] == "mm"
    assert content_hash(m).startswith("sha256:")


def test_committed_json_schema_is_up_to_date() -> None:
    assert schema_main(["--out", str(SCHEMA_DIR), "--check"]) == 0, (
        "Run: uv run python -m archon_cbm.schema_export --out packages/cbm/schema"
    )
    schemas = build_schemas()
    assert any(name.startswith("building-model-1.0.0") for name in schemas)
