/**
 * Comprehensive Home Builder object library for drag-and-drop placement.
 *
 * Every item maps deterministically to real Canonical Building Model (CBM) commands:
 * - Rooms -> connected wall rectangle + room metadata (upgraded to wall-merging template in M2)
 * - Walls -> wall drawing presets (thickness + exterior/interior kind)
 * - Doors / Windows -> wall-snapped openings with validated dimensions
 * - Furniture / Kitchen / Bathroom / Lighting / Electrical / Decor / Outdoor ->
 *   typed CBM FurnitureItem with mount-accurate elevation_offset_mm and metadata
 * - Stairs -> typed CBM Staircase
 */

import type { BuildingModel, DoorKind, Point2D, RoomFunction, Wall, WallKind, WindowKind } from "@archon/cbm-ts";
import { distanceMm, projectPointToSegment } from "@archon/cbm-ts";
import type { DesignCommandType } from "@archon/api-client";

export type PaletteCategory =
  | "rooms"
  | "walls"
  | "doors"
  | "windows"
  | "furniture"
  | "kitchen"
  | "bathroom"
  | "lighting"
  | "electrical"
  | "decor"
  | "stairs"
  | "outdoor";

export type CatalogItemKind =
  | "room"
  | "wall"
  | "door"
  | "window"
  | "furniture"
  | "lighting"
  | "electrical"
  | "stair";

export type MountSurface = "floor" | "wall" | "ceiling";

export interface HomeBuilderCatalogItem {
  id: string;
  label: string;
  category: PaletteCategory;
  kind: CatalogItemKind;
  subtitle: string;
  /** Canonical dimensions in integer millimeters. */
  widthMm: number;
  depthMm: number;
  heightMm: number;
  accentColor: string;
  mount: MountSurface;
  /** Optional default elevation above floor (mm); for ceiling items computed from wall height. */
  elevationOffsetMm?: number;
  /** Category-specific CBM attributes. */
  roomFunction?: RoomFunction;
  wallKind?: WallKind;
  wallThicknessMm?: number;
  doorKind?: DoorKind;
  windowKind?: WindowKind;
  sillHeightMm?: number;
  catalogKey?: string;
  recommended?: boolean;
  tags: string[];
  /** Optional lighting/electrical metadata stored in CBM item.metadata. */
  fixtureMeta?: Record<string, unknown>;
}

export interface PaletteCategoryMeta {
  id: PaletteCategory;
  label: string;
  shortLabel: string;
  description: string;
}

export const PALETTE_CATEGORIES: ReadonlyArray<PaletteCategoryMeta> = [
  { id: "rooms", label: "Rooms", shortLabel: "Rooms", description: "Drag complete ready-made rooms onto your floor plan" },
  { id: "walls", label: "Walls", shortLabel: "Walls", description: "Draw exterior boundaries or interior room partitions" },
  { id: "doors", label: "Doors", shortLabel: "Doors", description: "Drag doors directly onto any wall" },
  { id: "windows", label: "Windows", shortLabel: "Windows", description: "Drag windows onto exterior or courtyard walls" },
  { id: "furniture", label: "Furniture", shortLabel: "Furniture", description: "Living room, bedroom, dining & home office pieces" },
  { id: "kitchen", label: "Kitchen", shortLabel: "Kitchen", description: "Counters, modular cabinets, islands & appliances" },
  { id: "bathroom", label: "Bathroom", shortLabel: "Bath", description: "Vanities, showers, tubs & sanitary fixtures" },
  { id: "lighting", label: "Lighting", shortLabel: "Lights", description: "Ceiling lights, pendants, chandeliers & lamps" },
  { id: "electrical", label: "Electrical", shortLabel: "Electric", description: "Ceiling fans, switches, outlets & AC points" },
  { id: "decor", label: "Decoration", shortLabel: "Decor", description: "Rugs, indoor plants, wall art & curtains" },
  { id: "stairs", label: "Stairs", shortLabel: "Stairs", description: "Straight, L-shaped & U-shaped staircases" },
  { id: "outdoor", label: "Outdoor", shortLabel: "Outdoor", description: "Patio seating, planters & outdoor lighting" },
];

