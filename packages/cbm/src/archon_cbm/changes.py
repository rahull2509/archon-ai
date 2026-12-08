"""Change sets: the only way the CBM is mutated.

A :class:`ChangeSet` is an ordered list of whole-entity operations with both the
*before* and *after* state. This gives us, from one data structure:

* **Optimistic concurrency** - each op asserts the current state equals ``before``.
* **Undo/redo** - :func:`invert_changeset` is exact and needs no extra storage.
* **Audit/history** - change sets are append-only revision records.
* **Incremental updates** - renderers/derivation caches invalidate only touched ids.

Undo never rewrites history: undoing revision N produces a *new* revision N+k
whose content equals revision N-1.
"""

from __future__ import annotations

from typing import Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from archon_cbm.model import COLLECTIONS, SINGLETONS, BuildingModel, SectionName, section_adapter

OpKind = Literal["add", "update", "remove"]
JSONDict = dict[str, Any]


class CBMChangeError(Exception):
    """Base class for change application failures."""


class StaleRevisionError(CBMChangeError):
    """Change set was built against a different model revision."""


class ChangeConflictError(CBMChangeError):
    """Current entity state differs from the change set's ``before`` state."""


class InvalidChangeError(CBMChangeError):
    """Change set is malformed for the target model."""


class EntityOp(BaseModel):
    """One whole-entity operation. ``before``/``after`` are canonical JSON dumps."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    op: OpKind
    section: SectionName
    id: str = Field(min_length=1, max_length=64)
    before: JSONDict | None = None
    after: JSONDict | None = None

    @model_validator(mode="after")
    def _shape(self) -> Self:
        if self.section in SINGLETONS and self.op != "update":
            raise ValueError(f"singleton section {self.section!r} only supports 'update'")
        expected = {"add": (False, True), "update": (True, True), "remove": (True, False)}[self.op]
        if (self.before is not None, self.after is not None) != expected:
            raise ValueError(f"op {self.op!r} requires before={expected[0]}, after={expected[1]}")
        adapter = section_adapter(self.section)
        canonical: dict[str, JSONDict | None] = {}
        for attr in ("before", "after"):
            raw = getattr(self, attr)
            if raw is None:
                canonical[attr] = None
                continue
            value = adapter.validate_python(raw)
            dumped: JSONDict = adapter.dump_python(value, mode="json")
            if self.section in COLLECTIONS and dumped.get("id") != self.id:
                raise ValueError(f"{attr}.id does not match op id {self.id!r}")
            canonical[attr] = dumped
        # Store canonical forms so equality checks against the model are exact.
        object.__setattr__(self, "before", canonical["before"])
        object.__setattr__(self, "after", canonical["after"])
        return self


class ChangeSet(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    changeset_id: str = Field(min_length=1, max_length=64)
    base_revision: int = Field(ge=0)
    summary: str = Field(default="", max_length=500)
    command_type: str | None = Field(default=None, max_length=100)
    ops: list[EntityOp] = Field(min_length=1, max_length=50_000)


def _singleton_id(model_data: JSONDict, section: str) -> str:
    if section == "site":
        site_id: str = model_data["site"]["id"]
        return site_id
    model_id: str = model_data["model_id"]
    return model_id


def apply_changeset(model: BuildingModel, changeset: ChangeSet) -> BuildingModel:
    """Apply ``changeset`` to ``model`` and return the new model at ``revision + 1``.

    Pure function: ``model`` is not modified. Entity shapes are re-validated; callers
    (the command engine) must additionally run
    :func:`archon_cbm.validation.validate_integrity` before committing.
    """
    if changeset.base_revision != model.revision:
        raise StaleRevisionError(
            f"changeset base_revision {changeset.base_revision} != model revision {model.revision}"
        )
    data: JSONDict = model.model_dump(mode="json")
    for idx, op in enumerate(changeset.ops):
        where = f"ops[{idx}] {op.op} {op.section}/{op.id}"
        if op.section in SINGLETONS:
            if op.id != _singleton_id(data, op.section):
                raise InvalidChangeError(f"{where}: id does not identify the {op.section} section")
            if data[op.section] != op.before:
                raise ChangeConflictError(f"{where}: current state differs from 'before'")
            data[op.section] = op.after
            continue
        collection: JSONDict = data[op.section]
        current = collection.get(op.id)
        if op.op == "add":
            if current is not None:
                raise ChangeConflictError(f"{where}: entity already exists")
            collection[op.id] = op.after
        else:
            if current is None:
                raise ChangeConflictError(f"{where}: entity does not exist")
            if current != op.before:
                raise ChangeConflictError(f"{where}: current state differs from 'before'")
            if op.op == "update":
                collection[op.id] = op.after
            else:
                del collection[op.id]
    data["revision"] = model.revision + 1
    return BuildingModel.model_validate(data)


_INVERSE: dict[str, OpKind] = {"add": "remove", "remove": "add", "update": "update"}


def invert_changeset(changeset: ChangeSet, *, changeset_id: str, summary: str | None = None) -> ChangeSet:
    """Exact inverse, to be applied on the revision produced by ``changeset``."""
    ops = [
        EntityOp(op=_INVERSE[op.op], section=op.section, id=op.id, before=op.after, after=op.before)
        for op in reversed(changeset.ops)
    ]
    return ChangeSet(
        changeset_id=changeset_id,
        base_revision=changeset.base_revision + 1,
        summary=summary if summary is not None else f"Undo: {changeset.summary}"[:500],
        command_type="undo",
        ops=ops,
    )


def diff_models(before: BuildingModel, after: BuildingModel) -> list[EntityOp]:
    """Deterministic op list transforming ``before`` into ``after`` (content only)."""
    a: JSONDict = before.model_dump(mode="json")
    b: JSONDict = after.model_dump(mode="json")
    ops: list[EntityOp] = []
    for section in SINGLETONS:
        if a[section] != b[section]:
            ops.append(
                EntityOp(
                    op="update",
                    section=section,
                    id=_singleton_id(a, section),
                    before=a[section],
                    after=b[section],
                )
            )
    for name in COLLECTIONS:
        ca: JSONDict = a[name]
        cb: JSONDict = b[name]
        for eid in sorted(ca.keys() | cb.keys()):
            ea, eb = ca.get(eid), cb.get(eid)
            if ea == eb:
                continue
            if ea is None:
                ops.append(EntityOp(op="add", section=name, id=eid, after=eb))
            elif eb is None:
                ops.append(EntityOp(op="remove", section=name, id=eid, before=ea))
            else:
                ops.append(EntityOp(op="update", section=name, id=eid, before=ea, after=eb))
    return ops


def make_changeset(
    before: BuildingModel,
    after: BuildingModel,
    *,
    changeset_id: str,
    summary: str = "",
    command_type: str | None = None,
) -> ChangeSet:
    """Build a change set from two model states (e.g. an AI candidate vs. current)."""
    if before.model_id != after.model_id:
        raise InvalidChangeError("cannot diff different models")
    ops = diff_models(before, after)
    if not ops:
        raise InvalidChangeError("models are identical; nothing to change")
    return ChangeSet(
        changeset_id=changeset_id,
        base_revision=before.revision,
        summary=summary,
        command_type=command_type,
        ops=ops,
    )
