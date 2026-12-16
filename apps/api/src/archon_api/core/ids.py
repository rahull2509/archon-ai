"""Time-ordered UUIDv7 generator (RFC 9562) for PostgreSQL primary keys.

Using UUIDv7 gives B-tree index locality in PostgreSQL while remaining globally
unique and client/application-generatable without sequence coordination.
"""

from __future__ import annotations

import os
import time
import uuid


def new_uuid7(*, timestamp_ms: int | None = None, rand_bytes: bytes | None = None) -> uuid.UUID:
    """Generate a RFC 9562 UUIDv7.

    ``timestamp_ms`` and ``rand_bytes`` (10 bytes) exist for deterministic tests.
    """
    ts = int(time.time() * 1000) if timestamp_ms is None else timestamp_ms
    if not 0 <= ts < (1 << 48):
        raise ValueError(f"timestamp_ms out of 48-bit range: {ts}")
    rnd = os.urandom(10) if rand_bytes is None else rand_bytes
    if len(rnd) != 10:
        raise ValueError("rand_bytes must be exactly 10 bytes")

    raw = bytearray(16)
    raw[0:6] = ts.to_bytes(6, "big")
    raw[6:16] = rnd
    # Version 7 (0b0111) in high nibble of byte 6
    raw[6] = (raw[6] & 0x0F) | 0x70
    # RFC 4122/9562 variant (0b10xx) in top two bits of byte 8
    raw[8] = (raw[8] & 0x3F) | 0x80
    return uuid.UUID(bytes=bytes(raw))
