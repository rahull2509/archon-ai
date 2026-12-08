"""Entity definitions for Canonical Building Model (CBM) schema v1.

Rules:
* Entities are immutable value objects (``frozen``); every change is expressed as a
  :class:`archon_cbm.changes.ChangeSet` that replaces whole entities.
* Entities hold *authored* data only. Derived values (areas, room faces, wall
  solids, quantities) are computed by the geometry kernel and never stored here.
* Cross-entity references are by id; referential integrity is checked by
  :func:`archon_cbm.validation.validate_integrity`.
* Nothing in this module asserts structural adequacy or code compliance. Flags
  such as ``is_load_bearing`` are *user declarations* used for planning only.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from archon_cbm.ids import EntityId
from archon_cbm.primitives import (
    AngleDeg,
    AreaMM2,
    ElevationMM,
    LengthMM,
    NonNegativeLengthMM,
    OffsetMM,
    Point2D,
    Polygon2D,
    Polyline2D,
    Size3D,
    SlopeDeg,
)

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Text = Annotated[str, StringConstraints(max_length=4000)]
Tag = Annotated[str, StringConstraints(pattern=r"^[a-z0-9][a-z0-9_.:-]{0,63}$")]
PropertyKey = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_.]{0,63}$")]
PropertyValue = Annotated[str, StringConstraints(max_length=1000)] | int | float | bool
HexColor = Annotated[str, StringConstraints(pattern=r"^#[0-9a-fA-F]{6}$")]
CatalogKey = Annotated[str, StringConstraints(pattern=r"^[a-z0-9][a-z0-9_.-]{0,127}$")]


class CBMModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", str_strip_whitespace=True)


class Entity(CBMModel):
    """Base for every identifiable CBM entity."""

    id: EntityId
    tags: list[Tag] = Field(default_factory=list, max_length=32)
    properties: dict[PropertyKey, PropertyValue] = Field(default_factory=dict, max_length=64)


# --------------------------------------------------------------------------- site


class GeoReference(CBMModel):
    """Optional geodetic anchor of the project origin (WGS84)."""

    latitude: float = Field(ge=-90.0, le=90.0, allow_inf_nan=False)
    longitude: float = Field(ge=-180.0, le=180.0, allow_inf_nan=False)
    elevation_m: float | None = Field(default=None, allow_inf_nan=False)
    projected_crs_epsg: int | None = Field(default=None, ge=1024, le=32767)


class Setbacks(CBMModel):
    """Declared setbacks (from user/regulation input; not a compliance verdict)."""

    front_edge_index: int = Field(ge=0, description="Index of the plot edge facing the road.")
    front_mm: NonNegativeLengthMM
    rear_mm: NonNegativeLengthMM
    left_mm: NonNegativeLengthMM
    right_mm: NonNegativeLengthMM


class Plot(Entity):
    boundary: Polygon2D
    setbacks: Setbacks | None = None
    road_edge_indices: list[int] = Field(default_factory=list, max_length=64)

    @model_validator(mode="after")
    def _edge_indices_in_range(self) -> Self:
        n = len(self.boundary.outer)
        indices = list(self.road_edge_indices)
        if self.setbacks is not None:
            indices.append(self.setbacks.front_edge_index)
        for i in indices:
            if not 0 <= i < n:
                raise ValueError(f"plot edge index {i} out of range (plot has {n} edges)")
        return self


class Site(Entity):
    name: Name
    true_north_deg: AngleDeg = Field(
        default=0.0,
        description="Clockwise angle from project north (+Y) to true north, degrees.",
    )
    geo: GeoReference | None = None
    plot: Plot


# ----------------------------------------------------------------------- building


class BuildingUse(StrEnum):
    RESIDENTIAL = "residential"
    COMMERCIAL = "commercial"
    MIXED_USE = "mixed_use"
    INSTITUTIONAL = "institutional"
    INDUSTRIAL = "industrial"
    OTHER = "other"


class Building(Entity):
    site_id: EntityId
    name: Name
    use: BuildingUse = BuildingUse.RESIDENTIAL


class Level(Entity):
    building_id: EntityId
    name: Name
    index: int = Field(ge=-10, le=200, description="0 = ground; negative = basement.")
    elevation_mm: ElevationMM = Field(description="Top of structural floor, project datum.")
    height_mm: LengthMM = Field(description="Floor-to-floor height.")
    default_wall_height_mm: LengthMM


# -------------------------------------------------------------------------- walls


class WallJoint(Entity):
    """Node of the per-level planar wall graph. One joint per location per level."""

    level_id: EntityId
    position: Point2D


class LayerFunction(StrEnum):
    STRUCTURE = "structure"
    INSULATION = "insulation"
    MEMBRANE = "membrane"
    AIR_GAP = "air_gap"
    FINISH_INTERIOR = "finish_interior"
    FINISH_EXTERIOR = "finish_exterior"


class AssemblyLayer(CBMModel):
    material_id: EntityId
    thickness_mm: LengthMM
    function: LayerFunction


class WallAssembly(Entity):
    """Layered wall build-up, ordered exterior (left of wall direction) to interior."""

    name: Name
    layers: list[AssemblyLayer] = Field(min_length=1, max_length=20)

    @property
    def total_thickness_mm(self) -> int:
        return sum(layer.thickness_mm for layer in self.layers)


class WallKind(StrEnum):
    EXTERIOR = "exterior"
    INTERIOR = "interior"
    PARTITION = "partition"
    PARAPET = "parapet"
    BOUNDARY = "boundary"


class Wall(Entity):
    """Straight wall edge between two joints; joints define the wall centreline."""

    level_id: EntityId
    start_joint_id: EntityId
    end_joint_id: EntityId
    kind: WallKind
    thickness_mm: LengthMM
    height_mm: LengthMM | None = Field(
        default=None, description="None = inherit level.default_wall_height_mm."
    )
    base_offset_mm: OffsetMM = 0
    assembly_id: EntityId | None = None
    is_load_bearing: bool = Field(
        default=False, description="User declaration only; never an engineering verdict."
    )

    @model_validator(mode="after")
    def _distinct_joints(self) -> Self:
        if self.start_joint_id == self.end_joint_id:
            raise ValueError("wall start and end joints must differ")
        return self


# ----------------------------------------------------------------------- openings


class Opening(Entity):
    wall_id: EntityId
    center_offset_mm: NonNegativeLengthMM = Field(
        description="Distance along the wall centreline from the start joint to the opening centre."
    )
    width_mm: LengthMM
    height_mm: LengthMM
    sill_height_mm: NonNegativeLengthMM = 0


class DoorKind(StrEnum):
    SINGLE_SWING = "single_swing"
    DOUBLE_SWING = "double_swing"
    SLIDING = "sliding"
    POCKET = "pocket"
    FOLDING = "folding"
    CASED_OPENING = "cased_opening"


class Side(StrEnum):
    LEFT = "left"
    RIGHT = "right"


class End(StrEnum):
    START = "start"
    END = "end"


class Door(Opening):
    kind: DoorKind = DoorKind.SINGLE_SWING
    hinge_end: End = Field(default=End.START, description="Hinge toward wall start or end.")
    swing_side: Side = Field(
        default=Side.LEFT, description="Side of the wall (relative to its direction) leaf opens to."
    )


class WindowKind(StrEnum):
    CASEMENT = "casement"
    SLIDING = "sliding"
    FIXED = "fixed"
    AWNING = "awning"
    LOUVERED = "louvered"


class Window(Opening):
    kind: WindowKind = WindowKind.CASEMENT
    sill_height_mm: NonNegativeLengthMM = 900


# ---------------------------------------------------------------------- circulation


class StairKind(StrEnum):
    STRAIGHT = "straight"
    L_SHAPED = "l_shaped"
    U_SHAPED = "u_shaped"
    SPIRAL = "spiral"


class Staircase(Entity):
    base_level_id: EntityId
    top_level_id: EntityId
    kind: StairKind
    walkline: Polyline2D
    width_mm: LengthMM
    riser_count: int = Field(ge=2, le=100)
    tread_depth_mm: LengthMM

    @model_validator(mode="after")
    def _distinct_levels(self) -> Self:
        if self.base_level_id == self.top_level_id:
            raise ValueError("staircase must connect two different levels")
        return self


# ---------------------------------------------------------------------- structure


class RectProfile(CBMModel):
    shape: Literal["rect"] = "rect"
    width_mm: LengthMM
    depth_mm: LengthMM


class CircleProfile(CBMModel):
    shape: Literal["circle"] = "circle"
    diameter_mm: LengthMM


ColumnProfile = Annotated[RectProfile | CircleProfile, Field(discriminator="shape")]


class Column(Entity):
    level_id: EntityId
    position: Point2D
    profile: ColumnProfile
    rotation_deg: AngleDeg = 0.0
    height_mm: LengthMM | None = None
    material_id: EntityId | None = None


class Beam(Entity):
    level_id: EntityId
    start: Point2D
    end: Point2D
    width_mm: LengthMM
    depth_mm: LengthMM
    top_offset_mm: OffsetMM = Field(
        default=0, description="Offset of beam top from the level's top (elevation + height)."
    )
    material_id: EntityId | None = None

    @model_validator(mode="after")
    def _non_degenerate(self) -> Self:
        if self.start == self.end:
            raise ValueError("beam start and end must differ")
        return self


class SlabKind(StrEnum):
    FLOOR = "floor"
    LANDING = "landing"
    CEILING = "ceiling"


class Slab(Entity):
    level_id: EntityId
    kind: SlabKind = SlabKind.FLOOR
    boundary: Polygon2D
    thickness_mm: LengthMM
    top_offset_mm: OffsetMM = Field(default=0, description="Offset of slab top from level elevation.")
    material_id: EntityId | None = None


class RoofKind(StrEnum):
    FLAT = "flat"
    SHED = "shed"
    GABLE = "gable"
    HIP = "hip"


class Roof(Entity):
    level_id: EntityId = Field(description="Level the roof sits on top of.")
    kind: RoofKind
    boundary: Polygon2D
    slope_deg: SlopeDeg = 0.0
    ridge_direction_deg: AngleDeg | None = None
    overhang_mm: NonNegativeLengthMM = 0
    thickness_mm: LengthMM
    material_id: EntityId | None = None

    @model_validator(mode="after")
    def _slope_matches_kind(self) -> Self:
        if self.kind is RoofKind.FLAT and self.slope_deg > 5.0:
            raise ValueError("flat roofs must have slope_deg <= 5")
        if self.kind is not RoofKind.FLAT and self.slope_deg <= 0.0:
            raise ValueError(f"{self.kind.value} roofs need slope_deg > 0")
        if self.kind in (RoofKind.GABLE, RoofKind.SHED) and self.ridge_direction_deg is None:
            raise ValueError(f"{self.kind.value} roofs need ridge_direction_deg")
        return self


# -------------------------------------------------------------------------- spaces


class RoomFunction(StrEnum):
    LIVING = "living"
    DINING = "dining"
    KITCHEN = "kitchen"
    BEDROOM = "bedroom"
    BATHROOM = "bathroom"
    TOILET = "toilet"
    UTILITY = "utility"
    STORAGE = "storage"
    CIRCULATION = "circulation"
    STAIRCASE = "staircase"
    LOBBY = "lobby"
    STUDY = "study"
    OFFICE = "office"
    PRAYER = "prayer"
    BALCONY = "balcony"
    TERRACE = "terrace"
    GARAGE = "garage"
    OTHER = "other"


class RoomBoundaryMode(StrEnum):
    WALLS = "walls"
    MANUAL = "manual"


class Room(Entity):
    """A named space.

    ``walls`` mode: the boundary is the face of the level's wall graph containing
    ``anchor`` (derived by the geometry kernel, never stored).
    ``manual`` mode: ``boundary`` is authored explicitly (e.g. open-plan zones).
    """

    level_id: EntityId
    name: Name
    function: RoomFunction
    boundary_mode: RoomBoundaryMode
    anchor: Point2D | None = None
    boundary: Polygon2D | None = None
    floor_finish_id: EntityId | None = None
    wall_finish_id: EntityId | None = None
    ceiling_finish_id: EntityId | None = None

    @model_validator(mode="after")
    def _mode_fields(self) -> Self:
        if self.boundary_mode is RoomBoundaryMode.WALLS:
            if self.anchor is None:
                raise ValueError("rooms in 'walls' mode require an anchor point")
            if self.boundary is not None:
                raise ValueError("rooms in 'walls' mode must not store a boundary (it is derived)")
        elif self.boundary is None:
            raise ValueError("rooms in 'manual' mode require a boundary polygon")
        return self


class FurnitureItem(Entity):
    level_id: EntityId
    room_id: EntityId | None = None
    catalog_key: CatalogKey
    position: Point2D = Field(description="Footprint centre.")
    rotation_deg: AngleDeg = 0.0
    size: Size3D
    elevation_offset_mm: NonNegativeLengthMM = 0


# ------------------------------------------------------------------------ materials


class MaterialCategory(StrEnum):
    CONCRETE = "concrete"
    MASONRY = "masonry"
    TIMBER = "timber"
    STEEL = "steel"
    GLASS = "glass"
    GYPSUM = "gypsum"
    PLASTER = "plaster"
    TILE = "tile"
    STONE = "stone"
    INSULATION = "insulation"
    PAINT = "paint"
    MEMBRANE = "membrane"
    OTHER = "other"


class Appearance(CBMModel):
    base_color: HexColor = "#BFBFBF"
    roughness: float = Field(default=0.8, ge=0.0, le=1.0)
    metalness: float = Field(default=0.0, ge=0.0, le=1.0)
    texture_key: CatalogKey | None = None


class Material(Entity):
    """Physical/visual material. Prices live in the regional price database, not here."""

    name: Name
    category: MaterialCategory
    catalog_key: CatalogKey | None = None
    density_kg_m3: float | None = Field(default=None, gt=0, allow_inf_nan=False)
    thermal_conductivity_w_mk: float | None = Field(default=None, gt=0, allow_inf_nan=False)
    appearance: Appearance = Field(default_factory=Appearance)


# -------------------------------------------------------------------- annotations


class PointAnchor(CBMModel):
    kind: Literal["point"] = "point"
    point: Point2D


class JointAnchor(CBMModel):
    kind: Literal["joint"] = "joint"
    joint_id: EntityId


DimensionAnchor = Annotated[PointAnchor | JointAnchor, Field(discriminator="kind")]


class DimensionKind(StrEnum):
    ALIGNED = "aligned"
    HORIZONTAL = "horizontal"
    VERTICAL = "vertical"


class Dimension(Entity):
    level_id: EntityId
    kind: DimensionKind = DimensionKind.ALIGNED
    start: DimensionAnchor
    end: DimensionAnchor
    offset_mm: OffsetMM = 500


# --------------------------------------------------------------------- constraints


class ConstraintStrength(StrEnum):
    HARD = "hard"
    SOFT = "soft"


class ConstraintSource(StrEnum):
    USER = "user"
    AI = "ai"
    REGULATION = "regulation"
    IMPORT = "import"


class ConstraintBase(Entity):
    strength: ConstraintStrength = ConstraintStrength.SOFT
    weight: float = Field(default=1.0, ge=0.0, le=1000.0, allow_inf_nan=False)
    source: ConstraintSource = ConstraintSource.USER
    rationale: Text | None = None


class RoomAreaConstraint(ConstraintBase):
    kind: Literal["room_area"] = "room_area"
    room_id: EntityId
    min_mm2: AreaMM2 | None = None
    max_mm2: AreaMM2 | None = None
    target_mm2: AreaMM2 | None = None

    @model_validator(mode="after")
    def _bounds(self) -> Self:
        if self.min_mm2 is None and self.max_mm2 is None and self.target_mm2 is None:
            raise ValueError("room_area constraint needs at least one of min/max/target")
        if self.min_mm2 is not None and self.max_mm2 is not None and self.min_mm2 > self.max_mm2:
            raise ValueError("min_mm2 must be <= max_mm2")
        if self.target_mm2 is not None:
            if self.min_mm2 is not None and self.target_mm2 < self.min_mm2:
                raise ValueError("target_mm2 below min_mm2")
            if self.max_mm2 is not None and self.target_mm2 > self.max_mm2:
                raise ValueError("target_mm2 above max_mm2")
        return self


class RoomMinDimensionConstraint(ConstraintBase):
    kind: Literal["room_min_dimension"] = "room_min_dimension"
    room_id: EntityId
    min_mm: LengthMM


class AdjacencyRelation(StrEnum):
    ADJACENT = "adjacent"  # share a wall
    CONNECTED = "connected"  # share a door
    SEPARATED = "separated"  # must not share a wall


class AdjacencyConstraint(ConstraintBase):
    kind: Literal["adjacency"] = "adjacency"
    room_a_id: EntityId
    room_b_id: EntityId
    relation: AdjacencyRelation

    @model_validator(mode="after")
    def _distinct(self) -> Self:
        if self.room_a_id == self.room_b_id:
            raise ValueError("adjacency constraint needs two different rooms")
        return self


class DaylightAccessConstraint(ConstraintBase):
    kind: Literal["daylight_access"] = "daylight_access"
    room_id: EntityId
    min_window_to_floor_ratio: float = Field(default=0.1, gt=0.0, le=1.0)


class CompassDirection(StrEnum):
    N = "N"
    NE = "NE"
    E = "E"
    SE = "SE"
    S = "S"
    SW = "SW"
    W = "W"
    NW = "NW"


class RoomOrientationConstraint(ConstraintBase):
    kind: Literal["room_orientation"] = "room_orientation"
    room_id: EntityId
    preferred: list[CompassDirection] = Field(min_length=1, max_length=8)


class WallLengthConstraint(ConstraintBase):
    kind: Literal["wall_length"] = "wall_length"
    wall_id: EntityId
    length_mm: LengthMM


Constraint = Annotated[
    RoomAreaConstraint
    | RoomMinDimensionConstraint
    | AdjacencyConstraint
    | DaylightAccessConstraint
    | RoomOrientationConstraint
    | WallLengthConstraint,
    Field(discriminator="kind"),
]
