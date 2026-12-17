import type { BuildingModel } from "@archon/cbm-ts";

export const MM_TO_M = 0.001;

export type Vec3Tuple = [number, number, number];

/**
 * Right-handed coordinate conversion from Canonical Building Model (mm, +X east, +Y north, +Z up)
 * to Three.js world space (metres, +X east, +Y up, -Z north).
 */
export function cbmToThree(xMm: number, yMm: number, zMm = 0): Vec3Tuple {
  return [xMm * MM_TO_M, zMm * MM_TO_M, -yMm * MM_TO_M];
}

export function threeToCbm(xM: number, yM: number, zM: number): { x: number; y: number; z: number } {
  return {
    x: Math.round(xM / MM_TO_M),
    y: Math.round(-zM / MM_TO_M),
    z: Math.round(yM / MM_TO_M),
  };
}

export interface ModelBounds3D {
  center: Vec3Tuple;
  size: Vec3Tuple;
  radius: number;
}

/** Compute deterministic 3D world bounds (metres) encompassing the plot and all levels. */
export function computeModelBounds3D(model: BuildingModel): ModelBounds3D {
  const pts = model.site.plot.boundary.outer;
  let minX = Infinity;
  let maxX = -Infinity;
  let minY = Infinity;
  let maxY = -Infinity;

  for (const p of pts) {
    if (p.x < minX) minX = p.x;
    if (p.x > maxX) maxX = p.x;
    if (p.y < minY) minY = p.y;
    if (p.y > maxY) maxY = p.y;
  }
  for (const j of Object.values(model.wall_joints)) {
    if (j.position.x < minX) minX = j.position.x;
    if (j.position.x > maxX) maxX = j.position.x;
    if (j.position.y < minY) minY = j.position.y;
    if (j.position.y > maxY) maxY = j.position.y;
  }

  if (!Number.isFinite(minX)) {
    minX = 0;
    maxX = 12000;
    minY = 0;
    maxY = 12000;
  }

  let minZ = 0;
  let maxZ = 3200;
  for (const lv of Object.values(model.levels)) {
    if (lv.elevation_mm < minZ) minZ = lv.elevation_mm;
    const top = lv.elevation_mm + lv.height_mm;
    if (top > maxZ) maxZ = top;
  }

  const c = cbmToThree((minX + maxX) / 2, (minY + maxY) / 2, (minZ + maxZ) / 2);
  const sx = Math.max(1, (maxX - minX) * MM_TO_M);
  const sy = Math.max(1, (maxZ - minZ) * MM_TO_M);
  const sz = Math.max(1, (maxY - minY) * MM_TO_M);
  const radius = Math.hypot(sx, sy, sz) * 0.5;
  return { center: c, size: [sx, sy, sz], radius };
}