export const HOME_BUILDER_CATALOG: ReadonlyArray<HomeBuilderCatalogItem> = [
  // =========================================================================
  // 1. ROOMS (16 ready-made room templates)
  // =========================================================================
  {
    id: "room_living",
    label: "Living Room",
    category: "rooms",
    kind: "room",
    subtitle: "Spacious family lounge",
    widthMm: 4800,
    depthMm: 4000,
    heightMm: 3000,
    accentColor: "#3b82f6",
    mount: "floor",
    roomFunction: "living",
    recommended: true,
    tags: ["lounge", "hall", "drawing", "family"],
  },
  {
    id: "room_master_bedroom",
    label: "Master Bedroom",
    category: "rooms",
    kind: "room",
    subtitle: "King bed & wardrobe fit",
    widthMm: 4200,
    depthMm: 3800,
    heightMm: 3000,
    accentColor: "#10b981",
    mount: "floor",
    roomFunction: "bedroom",
    recommended: true,
    tags: ["master", "suite", "sleep", "bedroom"],
  },
  {
    id: "room_bedroom",
    label: "Bedroom",
    category: "rooms",
    kind: "room",
    subtitle: "Standard double bedroom",
    widthMm: 3600,
    depthMm: 3400,
    heightMm: 3000,
    accentColor: "#14b8a6",
    mount: "floor",
    roomFunction: "bedroom",
    recommended: true,
    tags: ["sleep", "double", "room"],
  },
  {
    id: "room_kids_bedroom",
    label: "Kids Bedroom",
    category: "rooms",
    kind: "room",
    subtitle: "Bed, desk & play space",
    widthMm: 3400,
    depthMm: 3200,
    heightMm: 3000,
    accentColor: "#06b6d4",
    mount: "floor",
    roomFunction: "bedroom",
    tags: ["children", "kids", "bedroom"],
  },
  {
    id: "room_kitchen",
    label: "Kitchen",
    category: "rooms",
    kind: "room",
    subtitle: "Modular cooking layout",
    widthMm: 3600,
    depthMm: 3000,
    heightMm: 3000,
    accentColor: "#f59e0b",
    mount: "floor",
    roomFunction: "kitchen",
    recommended: true,
    tags: ["cook", "modular", "pantry"],
  },
  {
    id: "room_dining",
    label: "Dining Room",
    category: "rooms",
    kind: "room",
    subtitle: "6-seater family dining",
    widthMm: 3600,
    depthMm: 3200,
    heightMm: 3000,
    accentColor: "#eab308",
    mount: "floor",
    roomFunction: "dining",
    tags: ["eat", "table", "dining"],
  },
  {
    id: "room_bathroom",
    label: "Bathroom",
    category: "rooms",
    kind: "room",
    subtitle: "Full bath with shower",
    widthMm: 2400,
    depthMm: 2000,
    heightMm: 3000,
    accentColor: "#0ea5e9",
    mount: "floor",
    roomFunction: "bathroom",
    recommended: true,
    tags: ["bath", "washroom", "shower"],
  },
  {
    id: "room_toilet",
    label: "Powder / Toilet",
    category: "rooms",
    kind: "room",
    subtitle: "Compact guest WC",
    widthMm: 1600,
    depthMm: 1400,
    heightMm: 3000,
    accentColor: "#38bdf8",
    mount: "floor",
    roomFunction: "toilet",
    tags: ["wc", "restroom", "powder"],
  },
  {
    id: "room_study",
    label: "Study Room",
    category: "rooms",
    kind: "room",
    subtitle: "Quiet reading & desk",
    widthMm: 3000,
    depthMm: 2800,
    heightMm: 3000,
    accentColor: "#8b5cf6",
    mount: "floor",
    roomFunction: "study",
    tags: ["library", "reading", "desk"],
  },
  {
    id: "room_home_office",
    label: "Home Office",
    category: "rooms",
    kind: "room",
    subtitle: "Remote work studio",
    widthMm: 3400,
    depthMm: 3000,
    heightMm: 3000,
    accentColor: "#6366f1",
    mount: "floor",
    roomFunction: "office",
    tags: ["work", "wfh", "studio"],
  },
  {
    id: "room_balcony",
    label: "Balcony",
    category: "rooms",
    kind: "room",
    subtitle: "Open-air sit-out",
    widthMm: 3600,
    depthMm: 1600,
    heightMm: 1200,
    accentColor: "#22c55e",
    mount: "floor",
    roomFunction: "balcony",
    tags: ["terrace", "veranda", "outdoor"],
  },
  {
    id: "room_utility",
    label: "Utility Room",
    category: "rooms",
    kind: "room",
    subtitle: "Laundry & wash area",
    widthMm: 2400,
    depthMm: 1800,
    heightMm: 3000,
    accentColor: "#64748b",
    mount: "floor",
    roomFunction: "utility",
    tags: ["laundry", "washing", "service"],
  },
  {
    id: "room_store",
    label: "Store Room",
    category: "rooms",
    kind: "room",
    subtitle: "Pantry & bulk storage",
    widthMm: 2200,
    depthMm: 1800,
    heightMm: 3000,
    accentColor: "#78716c",
    mount: "floor",
    roomFunction: "storage",
    tags: ["closet", "pantry", "storage"],
  },
  {
    id: "room_garage",
    label: "Garage",
    category: "rooms",
    kind: "room",
    subtitle: "Single car parking",
    widthMm: 3600,
    depthMm: 5600,
    heightMm: 3000,
    accentColor: "#475569",
    mount: "floor",
    roomFunction: "garage",
    tags: ["car", "parking", "porch"],
  },
  {
    id: "room_pooja",
    label: "Pooja Room",
    category: "rooms",
    kind: "room",
    subtitle: "Sacred prayer space",
    widthMm: 2000,
    depthMm: 1800,
    heightMm: 3000,
    accentColor: "#f97316",
    mount: "floor",
    roomFunction: "prayer",
    tags: ["mandir", "prayer", "temple", "vastu"],
  },
  {
    id: "room_guest",
    label: "Guest Room",
    category: "rooms",
    kind: "room",
    subtitle: "Comfortable visitor suite",
    widthMm: 3600,
    depthMm: 3200,
    heightMm: 3000,
    accentColor: "#ec4899",
    mount: "floor",
    roomFunction: "bedroom",
    tags: ["visitor", "guest", "bedroom"],
  },

  // =========================================================================
  // 2. WALLS (Simple visual presets)
  // =========================================================================
  {
    id: "wall_exterior_standard",
    label: "Exterior Wall",
    category: "walls",
    kind: "wall",
    subtitle: "Thick outer house wall",
    widthMm: 3000,
    depthMm: 230,
    heightMm: 3000,
    accentColor: "#cbd5e1",
    mount: "floor",
    wallKind: "exterior",
    wallThicknessMm: 230,
    recommended: true,
    tags: ["outer", "boundary", "brick"],
  },
  {
    id: "wall_interior_partition",
    label: "Interior Wall",
    category: "walls",
    kind: "wall",
    subtitle: "Standard room divider",
    widthMm: 3000,
    depthMm: 150,
    heightMm: 3000,
    accentColor: "#94a3b8",
    mount: "floor",
    wallKind: "interior",
    wallThicknessMm: 150,
    recommended: true,
    tags: ["divider", "room", "inside"],
  },
  {
    id: "wall_slim_partition",
    label: "Slim Partition",
    category: "walls",
    kind: "wall",
    subtitle: "Lightweight dry partition",
    widthMm: 2400,
    depthMm: 100,
    heightMm: 3000,
    accentColor: "#64748b",
    mount: "floor",
    wallKind: "partition",
    wallThicknessMm: 100,
    tags: ["gypsum", "glass", "thin"],
  },
  {
    id: "wall_parapet",
    label: "Balcony Railing / Parapet",
    category: "walls",
    kind: "wall",
    subtitle: "Low safety wall (1.1 m)",
    widthMm: 3000,
    depthMm: 150,
    heightMm: 1100,
    accentColor: "#475569",
    mount: "floor",
    wallKind: "parapet",
    wallThicknessMm: 150,
    tags: ["balcony", "terrace", "low"],
  },

  // =========================================================================
  // 3. DOORS (8 visual door types)
  // =========================================================================
  {
    id: "door_single",
    label: "Single Door",
    category: "doors",
    kind: "door",
    subtitle: "Standard room door",
    widthMm: 900,
    depthMm: 150,
    heightMm: 2100,
    accentColor: "#f59e0b",
    mount: "wall",
    doorKind: "single_swing",
    sillHeightMm: 0,
    recommended: true,
    tags: ["bedroom", "interior", "swing"],
  },
  {
    id: "door_main_entrance",
    label: "Main Entrance Door",
    category: "doors",
    kind: "door",
    subtitle: "Grand front entry door",
    widthMm: 1200,
    depthMm: 200,
    heightMm: 2300,
    accentColor: "#d97706",
    mount: "wall",
    doorKind: "single_swing",
    sillHeightMm: 0,
    recommended: true,
    tags: ["front", "entry", "main", "wood"],
  },
  {
    id: "door_double",
    label: "Double Door",
    category: "doors",
    kind: "door",
    subtitle: "Wide twin-leaf opening",
    widthMm: 1600,
    depthMm: 200,
    heightMm: 2200,
    accentColor: "#b45309",
    mount: "wall",
    doorKind: "double_swing",
    sillHeightMm: 0,
    tags: ["french", "wide", "entry"],
  },
  {
    id: "door_sliding",
    label: "Sliding Glass Door",
    category: "doors",
    kind: "door",
    subtitle: "Space-saving slider",
    widthMm: 1800,
    depthMm: 150,
    heightMm: 2200,
    accentColor: "#0ea5e9",
    mount: "wall",
    doorKind: "sliding",
    sillHeightMm: 0,
    recommended: true,
    tags: ["patio", "balcony", "glass"],
  },
  {
    id: "door_pocket",
    label: "Pocket Door",
    category: "doors",
    kind: "door",
    subtitle: "Slides neatly into wall",
    widthMm: 900,
    depthMm: 150,
    heightMm: 2100,
    accentColor: "#8b5cf6",
    mount: "wall",
    doorKind: "pocket",
    sillHeightMm: 0,
    tags: ["compact", "closet", "modern"],
  },
  {
    id: "door_bathroom",
    label: "Bathroom Door",
    category: "doors",
    kind: "door",
    subtitle: "Compact moisture-safe door",
    widthMm: 750,
    depthMm: 150,
    heightMm: 2100,
    accentColor: "#38bdf8",
    mount: "wall",
    doorKind: "single_swing",
    sillHeightMm: 0,
    tags: ["bath", "toilet", "narrow"],
  },
  {
    id: "door_balcony",
    label: "Balcony Door",
    category: "doors",
    kind: "door",
    subtitle: "Glazed balcony access",
    widthMm: 1500,
    depthMm: 150,
    heightMm: 2200,
    accentColor: "#22c55e",
    mount: "wall",
    doorKind: "sliding",
    sillHeightMm: 0,
    tags: ["terrace", "veranda", "glass"],
  },
  {
    id: "door_folding",
    label: "Folding Bi-Fold Door",
    category: "doors",
    kind: "door",
    subtitle: "Opens indoor to outdoor",
    widthMm: 2100,
    depthMm: 150,
    heightMm: 2200,
    accentColor: "#14b8a6",
    mount: "wall",
    doorKind: "folding",
    sillHeightMm: 0,
    tags: ["bifold", "patio", "wide"],
  },

  // =========================================================================
  // 4. WINDOWS (8 visual window types)
  // =========================================================================
  {
    id: "win_single",
    label: "Single Window",
    category: "windows",
    kind: "window",
    subtitle: "Classic casement window",
    widthMm: 900,
    depthMm: 150,
    heightMm: 1200,
    sillHeightMm: 900,
    accentColor: "#38bdf8",
    mount: "wall",
    windowKind: "casement",
    recommended: true,
    tags: ["standard", "room"],
  },
  {
    id: "win_double",
    label: "Double Window",
    category: "windows",
    kind: "window",
    subtitle: "Bright dual-panel view",
    widthMm: 1500,
    depthMm: 150,
    heightMm: 1350,
    sillHeightMm: 850,
    accentColor: "#0ea5e9",
    mount: "wall",
    windowKind: "casement",
    recommended: true,
    tags: ["living", "bedroom", "daylight"],
  },
  {
    id: "win_sliding",
    label: "Sliding Window",
    category: "windows",
    kind: "window",
    subtitle: "Smooth horizontal slider",
    widthMm: 1500,
    depthMm: 150,
    heightMm: 1200,
    sillHeightMm: 900,
    accentColor: "#0284c7",
    mount: "wall",
    windowKind: "sliding",
    recommended: true,
    tags: ["modern", "upvc", "aluminum"],
  },
  {
    id: "win_large_glass",
    label: "Large Picture Window",
    category: "windows",
    kind: "window",
    subtitle: "Panoramic fixed glass",
    widthMm: 2200,
    depthMm: 150,
    heightMm: 1500,
    sillHeightMm: 600,
    accentColor: "#06b6d4",
    mount: "wall",
    windowKind: "fixed",
    tags: ["panoramic", "view", "modern"],
  },
  {
    id: "win_bay",
    label: "Bay Window",
    category: "windows",
    kind: "window",
    subtitle: "Wide feature window",
    widthMm: 2100,
    depthMm: 250,
    heightMm: 1400,
    sillHeightMm: 500,
    accentColor: "#6366f1",
    mount: "wall",
    windowKind: "casement",
    tags: ["seat", "living", "classic"],
  },
  {
    id: "win_corner",
    label: "Corner Window",
    category: "windows",
    kind: "window",
    subtitle: "Place near wall corner",
    widthMm: 1200,
    depthMm: 150,
    heightMm: 1400,
    sillHeightMm: 750,
    accentColor: "#8b5cf6",
    mount: "wall",
    windowKind: "fixed",
    tags: ["architectural", "corner", "modern"],
  },
  {
    id: "win_ventilator",
    label: "Bathroom Ventilator",
    category: "windows",
    kind: "window",
    subtitle: "High louvered air vent",
    widthMm: 600,
    depthMm: 150,
    heightMm: 500,
    sillHeightMm: 1700,
    accentColor: "#14b8a6",
    mount: "wall",
    windowKind: "louvered",
    tags: ["bath", "exhaust", "airflow"],
  },
  {
    id: "win_floor_to_ceiling",
    label: "Floor-to-Ceiling Glass",
    category: "windows",
    kind: "window",
    subtitle: "Full-height daylight wall",
    widthMm: 2400,
    depthMm: 150,
    heightMm: 2400,
    sillHeightMm: 100,
    accentColor: "#2563eb",
    mount: "wall",
    windowKind: "fixed",
    tags: ["luxury", "full height", "glass"],
  },

  // =========================================================================
  // 5. FURNITURE (Living, Bedroom, Dining, Office)
  // =========================================================================
  {
    id: "furn_sofa_3seat",
    label: "3-Seat Sofa",
    category: "furniture",
    kind: "furniture",
    subtitle: "Living room centerpiece",
    widthMm: 2200,
    depthMm: 920,
    heightMm: 820,
    accentColor: "#64748b",
    mount: "floor",
    catalogKey: "sofa_3seat",
    recommended: true,
    tags: ["living", "couch", "seating"],
  },
  {
    id: "furn_sofa_lshape",
    label: "L-Shaped Sofa",
    category: "furniture",
    kind: "furniture",
    subtitle: "Corner sectional lounge",
    widthMm: 2600,
    depthMm: 1750,
    heightMm: 820,
    accentColor: "#475569",
    mount: "floor",
    catalogKey: "sofa_lshape",
    recommended: true,
    tags: ["living", "sectional", "corner"],
  },
  {
    id: "furn_armchair",
    label: "Accent Chair",
    category: "furniture",
    kind: "furniture",
    subtitle: "Single lounge armchair",
    widthMm: 850,
    depthMm: 850,
    heightMm: 800,
    accentColor: "#94a3b8",
    mount: "floor",
    catalogKey: "armchair",
    tags: ["living", "chair", "reading"],
  },
  {
    id: "furn_coffee_table",
    label: "Coffee Table",
    category: "furniture",
    kind: "furniture",
    subtitle: "Center lounge table",
    widthMm: 1200,
    depthMm: 650,
    heightMm: 420,
    accentColor: "#a47551",
    mount: "floor",
    catalogKey: "coffee_table",
    tags: ["living", "center table"],
  },
  {
    id: "furn_tv_unit",
    label: "TV Console & TV",
    category: "furniture",
    kind: "furniture",
    subtitle: "Media cabinet + 55\" TV",
    widthMm: 1800,
    depthMm: 450,
    heightMm: 1250,
    accentColor: "#334155",
    mount: "floor",
    catalogKey: "tv_unit",
    recommended: true,
    tags: ["living", "television", "entertainment"],
  },
  {
    id: "furn_bookshelf",
    label: "Bookshelf",
    category: "furniture",
    kind: "furniture",
    subtitle: "Open display storage",
    widthMm: 1000,
    depthMm: 350,
    heightMm: 1900,
    accentColor: "#8b6f4e",
    mount: "floor",
    catalogKey: "bookshelf",
    tags: ["study", "living", "storage"],
  },
  {
    id: "furn_bed_king",
    label: "King-Size Bed",
    category: "furniture",
    kind: "furniture",
    subtitle: "Master bedroom bed",
    widthMm: 1950,
    depthMm: 2150,
    heightMm: 1100,
    accentColor: "#7c5b3e",
    mount: "floor",
    catalogKey: "bed_king",
    recommended: true,
    tags: ["bedroom", "master", "sleep"],
  },
  {
    id: "furn_bed_queen",
    label: "Double / Queen Bed",
    category: "furniture",
    kind: "furniture",
    subtitle: "Standard 2-person bed",
    widthMm: 1650,
    depthMm: 2100,
    heightMm: 1050,
    accentColor: "#926c4b",
    mount: "floor",
    catalogKey: "bed_queen",
    recommended: true,
    tags: ["bedroom", "sleep"],
  },
  {
    id: "furn_bed_single",
    label: "Single Bed",
    category: "furniture",
    kind: "furniture",
    subtitle: "Kids or guest bed",
    widthMm: 1050,
    depthMm: 2050,
    heightMm: 950,
    accentColor: "#a67c52",
    mount: "floor",
    catalogKey: "bed_single",
    tags: ["kids", "guest", "bedroom"],
  },
  {
    id: "furn_wardrobe",
    label: "Wardrobe Closet",
    category: "furniture",
    kind: "furniture",
    subtitle: "Full-height clothes storage",
    widthMm: 1600,
    depthMm: 600,
    heightMm: 2200,
    accentColor: "#b08968",
    mount: "floor",
    catalogKey: "wardrobe",
    tags: ["bedroom", "almirah", "storage"],
  },
  {
    id: "furn_side_table",
    label: "Bedside Table",
    category: "furniture",
    kind: "furniture",
    subtitle: "Nightstand drawer",
    widthMm: 500,
    depthMm: 450,
    heightMm: 550,
    accentColor: "#a47551",
    mount: "floor",
    catalogKey: "side_table",
    tags: ["bedroom", "nightstand"],
  },
  {
    id: "furn_dressing_table",
    label: "Dressing Table",
    category: "furniture",
    kind: "furniture",
    subtitle: "Vanity desk with mirror",
    widthMm: 1000,
    depthMm: 480,
    heightMm: 1650,
    accentColor: "#c09876",
    mount: "floor",
    catalogKey: "dressing_table",
    tags: ["bedroom", "mirror", "vanity"],
  },
  {
    id: "furn_dining_table",
    label: "Dining Table (6p)",
    category: "furniture",
    kind: "furniture",
    subtitle: "Table with 6 dining chairs",
    widthMm: 1800,
    depthMm: 950,
    heightMm: 760,
    accentColor: "#9c6644",
    mount: "floor",
    catalogKey: "dining_table",
    recommended: true,
    tags: ["dining", "chairs", "eat"],
  },
  {
    id: "furn_desk_office",
    label: "Study / Office Desk",
    category: "furniture",
    kind: "furniture",
    subtitle: "Work desk & task chair",
    widthMm: 1400,
    depthMm: 700,
    heightMm: 750,
    accentColor: "#8b6f4e",
    mount: "floor",
    catalogKey: "desk_office",
    tags: ["office", "study", "work"],
  },

  // =========================================================================
  // 6. KITCHEN
  // =========================================================================
  {
    id: "kit_counter",
    label: "Kitchen Counter",
    category: "kitchen",
    kind: "furniture",
    subtitle: "Modular base + stone top",
    widthMm: 2400,
    depthMm: 650,
    heightMm: 900,
    accentColor: "#d97706",
    mount: "floor",
    catalogKey: "kitchen_counter",
    recommended: true,
    tags: ["cabinet", "modular", "counter"],
  },
  {
    id: "kit_island",
    label: "Kitchen Island",
    category: "kitchen",
    kind: "furniture",
    subtitle: "Center prep & breakfast bar",
    widthMm: 2200,
    depthMm: 950,
    heightMm: 900,
    accentColor: "#334155",
    mount: "floor",
    catalogKey: "kitchen_island",
    recommended: true,
    tags: ["island", "breakfast", "modular"],
  },
  {
    id: "kit_sink",
    label: "Kitchen Sink Unit",
    category: "kitchen",
    kind: "furniture",
    subtitle: "Double-bowl sink counter",
    widthMm: 1000,
    depthMm: 650,
    heightMm: 900,
    accentColor: "#64748b",
    mount: "floor",
    catalogKey: "kitchen_sink",
    tags: ["wash", "plumbing", "sink"],
  },
  {
    id: "kit_stove",
    label: "Hob / Cooking Range",
    category: "kitchen",
    kind: "furniture",
    subtitle: "4-burner cooktop + oven",
    widthMm: 900,
    depthMm: 650,
    heightMm: 900,
    accentColor: "#475569",
    mount: "floor",
    catalogKey: "kitchen_stove",
    tags: ["cooktop", "gas", "oven", "stove"],
  },
  {
    id: "kit_fridge",
    label: "Refrigerator",
    category: "kitchen",
    kind: "furniture",
    subtitle: "Double-door fridge",
    widthMm: 800,
    depthMm: 750,
    heightMm: 1850,
    accentColor: "#94a3b8",
    mount: "floor",
    catalogKey: "refrigerator",
    recommended: true,
    tags: ["fridge", "appliance", "cooling"],
  },
  {
    id: "kit_dishwasher",
    label: "Dishwasher / Microwave",
    category: "kitchen",
    kind: "furniture",
    subtitle: "Built-in appliance module",
    widthMm: 650,
    depthMm: 650,
    heightMm: 900,
    accentColor: "#cbd5e1",
    mount: "floor",
    catalogKey: "dishwasher",
    tags: ["appliance", "microwave", "wash"],
  },

  // =========================================================================
  // 7. BATHROOM
  // =========================================================================
  {
    id: "bath_vanity",
    label: "Wash Basin & Vanity",
    category: "bathroom",
    kind: "furniture",
    subtitle: "Basin counter + mirror",
    widthMm: 900,
    depthMm: 520,
    heightMm: 850,
    accentColor: "#0ea5e9",
    mount: "floor",
    catalogKey: "wash_basin",
    recommended: true,
    tags: ["sink", "mirror", "cabinet"],
  },
  {
    id: "bath_toilet",
    label: "Toilet (WC)",
    category: "bathroom",
    kind: "furniture",
    subtitle: "Modern ceramic WC",
    widthMm: 420,
    depthMm: 680,
    heightMm: 780,
    accentColor: "#f8fafc",
    mount: "floor",
    catalogKey: "toilet_wc",
    recommended: true,
    tags: ["wc", "commode", "sanitary"],
  },
  {
    id: "bath_shower",
    label: "Glass Shower Enclosure",
    category: "bathroom",
    kind: "furniture",
    subtitle: "Walk-in rain shower",
    widthMm: 1000,
    depthMm: 1000,
    heightMm: 2100,
    accentColor: "#38bdf8",
    mount: "floor",
    catalogKey: "shower_enclosure",
    recommended: true,
    tags: ["shower", "wet area", "glass"],
  },
  {
    id: "bath_tub",
    label: "Freestanding Bathtub",
    category: "bathroom",
    kind: "furniture",
    subtitle: "Luxury soaking tub",
    widthMm: 1700,
    depthMm: 800,
    heightMm: 580,
    accentColor: "#e2e8f0",
    mount: "floor",
    catalogKey: "bathtub",
    tags: ["tub", "spa", "luxury"],
  },

  // =========================================================================
  // 8. LIGHTING (Ceiling, Wall & Floor fixtures)
  // =========================================================================
  {
    id: "light_ceiling",
    label: "Ceiling Light",
    category: "lighting",
    kind: "lighting",
    subtitle: "Flush warm LED dome",
    widthMm: 450,
    depthMm: 450,
    heightMm: 100,
    accentColor: "#fbbf24",
    mount: "ceiling",
    catalogKey: "light_ceiling",
    recommended: true,
    tags: ["led", "ceiling", "ambient"],
    fixtureMeta: { fixture_type: "lighting", mount: "ceiling", lumens: 1600, color_temp_k: 3000 },
  },
  {
    id: "light_recessed",
    label: "Recessed Downlight",
    category: "lighting",
    kind: "lighting",
    subtitle: "Minimalist ceiling spot",
    widthMm: 180,
    depthMm: 180,
    heightMm: 60,
    accentColor: "#fde047",
    mount: "ceiling",
    catalogKey: "light_recessed",
    recommended: true,
    tags: ["spot", "false ceiling", "downlight"],
    fixtureMeta: { fixture_type: "lighting", mount: "ceiling", lumens: 900, color_temp_k: 3000 },
  },
  {
    id: "light_pendant",
    label: "Pendant Light",
    category: "lighting",
    kind: "lighting",
    subtitle: "Hanging dining / island light",
    widthMm: 360,
    depthMm: 360,
    heightMm: 650,
    accentColor: "#f59e0b",
    mount: "ceiling",
    catalogKey: "light_pendant",
    recommended: true,
    tags: ["dining", "kitchen island", "hanging"],
    fixtureMeta: { fixture_type: "lighting", mount: "ceiling", lumens: 1100, color_temp_k: 2700 },
  },
  {
    id: "light_chandelier",
    label: "Chandelier",
    category: "lighting",
    kind: "lighting",
    subtitle: "Statement living centerpiece",
    widthMm: 800,
    depthMm: 800,
    heightMm: 700,
    accentColor: "#eab308",
    mount: "ceiling",
    catalogKey: "light_chandelier",
    tags: ["luxury", "living", "foyer"],
    fixtureMeta: { fixture_type: "lighting", mount: "ceiling", lumens: 2800, color_temp_k: 2700 },
  },
  {
    id: "light_wall_sconce",
    label: "Wall Sconce Light",
    category: "lighting",
    kind: "lighting",
    subtitle: "Warm bedside / hallway glow",
    widthMm: 220,
    depthMm: 160,
    heightMm: 320,
    accentColor: "#fb923c",
    mount: "wall",
    elevationOffsetMm: 1700,
    catalogKey: "light_wall_sconce",
    tags: ["wall", "bedside", "accent"],
    fixtureMeta: { fixture_type: "lighting", mount: "wall", lumens: 600, color_temp_k: 2700 },
  },
  {
    id: "light_led_cove",
    label: "LED Strip / Cove Light",
    category: "lighting",
    kind: "lighting",
    subtitle: "Indirect warm linear strip",
    widthMm: 2000,
    depthMm: 80,
    heightMm: 60,
    accentColor: "#fef08a",
    mount: "ceiling",
    catalogKey: "light_led_strip",
    tags: ["cove", "strip", "modern"],
    fixtureMeta: { fixture_type: "lighting", mount: "ceiling", lumens: 1400, color_temp_k: 3000 },
  },
  {
    id: "light_floor_lamp",
    label: "Floor Lamp",
    category: "lighting",
    kind: "lighting",
    subtitle: "Standing reading lamp",
    widthMm: 400,
    depthMm: 400,
    heightMm: 1600,
    accentColor: "#f59e0b",
    mount: "floor",
    elevationOffsetMm: 0,
    catalogKey: "light_floor_lamp",
    tags: ["corner", "sofa", "reading"],
    fixtureMeta: { fixture_type: "lighting", mount: "floor", lumens: 800, color_temp_k: 2700 },
  },
  {
    id: "light_table_lamp",
    label: "Table Lamp",
    category: "lighting",
    kind: "lighting",
    subtitle: "Nightstand accent lamp",
    widthMm: 280,
    depthMm: 280,
    heightMm: 480,
    accentColor: "#fcd34d",
    mount: "floor",
    elevationOffsetMm: 550,
    catalogKey: "light_table_lamp",
    tags: ["bedside", "desk", "warm"],
    fixtureMeta: { fixture_type: "lighting", mount: "floor", lumens: 450, color_temp_k: 2700 },
  },

  // =========================================================================
  // 9. ELECTRICAL & FANS
  // =========================================================================
  {
    id: "elec_ceiling_fan",
    label: "Ceiling Fan",
    category: "electrical",
    kind: "electrical",
    subtitle: "1200 mm 3-blade ceiling fan",
    widthMm: 1200,
    depthMm: 1200,
    heightMm: 350,
    accentColor: "#38bdf8",
    mount: "ceiling",
    catalogKey: "ceiling_fan",
    recommended: true,
    tags: ["fan", "cooling", "ventilation"],
    fixtureMeta: { fixture_type: "electrical", mount: "ceiling", wattage_w: 55 },
  },
  {
    id: "elec_exhaust_fan",
    label: "Exhaust Fan",
    category: "electrical",
    kind: "electrical",
    subtitle: "Kitchen / bath air extraction",
    widthMm: 300,
    depthMm: 140,
    heightMm: 300,
    accentColor: "#06b6d4",
    mount: "wall",
    elevationOffsetMm: 2100,
    catalogKey: "exhaust_fan",
    recommended: true,
    tags: ["bathroom", "kitchen", "vent"],
    fixtureMeta: { fixture_type: "electrical", mount: "wall", wattage_w: 35 },
  },
  {
    id: "elec_switchboard",
    label: "Switchboard",
    category: "electrical",
    kind: "electrical",
    subtitle: "Room light & fan controls",
    widthMm: 240,
    depthMm: 60,
    heightMm: 160,
    accentColor: "#22c55e",
    mount: "wall",
    elevationOffsetMm: 1200,
    catalogKey: "switchboard",
    recommended: true,
    tags: ["switch", "entry", "bedside"],
    fixtureMeta: { fixture_type: "electrical", mount: "wall" },
  },
  {
    id: "elec_power_socket",
    label: "Power / USB Outlet",
    category: "electrical",
    kind: "electrical",
    subtitle: "16A socket + USB charging",
    widthMm: 180,
    depthMm: 60,
    heightMm: 120,
    accentColor: "#10b981",
    mount: "wall",
    elevationOffsetMm: 450,
    catalogKey: "power_socket",
    tags: ["plug", "usb", "outlet", "tv"],
    fixtureMeta: { fixture_type: "electrical", mount: "wall" },
  },
  {
    id: "elec_ac_point",
    label: "Split AC Unit & Point",
    category: "electrical",
    kind: "electrical",
    subtitle: "High-wall air conditioner",
    widthMm: 950,
    depthMm: 240,
    heightMm: 320,
    accentColor: "#60a5fa",
    mount: "wall",
    elevationOffsetMm: 2200,
    catalogKey: "ac_unit",
    recommended: true,
    tags: ["ac", "hvac", "cooling"],
    fixtureMeta: { fixture_type: "electrical", mount: "wall", wattage_w: 1500 },
  },
  {
    id: "elec_tv_internet",
    label: "TV & Internet Point",
    category: "electrical",
    kind: "electrical",
    subtitle: "Media & Wi-Fi data outlet",
    widthMm: 200,
    depthMm: 60,
    heightMm: 120,
    accentColor: "#8b5cf6",
    mount: "wall",
    elevationOffsetMm: 900,
    catalogKey: "tv_internet_point",
    tags: ["wifi", "router", "media"],
    fixtureMeta: { fixture_type: "electrical", mount: "wall" },
  },

  // =========================================================================
  // 10. DECORATION
  // =========================================================================
  {
    id: "decor_rug",
    label: "Area Rug",
    category: "decor",
    kind: "furniture",
    subtitle: "Woven soft floor rug",
    widthMm: 2400,
    depthMm: 1700,
    heightMm: 20,
    accentColor: "#d6d3d1",
    mount: "floor",
    catalogKey: "area_rug",
    recommended: true,
    tags: ["carpet", "living", "bedroom"],
  },
  {
    id: "decor_plant",
    label: "Indoor Plant",
    category: "decor",
    kind: "furniture",
    subtitle: "Potted fiddle-leaf fig",
    widthMm: 480,
    depthMm: 480,
    heightMm: 1350,
    accentColor: "#22c55e",
    mount: "floor",
    catalogKey: "indoor_plant",
    recommended: true,
    tags: ["greenery", "pot", "biophilic"],
  },
  {
    id: "decor_wall_art",
    label: "Framed Wall Art",
    category: "decor",
    kind: "furniture",
    subtitle: "Gallery canvas frame",
    widthMm: 1100,
    depthMm: 50,
    heightMm: 800,
    accentColor: "#f43f5e",
    mount: "wall",
    elevationOffsetMm: 1300,
    catalogKey: "wall_art",
    tags: ["painting", "frame", "decor"],
  },

  // =========================================================================
  // 11. STAIRS
  // =========================================================================
  {
    id: "stair_straight",
    label: "Straight Staircase",
    category: "stairs",
    kind: "stair",
    subtitle: "Clean single-flight stairs",
    widthMm: 1100,
    depthMm: 3600,
    heightMm: 3000,
    accentColor: "#a8a29e",
    mount: "floor",
    recommended: true,
    tags: ["steps", "duplex", "floor"],
  },

  // =========================================================================
  // 12. OUTDOOR
  // =========================================================================
  {
    id: "out_patio_set",
    label: "Patio Seating Set",
    category: "outdoor",
    kind: "furniture",
    subtitle: "Outdoor balcony chairs + table",
    widthMm: 1600,
    depthMm: 1200,
    heightMm: 760,
    accentColor: "#16a34a",
    mount: "floor",
    catalogKey: "patio_set",
    recommended: true,
    tags: ["garden", "balcony", "terrace"],
  },
  {
    id: "out_lamp",
    label: "Outdoor Garden Light",
    category: "outdoor",
    kind: "lighting",
    subtitle: "Weatherproof path bollard",
    widthMm: 220,
    depthMm: 220,
    heightMm: 850,
    accentColor: "#facc15",
    mount: "floor",
    elevationOffsetMm: 0,
    catalogKey: "outdoor_light",
    tags: ["garden", "exterior", "path"],
    fixtureMeta: { fixture_type: "lighting", mount: "floor", outdoor: true, lumens: 500 },
  },
];

