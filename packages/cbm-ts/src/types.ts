/**
 * TypeScript contract for ARCHON Canonical Building Model (schema v1.0.0).
 * Mirrors packages/cbm/schema/building-model-1.0.0.schema.json.
 * All canonical authored lengths and coordinates are integer millimetres.
 */

export interface Point2D {
  x: number;
  y: number;
}

export interface Polygon2D {
  outer: Point2D[];
  holes: Point2D[][];
}

export interface Polyline2D {
  points: Point2D[];
}

export interface Size3D {
  width_mm: number;
  depth_mm: number;
  height_mm: number;
}

export interface Appearance {
  base_color: string;
  roughness: number;
  metalness: number;
  texture_key?: string | null;
}

export type MaterialCategory =
  | "concrete"
  | "masonry"
  | "timber"
  | "steel"
  | "glass"
  | "gypsum"
  | "plaster"
  | "tile"
  | "stone"
  | "insulation"
  | "paint"
  | "membrane"
  | "other";

export interface Material {
  id: string;
  name: string;
  category: MaterialCategory;
  catalog_key?: string | null;
  appearance: Appearance;
}

export interface AssemblyLayer {
  material_id: string;
  thickness_mm: number;
  function:
    | "structure"
    | "insulation"
    | "membrane"
    | "air_gap"
    | "finish_interior"
    | "finish_exterior";
}

export interface WallAssembly {
  id: string;
  name: string;
  layers: AssemblyLayer[];
}

export interface FurnitureItem {
  id: string;
  level_id: string;
  room_id?: string | null;
  catalog_key: string;
  position: Point2D;
  rotation_deg: number;
  size: Size3D;
  elevation_offset_mm: number;
}

export type SlabKind = "floor" | "landing" | "ceiling";

export interface Slab {
  id: string;
  level_id: string;
  kind: SlabKind;
  boundary: Polygon2D;
  thickness_mm: number;
  top_offset_mm: number;
  material_id?: string | null;
}

export type RoofKind = "flat" | "shed" | "gable" | "hip";

export interface Roof {
  id: string;
  level_id: string;
  kind: RoofKind;
  boundary: Polygon2D;
  slope_deg: number;
  ridge_direction_deg?: number | null;
  overhang_mm: number;
  thickness_mm: number;
  material_id?: string | null;
}

export type StairKind = "straight" | "l_shaped" | "u_shaped" | "spiral";

export interface Staircase {
  id: string;
  base_level_id: string;
  top_level_id: string;
  kind: StairKind;
  walkline: Polyline2D;
  width_mm: number;
  riser_count: number;
  tread_depth_mm: number;
}

export interface ColumnEntity {
  id: string;
  level_id: string;
  position: Point2D;
  profile:
    | { shape: "rect"; width_mm: number; depth_mm: number }
    | { shape: "circle"; diameter_mm: number };
  rotation_deg: number;
  height_mm?: number | null;
  material_id?: string | null;
}

export interface BeamEntity {
  id: string;
  level_id: string;
  start: Point2D;
  end: Point2D;
  width_mm: number;
  depth_mm: number;
  top_offset_mm: number;
  material_id?: string | null;
}

export interface Setbacks {
  front_edge_index: number;
  front_mm: number;
  rear_mm: number;
  left_mm: number;
  right_mm: number;
}

export interface Plot {
  id: string;
  boundary: Polygon2D;
  setbacks?: Setbacks | null;
  road_edge_indices: number[];
  tags?: string[];
  properties?: Record<string, string | number | boolean>;
}

export interface Site {
  id: string;
  name: string;
  true_north_deg: number;
  plot: Plot;
}

export interface Building {
  id: string;
  site_id: string;
  name: string;
  use: string;
}

export interface Level {
  id: string;
  building_id: string;
  name: string;
  index: number;
  elevation_mm: number;
  height_mm: number;
  default_wall_height_mm: number;
}

export interface WallJoint {
  id: string;
  level_id: string;
  position: Point2D;
}

export type WallKind = "exterior" | "interior" | "partition" | "parapet" | "boundary";

export interface Wall {
  id: string;
  level_id: string;
  start_joint_id: string;
  end_joint_id: string;
  kind: WallKind;
  thickness_mm: number;
  height_mm?: number | null;
  base_offset_mm?: number;
  assembly_id?: string | null;
  is_load_bearing: boolean;
}

export type DoorKind =
  | "single_swing"
  | "double_swing"
  | "sliding"
  | "pocket"
  | "folding"
  | "cased_opening";

export interface Door {
  id: string;
  wall_id: string;
  center_offset_mm: number;
  width_mm: number;
  height_mm: number;
  sill_height_mm: number;
  kind: DoorKind;
  hinge_end: "start" | "end";
  swing_side: "left" | "right";
}

export type WindowKind = "casement" | "sliding" | "fixed" | "awning" | "louvered";

export interface WindowEntity {
  id: string;
  wall_id: string;
  center_offset_mm: number;
  width_mm: number;
  height_mm: number;
  sill_height_mm: number;
  kind: WindowKind;
}

export type RoomFunction =
  | "living"
  | "dining"
  | "kitchen"
  | "bedroom"
  | "bathroom"
  | "toilet"
  | "utility"
  | "storage"
  | "circulation"
  | "staircase"
  | "lobby"
  | "study"
  | "office"
  | "prayer"
  | "balcony"
  | "terrace"
  | "garage"
  | "other";

export interface Room {
  id: string;
  level_id: string;
  name: string;
  function: RoomFunction;
  boundary_mode: "walls" | "manual";
  anchor?: Point2D | null;
  boundary?: Polygon2D | null;
  floor_finish_id?: string | null;
  wall_finish_id?: string | null;
  ceiling_finish_id?: string | null;
}

export type DimensionAnchor =
  | { kind: "point"; point: Point2D }
  | { kind: "joint"; joint_id: string };

export interface Dimension {
  id: string;
  level_id: string;
  kind: "aligned" | "horizontal" | "vertical";
  start: DimensionAnchor;
  end: DimensionAnchor;
  offset_mm: number;
}

export interface BuildingModel {
  schema_version: "1.0.0";
  model_id: string;
  project_id: string;
  revision: number;
  units: "mm";
  metadata: {
    name: string;
    description?: string | null;
  };
  site: Site;
  materials: Record<string, Material>;
  wall_assemblies: Record<string, WallAssembly>;
  buildings: Record<string, Building>;
  levels: Record<string, Level>;
  wall_joints: Record<string, WallJoint>;
  walls: Record<string, Wall>;
  doors: Record<string, Door>;
  windows: Record<string, WindowEntity>;
  rooms: Record<string, Room>;
  staircases: Record<string, Staircase>;
  columns: Record<string, ColumnEntity>;
  beams: Record<string, BeamEntity>;
  slabs: Record<string, Slab>;
  roofs: Record<string, Roof>;
  furniture: Record<string, FurnitureItem>;
  dimensions: Record<string, Dimension>;
  constraints: Record<string, Record<string, unknown>>;
}

export interface EntityOp {
  op: "add" | "update" | "remove";
  section: string;
  id: string;
  before?: Record<string, unknown> | null;
  after?: Record<string, unknown> | null;
}

export interface ChangeSet {
  changeset_id: string;
  base_revision: number;
  summary: string;
  command_type?: string | null;
  ops: EntityOp[];
}
