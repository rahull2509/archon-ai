import type { FurnitureItem, Level, Size3D } from "@archon/cbm-ts";
import { MM_TO_M, cbmToThree, type Vec3Tuple } from "./coordinates";

export interface FurnitureCatalogEntry {
  key: string;
  label: string;
  category: "living" | "dining" | "bedroom" | "office" | "kitchen" | "bath";
  defaultSize: Size3D;
}

export const FURNITURE_CATALOG: ReadonlyArray<FurnitureCatalogEntry> = [
  { key: "sofa_3seat", label: "3-Seat Sofa", category: "living", defaultSize: { width_mm: 2200, depth_mm: 920, height_mm: 820 } },
  { key: "armchair", label: "Lounge Armchair", category: "living", defaultSize: { width_mm: 880, depth_mm: 860, height_mm: 800 } },
  { key: "coffee_table", label: "Coffee Table", category: "living", defaultSize: { width_mm: 1200, depth_mm: 650, height_mm: 420 } },
  { key: "dining_table", label: "Dining Table (6p)", category: "dining", defaultSize: { width_mm: 1800, depth_mm: 950, height_mm: 750 } },
  { key: "bed_queen", label: "Queen Bed", category: "bedroom", defaultSize: { width_mm: 1650, depth_mm: 2100, height_mm: 1050 } },
  { key: "wardrobe", label: "Wardrobe Closet", category: "bedroom", defaultSize: { width_mm: 1600, depth_mm: 600, height_mm: 2200 } },
  { key: "desk_office", label: "Studio Desk", category: "office", defaultSize: { width_mm: 1500, depth_mm: 750, height_mm: 740 } },
  { key: "kitchen_island", label: "Kitchen Island", category: "kitchen", defaultSize: { width_mm: 2200, depth_mm: 950, height_mm: 900 } },
  { key: "bathtub", label: "Freestanding Tub", category: "bath", defaultSize: { width_mm: 1700, depth_mm: 800, height_mm: 580 } },
  { key: "toilet_wc", label: "WC Toilet", category: "bath", defaultSize: { width_mm: 420, depth_mm: 680, height_mm: 780 } },
];

export interface FurniturePart {
  key: string;
  size: Vec3Tuple;
  position: Vec3Tuple;
  color: string;
  roughness: number;
  metalness: number;
}

export interface FurnitureMeshData {
  id: string;
  levelId: string;
  catalogKey: string;
  position: Vec3Tuple;
  rotationY: number;
  parts: FurniturePart[];
}

/**
 * Generates deterministic multi-part parametric 3D furniture geometry scaled strictly
 * to the canonical CBM `size` (width_mm, depth_mm, height_mm).
 */
