"""The root Canonical Building Model document (schema v1)."""

from __future__ import annotations

from typing import Any, Final, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, model_validator

from archon_cbm.entities import (
    Beam,
    Building,
    Column,
    Constraint,
    Dimension,
    Door,
    FurnitureItem,
    Level,
    Material,
    Name,
    Roof,
    Room,
    Site,
    Slab,
    Staircase,
    Text,
    Wall,
    WallAssembly,
    WallJoint,
    Window,
)
from archon_cbm.ids import EntityId, EntityKind, kind_of

SCHEMA_VERSION: Final = "1.0.0"

CollectionName = Literal[
    "materials",
    "wall_assemblies",
    "buildings",
    "levels",
    "wall_joints",
    "walls",
    "doors",
    "windows",
    "rooms",
    "staircases",
    "columns",
    "beams",
    "slabs",
    "roofs",
    "furniture",
    "dimensions",
    "constraints",
]
SingletonName = Literal["metadata", "site"]
SectionName = SingletonName | CollectionName

# Canonical, deterministic collection order (also used for diffs and serialisation).
COLLECTIONS: Final[dict[CollectionName, EntityKind]] = {
    "materials": EntityKind.MATERIAL,
    "wall_assemblies": EntityKind.WALL_ASSEMBLY,
    "buildings": EntityKind.BUILDING,
    "levels": EntityKind.LEVEL,
    "wall_joints": EntityKind.WALL_JOINT,
    "walls": EntityKind.WALL,
    "doors": EntityKind.DOOR,
    "windows": EntityKind.WINDOW,
    "rooms": EntityKind.ROOM,
    "staircases": EntityKind.STAIRCASE,
    "columns": EntityKind.COLUMN,
    "beams": EntityKind.BEAM,
    "slabs": EntityKind.SLAB,
    "roofs": EntityKind.ROOF,
    "furniture": EntityKind.FURNITURE,
    "dimensions": EntityKind.DIMENSION,
    "constraints": EntityKind.CONSTRAINT,
}

# Singleton sections that may only be *updated* by change operations.
SINGLETONS: Final[tuple[SingletonName, ...]] = ("metadata", "site")


class ModelOrigin(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: Literal["user", "ai", "import", "template"] = "user"
    reference: Text | None = Field(default=None, description="Template id, import file hash or AI run id.")


class ModelMetadata(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    name: Name
    description: Text | None = None
    origin: ModelOrigin = Field(default_factory=ModelOrigin)


class BuildingModel(BaseModel):
    """Authoritative, versioned description of one design option for one project.

    Timestamps, authorship and tenancy are owned by the persistence layer (revision
    records), not by the document, so content hashes depend on design content only.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal["1.0.0"] = SCHEMA_VERSION
    model_id: EntityId
    project_id: str = Field(min_length=1, max_length=64, description="Owning project (DB uuid).")
    revision: int = Field(ge=0, description="Monotonic revision; +1 per applied changeset.")
    units: Literal["mm"] = "mm"
    metadata: ModelMetadata
    site: Site

    materials: dict[EntityId, Material] = Field(default_factory=dict)
    wall_assemblies: dict[EntityId, WallAssembly] = Field(default_factory=dict)
    buildings: dict[EntityId, Building] = Field(default_factory=dict)
    levels: dict[EntityId, Level] = Field(default_factory=dict)
    wall_joints: dict[EntityId, WallJoint] = Field(default_factory=dict)
    walls: dict[EntityId, Wall] = Field(default_factory=dict)
    doors: dict[EntityId, Door] = Field(default_factory=dict)
    windows: dict[EntityId, Window] = Field(default_factory=dict)
    rooms: dict[EntityId, Room] = Field(default_factory=dict)
    staircases: dict[EntityId, Staircase] = Field(default_factory=dict)
    columns: dict[EntityId, Column] = Field(default_factory=dict)
    beams: dict[EntityId, Beam] = Field(default_factory=dict)
    slabs: dict[EntityId, Slab] = Field(default_factory=dict)
    roofs: dict[EntityId, Roof] = Field(default_factory=dict)
    furniture: dict[EntityId, FurnitureItem] = Field(default_factory=dict)
    dimensions: dict[EntityId, Dimension] = Field(default_factory=dict)
    constraints: dict[EntityId, Constraint] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _keys_and_prefixes(self) -> Self:
        _expect_kind(self.model_id, EntityKind.MODEL, "model_id")
        _expect_kind(self.site.id, EntityKind.SITE, "site.id")
        _expect_kind(self.site.plot.id, EntityKind.PLOT, "site.plot.id")
        for name, kind in COLLECTIONS.items():
            collection: dict[str, Any] = getattr(self, name)
            for key, entity in collection.items():
                if key != entity.id:
                    raise ValueError(f"{name}: key {key!r} does not match entity id {entity.id!r}")
                _expect_kind(key, kind, f"{name}[{key}]")
        return self

    def collection(self, name: str) -> dict[str, Any]:
        if name not in COLLECTIONS:
            raise KeyError(f"unknown collection: {name}")
        result: dict[str, Any] = getattr(self, name)
        return result


def _expect_kind(entity_id: str, kind: EntityKind, where: str) -> None:
    actual = kind_of(entity_id)
    if actual is not kind:
        raise ValueError(f"{where}: expected id prefix {kind.value!r}, got {actual.value!r}")


_SECTION_TYPES: Final[dict[str, Any]] = {
    "metadata": ModelMetadata,
    "site": Site,
    "materials": Material,
    "wall_assemblies": WallAssembly,
    "buildings": Building,
    "levels": Level,
    "wall_joints": WallJoint,
    "walls": Wall,
    "doors": Door,
    "windows": Window,
    "rooms": Room,
    "staircases": Staircase,
    "columns": Column,
    "beams": Beam,
    "slabs": Slab,
    "roofs": Roof,
    "furniture": FurnitureItem,
    "dimensions": Dimension,
    "constraints": Constraint,
}


_ADAPTERS: dict[str, TypeAdapter[Any]] = {}


def section_adapter(section: str) -> TypeAdapter[Any]:
    """TypeAdapter validating one entity of a collection, or a whole singleton section."""
    if section not in _SECTION_TYPES:
        raise KeyError(f"unknown section: {section}")
    if section not in _ADAPTERS:
        _ADAPTERS[section] = TypeAdapter(_SECTION_TYPES[section])
    return _ADAPTERS[section]