export function filterCatalogItems(options: {
  category?: PaletteCategory;
  search?: string;
  favorites?: ReadonlySet<string>;
  onlyFavorites?: boolean;
}): HomeBuilderCatalogItem[] {
  const q = (options.search ?? "").trim().toLowerCase();
  return HOME_BUILDER_CATALOG.filter((item) => {
    if (options.onlyFavorites && options.favorites && !options.favorites.has(item.id)) {
      return false;
    }
    if (!q && !options.onlyFavorites && options.category && item.category !== options.category) {
      return false;
    }
    if (q) {
      const hay = `${item.label} ${item.subtitle} ${item.category} ${item.tags.join(" ")}`.toLowerCase();
      return hay.includes(q);
    }
    return true;
  });
}

export interface ResolvedDropAction {
  valid: boolean;
  reason?: string;
  snappedPoint: Point2D;
  targetWallId?: string;
  targetWallOffsetMm?: number;
  previewBox?: { x: number; y: number; widthMm: number; depthMm: number };
  command?: { type: DesignCommandType; payload: Record<string, unknown> };
  activateWallTool?: { kind: WallKind; thicknessMm: number };
}

function findClosestWall(
  model: BuildingModel,
  levelId: string,
  pt: Point2D,
  maxDistMm: number
): { wall: Wall; offsetMm: number; point: Point2D; wallLengthMm: number } | null {
  let best: { wall: Wall; offsetMm: number; point: Point2D; wallLengthMm: number; dist: number } | null = null;
  for (const wall of Object.values(model.walls)) {
    if (wall.level_id !== levelId) continue;
    const ja = model.wall_joints[wall.start_joint_id];
    const jb = model.wall_joints[wall.end_joint_id];
    if (!ja || !jb) continue;
    const proj = projectPointToSegment(pt, ja.position, jb.position);
    const wallLen = Math.round(distanceMm(ja.position, jb.position));
    if (proj.dist <= maxDistMm && (!best || proj.dist < best.dist)) {
      best = {
        wall,
        offsetMm: Math.round(proj.t * wallLen),
        point: proj.point,
        wallLengthMm: wallLen,
        dist: proj.dist,
      };
    }
  }
  return best;
}

