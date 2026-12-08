"""ARCHON Canonical Building Model (CBM) - schema v1.

The single authoritative representation of a building design. 2D editor, 3D
engine, AI agents, validation, quantity take-off and exports all read from and
write (via change sets) to this model. See ``docs/BUILDING_MODEL.md``.
"""

from archon_cbm.changes import (
    CBMChangeError,
    ChangeConflictError,
    ChangeSet,
    EntityOp,
    InvalidChangeError,
    StaleRevisionError,
    apply_changeset,
    diff_models,
    invert_changeset,
    make_changeset,
)
from archon_cbm.ids import EntityKind, is_entity_id, kind_of, new_id, new_ulid
from archon_cbm.model import COLLECTIONS, SCHEMA_VERSION, SINGLETONS, BuildingModel, ModelMetadata
from archon_cbm.serialization import content_hash, from_json, to_canonical_json
from archon_cbm.validation import IssueCode, Severity, ValidationIssue, ValidationReport, validate_integrity

__all__ = [
    "COLLECTIONS",
    "SCHEMA_VERSION",
    "SINGLETONS",
    "BuildingModel",
    "CBMChangeError",
    "ChangeConflictError",
    "ChangeSet",
    "EntityKind",
    "EntityOp",
    "InvalidChangeError",
    "IssueCode",
    "ModelMetadata",
    "Severity",
    "StaleRevisionError",
    "ValidationIssue",
    "ValidationReport",
    "apply_changeset",
    "content_hash",
    "diff_models",
    "from_json",
    "invert_changeset",
    "is_entity_id",
    "kind_of",
    "make_changeset",
    "new_id",
    "new_ulid",
    "to_canonical_json",
    "validate_integrity",
]
