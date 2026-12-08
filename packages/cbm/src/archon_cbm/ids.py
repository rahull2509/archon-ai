"""Stable, type-prefixed entity identifiers for the Canonical Building Model.

Format: ``<kind>_<ULID>`` e.g. ``wal_01JEXAMPLE0000000000000000``.

* ``kind`` is a fixed three-letter prefix (see :class:`EntityKind`), so the type of
  any referenced entity is recoverable from its id alone (useful for logs, audit
  trails and AI tool-call validation).
* The ULID part (Crockford base32, 48-bit millisecond timestamp + 80 random bits)
  is lexicographically sortable by creation time and can be generated on clients
  without coordination, which is required for optimistic command submission.
"""

from __future__ import annotations

import os
import re
import time
from enum import StrEnum
from typing import Annotated

from pydantic import StringConstraints

CROCKFORD_BASE32 = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
ULID_PATTERN = "[0-9A-HJKMNP-TV-Z]{26}"
ENTITY_ID_PATTERN = rf"^[a-z]{{3}}_{ULID_PATTERN}$"
_ENTITY_ID_RE = re.compile(ENTITY_ID_PATTERN)

_TIMESTAMP_CHARS = 10
_RANDOM_CHARS = 16
_RANDOM_BYTES = 10
_MAX_TIMESTAMP_MS = 2**48


class EntityKind(StrEnum):
    """Three-letter id prefix for every CBM entity type."""

    MODEL = "mdl"
    SITE = "sit"
    PLOT = "plt"
    BUILDING = "bld"
    LEVEL = "lvl"
    WALL_JOINT = "jnt"
    WALL = "wal"
    WALL_ASSEMBLY = "asm"
    DOOR = "dor"
    WINDOW = "win"
    STAIRCASE = "str"
    COLUMN = "col"
    BEAM = "bem"
    SLAB = "slb"
    ROOF = "rof"
    ROOM = "rom"
    FURNITURE = "fur"
    MATERIAL = "mat"
    DIMENSION = "dim"
    CONSTRAINT = "cst"


EntityId = Annotated[str, StringConstraints(pattern=ENTITY_ID_PATTERN)]


def _encode_base32(value: int, length: int) -> str:
    chars: list[str] = []
    for _ in range(length):
        value, remainder = divmod(value, 32)
        chars.append(CROCKFORD_BASE32[remainder])
    if value != 0:
        raise ValueError("value does not fit in the requested base32 length")
    return "".join(reversed(chars))


def new_ulid(*, timestamp_ms: int | None = None, randomness: bytes | None = None) -> str:
    """Generate a ULID. ``timestamp_ms``/``randomness`` exist for deterministic tests."""
    ts = int(time.time() * 1000) if timestamp_ms is None else timestamp_ms
    if not 0 <= ts < _MAX_TIMESTAMP_MS:
        raise ValueError(f"timestamp_ms out of range: {ts}")
    rnd = os.urandom(_RANDOM_BYTES) if randomness is None else randomness
    if len(rnd) != _RANDOM_BYTES:
        raise ValueError(f"randomness must be exactly {_RANDOM_BYTES} bytes")
    return _encode_base32(ts, _TIMESTAMP_CHARS) + _encode_base32(int.from_bytes(rnd, "big"), _RANDOM_CHARS)


def new_id(kind: EntityKind, *, timestamp_ms: int | None = None, randomness: bytes | None = None) -> str:
    """Generate a new entity id of the given kind."""
    return f"{kind.value}_{new_ulid(timestamp_ms=timestamp_ms, randomness=randomness)}"


def is_entity_id(value: str) -> bool:
    return bool(_ENTITY_ID_RE.match(value))


def kind_of(entity_id: str) -> EntityKind:
    """Return the :class:`EntityKind` encoded in an entity id.

    Raises ``ValueError`` for malformed ids or unknown prefixes.
    """
    if not is_entity_id(entity_id):
        raise ValueError(f"malformed entity id: {entity_id!r}")
    return EntityKind(entity_id[:3])