/**
 * Pure, deterministic resolver translating a drag-and-drop catalog item + world cursor
 * into either a validated CBM command + live preview or a friendly rejection message.
 */
export function resolveCatalogDrop(
  model: BuildingModel,
  levelId: string,
  item: HomeBuilderCatalogItem,
  worldPoint: Point2D,
  gridStepMm = 250
): ResolvedDropAction {
  const snap = (v: number) => Math.round(v / gridStepMm) * gridStepMm;
  const snapped: Point2D = { x: snap(worldPoint.x), y: snap(worldPoint.y) };
  const level = model.levels[levelId];
  const wallHeightMm = level?.default_wall_height_mm ?? 3000;

  if (item.kind === "wall") {
    return {
      valid: true,
      snappedPoint: snapped,
      activateWallTool: {
        kind: item.wallKind ?? "interior",
        thicknessMm: item.wallThicknessMm ?? 150,
      },
    };
  }

  if (item.kind === "room") {
    let minX = snap(snapped.x - item.widthMm / 2);
    let minY = snap(snapped.y - item.depthMm / 2);

    // Gently snap room edges to existing walls on this level so adjoining rooms align cleanly.
    const snapTol = 400;
    const wallXs: number[] = [];
    const wallYs: number[] = [];
    for (const wall of Object.values(model.walls)) {
      if (wall.level_id !== levelId) continue;
      const ja = model.wall_joints[wall.start_joint_id];
      const jb = model.wall_joints[wall.end_joint_id];
      if (!ja || !jb) continue;
      if (ja.position.x === jb.position.x) wallXs.push(ja.position.x);
      if (ja.position.y === jb.position.y) wallYs.push(ja.position.y);
    }
    for (const wx of wallXs) {
      if (Math.abs(minX - wx) <= snapTol) {
        minX = wx;
        break;
      }
      if (Math.abs(minX + item.widthMm - wx) <= snapTol) {
        minX = wx - item.widthMm;
        break;
      }
    }
    for (const wy of wallYs) {
      if (Math.abs(minY - wy) <= snapTol) {
        minY = wy;
        break;
      }
      if (Math.abs(minY + item.depthMm - wy) <= snapTol) {
        minY = wy - item.depthMm;
        break;
      }
    }

    const start: Point2D = { x: minX, y: minY };
    const end: Point2D = { x: minX + item.widthMm, y: minY + item.depthMm };
    return {
      valid: true,
      snappedPoint: { x: Math.round((start.x + end.x) / 2), y: Math.round((start.y + end.y) / 2) },
      previewBox: { x: start.x, y: start.y, widthMm: item.widthMm, depthMm: item.depthMm },
      command: {
        type: "create_wall_rectangle",
        payload: {
          level_id: levelId,
          start,
          end,
          kind: "exterior",
          thickness_mm: 200,
          room_name: item.label,
          room_function: item.roomFunction ?? "other",
        },
      },
    };
  }

  if (item.kind === "door" || item.kind === "window") {
    const hit = findClosestWall(model, levelId, worldPoint, 650);
    if (!hit) {
      return {
        valid: false,
        reason: `Drag this ${item.kind} closer to a wall to snap it in place.`,
        snappedPoint: snapped,
      };
    }
    const minMargin = Math.ceil(item.widthMm / 2) + 120;
    if (hit.wallLengthMm < item.widthMm + 240) {
      return {
        valid: false,
        reason: `This ${item.label} is too wide for this wall. Choose a longer wall or smaller size.`,
        snappedPoint: hit.point,
        targetWallId: hit.wall.id,
      };
    }
    const clampedOffset = Math.max(minMargin, Math.min(hit.wallLengthMm - minMargin, hit.offsetMm));
    if (item.kind === "door") {
      return {
        valid: true,
        snappedPoint: hit.point,
        targetWallId: hit.wall.id,
        targetWallOffsetMm: clampedOffset,
        command: {
          type: "add_door",
          payload: {
            wall_id: hit.wall.id,
            center_offset_mm: clampedOffset,
            width_mm: item.widthMm,
            height_mm: item.heightMm,
            sill_height_mm: item.sillHeightMm ?? 0,
            kind: item.doorKind ?? "single_swing",
            swing_side: "left",
          },
        },
      };
    }
    return {
      valid: true,
      snappedPoint: hit.point,
      targetWallId: hit.wall.id,
      targetWallOffsetMm: clampedOffset,
      command: {
        type: "add_window",
        payload: {
          wall_id: hit.wall.id,
          center_offset_mm: clampedOffset,
          width_mm: item.widthMm,
          height_mm: item.heightMm,
          sill_height_mm: item.sillHeightMm ?? 900,
          kind: item.windowKind ?? "casement",
        },
      },
    };
  }

  if (item.kind === "stair") {
    const sortedLevels = Object.values(model.levels).sort((a, b) => a.index - b.index);
    const curIdx = sortedLevels.findIndex((lv) => lv.id === levelId);
    const upperLevel = curIdx >= 0 ? sortedLevels[curIdx + 1] : undefined;
    if (!upperLevel) {
      return {
        valid: false,
        reason: "Add a second floor first (+ Floor in the bottom bar) before placing a staircase.",
        snappedPoint: snapped,
      };
    }
    const start: Point2D = { x: snapped.x, y: snap(snapped.y - item.depthMm / 2) };
    const end: Point2D = { x: snapped.x, y: start.y + item.depthMm };
    return {
      valid: true,
      snappedPoint: snapped,
      previewBox: {
        x: snapped.x - Math.round(item.widthMm / 2),
        y: start.y,
        widthMm: item.widthMm,
        depthMm: item.depthMm,
      },
      command: {
        type: "add_staircase",
        payload: {
          base_level_id: levelId,
          top_level_id: upperLevel.id,
          width_mm: item.widthMm,
          kind: "straight",
          walkline: [start, end],
        },
      },
    };
  }

  // Furniture, Kitchen, Bathroom, Lighting, Electrical, Decor, Outdoor -> typed CBM FurnitureItem
  const elevationOffsetMm =
    item.mount === "ceiling"
      ? Math.max(2000, wallHeightMm - item.heightMm)
      : (item.elevationOffsetMm ?? 0);

  return {
    valid: true,
    snappedPoint: snapped,
    previewBox: {
      x: snapped.x - Math.round(item.widthMm / 2),
      y: snapped.y - Math.round(item.depthMm / 2),
      widthMm: item.widthMm,
      depthMm: item.depthMm,
    },
    command: {
      type: "add_furniture",
      payload: {
        level_id: levelId,
        catalog_key: item.catalogKey ?? item.id,
        position: snapped,
        elevation_offset_mm: elevationOffsetMm,
        rotation_deg: 0,
        size: {
          width_mm: item.widthMm,
          depth_mm: item.depthMm,
          height_mm: item.heightMm,
        },
      },
    },
  };
}
