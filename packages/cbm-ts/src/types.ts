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
  materials: Record<string, Record<string, unknown>>;
  wall_assemblies: Record<string, Record<string, unknown>>;
  buildings: Record<string, Building>;
  levels: Record<string, Level>;
  wall_joints: Record<string, WallJoint>;
  walls: Record<string, Wall>;
  doors: Record<string, Door>;
  windows: Record<string, WindowEntity>;
  rooms: Record<string, Room>;
  staircases: Record<string, Record<string, unknown>>;
  columns: Record<string, Record<string, unknown>>;
  beams: Record<string, Record<string, unknown>>;
  slabs: Record<string, Record<string, unknown>>;
  roofs: Record<string, Record<string, unknown>>;
  furniture: Record<string, Record<string, unknown>>;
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
