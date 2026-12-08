"""Deterministic serialisation and content hashing of CBM documents."""

from __future__ import annotations

import hashlib
import json

from archon_cbm.model import BuildingModel


def to_canonical_json(model: BuildingModel) -> str:
    """Byte-stable JSON: sorted keys, no whitespace, UTF-8, NaN forbidden."""
    return json.dumps(
        model.model_dump(mode="json"),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    )


def from_json(payload: str | bytes) -> BuildingModel:
    return BuildingModel.model_validate_json(payload)


def content_hash(model: BuildingModel, *, include_revision: bool = False) -> str:
    """SHA-256 of the canonical JSON.

    By default the revision counter is excluded so that two revisions with identical
    design content (e.g. after undo) hash equal.
    """
    if not include_revision:
        model = model.model_copy(update={"revision": 0})
    digest = hashlib.sha256(to_canonical_json(model).encode("utf-8")).hexdigest()
    return f"sha256:{digest}"
