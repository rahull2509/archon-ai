from __future__ import annotations

import pytest

from archon_cbm import EntityKind, is_entity_id, kind_of, new_id, new_ulid


def test_ulid_format_and_length() -> None:
    value = new_ulid()
    assert len(value) == 26
    assert set(value) <= set("0123456789ABCDEFGHJKMNPQRSTVWXYZ")


def test_ulid_is_deterministic_with_inputs() -> None:
    a = new_ulid(timestamp_ms=123, randomness=b"\x00" * 9 + b"\x01")
    b = new_ulid(timestamp_ms=123, randomness=b"\x00" * 9 + b"\x01")
    assert a == b
    assert a == "000000003V0000000000000001"


def test_ulid_sorts_by_timestamp() -> None:
    early = new_ulid(timestamp_ms=1_000, randomness=b"\xff" * 10)
    late = new_ulid(timestamp_ms=1_001, randomness=b"\x00" * 10)
    assert early < late


@pytest.mark.parametrize("kind", list(EntityKind))
def test_new_id_roundtrips_kind(kind: EntityKind) -> None:
    eid = new_id(kind)
    assert is_entity_id(eid)
    assert kind_of(eid) is kind


def test_ids_are_unique() -> None:
    assert len({new_id(EntityKind.WALL) for _ in range(5_000)}) == 5_000


@pytest.mark.parametrize(
    "bad",
    [
        "",
        "wal_",
        "wal_0123",
        "WAL_01J0000000000000000000000A",
        "xyz_01J0000000000000000000000A",
        "wal-01J00000000000000000000000",
    ],
)
def test_kind_of_rejects_malformed(bad: str) -> None:
    with pytest.raises(ValueError, match=r"malformed|not a valid"):
        kind_of(bad)


def test_ulid_rejects_bad_inputs() -> None:
    with pytest.raises(ValueError, match="timestamp"):
        new_ulid(timestamp_ms=-1)
    with pytest.raises(ValueError, match="randomness"):
        new_ulid(randomness=b"short")