export function buildFurnitureMeshData(item: FurnitureItem, level: Level): FurnitureMeshData {
  const w = item.size.width_mm * MM_TO_M;
  const d = item.size.depth_mm * MM_TO_M;
  const h = item.size.height_mm * MM_TO_M;
  const parts: FurniturePart[] = [];

  if (item.catalog_key === "sofa_3seat" || item.catalog_key === "armchair") {
    const fabric = "#64748B";
    const cushion = "#94A3B8";
    const legH = h * 0.14;
    const seatH = h * 0.32;
    const armW = Math.min(0.18, w * 0.14);
    const backD = d * 0.22;
    parts.push(
      { key: "base", size: [w, seatH, d], position: [0, legH + seatH / 2, 0], color: fabric, roughness: 0.9, metalness: 0.0 },
      { key: "back", size: [w, h - legH - seatH, backD], position: [0, legH + seatH + (h - legH - seatH) / 2, -d / 2 + backD / 2], color: cushion, roughness: 0.88, metalness: 0.0 },
      { key: "arm-l", size: [armW, h * 0.52, d], position: [-w / 2 + armW / 2, legH + h * 0.26, 0], color: fabric, roughness: 0.9, metalness: 0.0 },
      { key: "arm-r", size: [armW, h * 0.52, d], position: [w / 2 - armW / 2, legH + h * 0.26, 0], color: fabric, roughness: 0.9, metalness: 0.0 }
    );
  } else if (item.catalog_key === "coffee_table" || item.catalog_key === "dining_table" || item.catalog_key === "desk_office") {
    const wood = item.catalog_key === "desk_office" ? "#8B6F4E" : "#A47551";
    const metal = "#334155";
    const topT = Math.min(0.055, h * 0.12);
    const legW = 0.05;
    const legH = h - topT;
    parts.push({ key: "top", size: [w, topT, d], position: [0, h - topT / 2, 0], color: wood, roughness: 0.55, metalness: 0.02 });
    const ox = w / 2 - legW * 1.5;
    const oz = d / 2 - legW * 1.5;
    for (const [lx, lz, tag] of [[-ox, -oz, "fl"], [ox, -oz, "fr"], [-ox, oz, "bl"], [ox, oz, "br"]] as const) {
      parts.push({ key: `leg-${tag}`, size: [legW, legH, legW], position: [lx, legH / 2, lz], color: metal, roughness: 0.4, metalness: 0.65 });
    }
  } else if (item.catalog_key === "bed_queen") {
    const frameH = h * 0.24;
    const mattressH = h * 0.26;
    const headD = 0.1;
    parts.push(
      { key: "frame", size: [w, frameH, d], position: [0, frameH / 2, 0], color: "#7C5B3E", roughness: 0.6, metalness: 0.02 },
      { key: "mattress", size: [w * 0.94, mattressH, d * 0.92], position: [0, frameH + mattressH / 2, headD * 0.4], color: "#F1F5F9", roughness: 0.92, metalness: 0.0 },
      { key: "headboard", size: [w, h, headD], position: [0, h / 2, -d / 2 + headD / 2], color: "#5C4033", roughness: 0.58, metalness: 0.02 },
      { key: "pillow-l", size: [w * 0.38, 0.14, 0.38], position: [-w * 0.23, frameH + mattressH + 0.07, -d / 2 + 0.34], color: "#E2E8F0", roughness: 0.95, metalness: 0.0 },
      { key: "pillow-r", size: [w * 0.38, 0.14, 0.38], position: [w * 0.23, frameH + mattressH + 0.07, -d / 2 + 0.34], color: "#E2E8F0", roughness: 0.95, metalness: 0.0 }
    );
  } else if (item.catalog_key === "kitchen_island") {
    const counterT = 0.05;
    parts.push(
      { key: "cabinet", size: [w * 0.94, h - counterT, d * 0.9], position: [0, (h - counterT) / 2, 0], color: "#334155", roughness: 0.65, metalness: 0.05 },
      { key: "countertop", size: [w, counterT, d], position: [0, h - counterT / 2, 0], color: "#E5E7EB", roughness: 0.25, metalness: 0.05 }
    );
  } else if (item.catalog_key === "bathtub") {
    const wallT = 0.08;
    parts.push(
      { key: "base", size: [w, h * 0.22, d], position: [0, h * 0.11, 0], color: "#F8FAFC", roughness: 0.18, metalness: 0.04 },
      { key: "rim-f", size: [w, h * 0.78, wallT], position: [0, h * 0.61, d / 2 - wallT / 2], color: "#F8FAFC", roughness: 0.18, metalness: 0.04 },
      { key: "rim-b", size: [w, h * 0.78, wallT], position: [0, h * 0.61, -d / 2 + wallT / 2], color: "#F8FAFC", roughness: 0.18, metalness: 0.04 },
      { key: "rim-l", size: [wallT, h * 0.78, d], position: [-w / 2 + wallT / 2, h * 0.61, 0], color: "#F8FAFC", roughness: 0.18, metalness: 0.04 },
      { key: "rim-r", size: [wallT, h * 0.78, d], position: [w / 2 - wallT / 2, h * 0.61, 0], color: "#F8FAFC", roughness: 0.18, metalness: 0.04 }
    );
  } else if (item.catalog_key === "toilet_wc") {
    parts.push(
      { key: "bowl", size: [w * 0.9, h * 0.52, d * 0.65], position: [0, h * 0.26, d * 0.15], color: "#F8FAFC", roughness: 0.16, metalness: 0.04 },
      { key: "tank", size: [w, h * 0.95, d * 0.3], position: [0, h * 0.475, -d * 0.35], color: "#F8FAFC", roughness: 0.16, metalness: 0.04 }
    );
  } else {
    // Wardrobe or generic parametric cabinetry
    parts.push(
      { key: "body", size: [w, h, d], position: [0, h / 2, 0], color: "#B08968", roughness: 0.62, metalness: 0.02 }
    );
  }

  return {
    id: item.id,
    levelId: item.level_id,
    catalogKey: item.catalog_key,
    position: cbmToThree(item.position.x, item.position.y, level.elevation_mm + item.elevation_offset_mm),
    rotationY: (item.rotation_deg * Math.PI) / 180,
    parts,
  };
}
