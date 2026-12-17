import type { Level, Staircase } from "@archon/cbm-ts";
import { MM_TO_M, cbmToThree, type Vec3Tuple } from "./coordinates";

export interface StairStepPart {
  key: string;
  position: Vec3Tuple;
  size: Vec3Tuple;
  rotationY: number;
}

export interface StaircaseMeshData {
  id: string;
  baseLevelId: string;
  topLevelId: string;
  steps: StairStepPart[];
}

/**
 * Deterministically samples a staircase walkline into individual parametric 3D treads/risers
 * spanning from baseLevel.elevation_mm up to topLevel.elevation_mm.
 */
export function buildStaircaseMeshData(
  stair: Staircase,
  baseLevel: Level,
  topLevel: Level
): StaircaseMeshData | null {
  const pts = stair.walkline.points;
  if (pts.length < 2 || stair.riser_count < 2) return null;

  // Build cumulative polyline arc lengths
  const segLengths: number[] = [];
  let totalLen = 0;
  for (let i = 0; i < pts.length - 1; i++) {
    const a = pts[i]!;
    const b = pts[i + 1]!;
    const seg = Math.hypot(b.x - a.x, b.y - a.y);
    segLengths.push(seg);
    totalLen += seg;
  }
  if (totalLen < 1) return null;

  const totalRiseMm = Math.max(200, topLevel.elevation_mm - baseLevel.elevation_mm);
  const riserMm = totalRiseMm / stair.riser_count;
  const widthM = stair.width_mm * MM_TO_M;
  const treadM = Math.max(0.18, stair.tread_depth_mm * MM_TO_M);
  const stepThickM = Math.max(0.06, riserMm * MM_TO_M);

  const steps: StairStepPart[] = [];

  for (let i = 0; i < stair.riser_count; i++) {
    const frac = (i + 0.5) / stair.riser_count;
    const dist = frac * totalLen;
    let acc = 0;
    let segIdx = 0;
    while (segIdx < segLengths.length - 1 && acc + segLengths[segIdx]! < dist) {
      acc += segLengths[segIdx]!;
      segIdx++;
    }
    const a = pts[segIdx]!;
    const b = pts[segIdx + 1]!;
    const segLen = segLengths[segIdx]! || 1;
    const t = Math.max(0, Math.min(1, (dist - acc) / segLen));

    const xMm = a.x + (b.x - a.x) * t;
    const yMm = a.y + (b.y - a.y) * t;
    const zMm = baseLevel.elevation_mm + (i + 0.5) * riserMm;
    const angle = Math.atan2(b.y - a.y, b.x - a.x);

    steps.push({
      key: `${stair.id}-step-${i}`,
      position: cbmToThree(xMm, yMm, zMm),
      size: [treadM, stepThickM, widthM],
      rotationY: angle,
    });
  }

  return {
    id: stair.id,
    baseLevelId: stair.base_level_id,
    topLevelId: stair.top_level_id,
    steps,
  };
}
