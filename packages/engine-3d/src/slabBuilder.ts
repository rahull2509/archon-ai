import * as THREE from "three";
import { MM_TO_M } from "./coordinates";

export interface RingPoint {
  x: number;
  y: number;
}

/**
 * Extrudes a horizontal 2D polygon (coordinates in CBM mm) into a 3D slab/floor/ceiling mesh
 * lying flat in Three.js XZ plane with its top surface at ``topElevationMm``.
 */
export function buildHorizontalPolygonGeometry(
  outerRingMm: ReadonlyArray<RingPoint>,
  holesMm: ReadonlyArray<ReadonlyArray<RingPoint>>,
  thicknessMm: number,
  topElevationMm: number
): THREE.BufferGeometry | null {
  if (outerRingMm.length < 3 || thicknessMm <= 0) return null;

  // Shape lives in XY plane; after rotateX(-PI/2), shape (x, y) maps to Three.js (x, 0, -y),
  // which matches CBM (+X east, +Y north -> -Z)!
  const shape = new THREE.Shape();
  const first = outerRingMm[0]!;
  shape.moveTo(first.x * MM_TO_M, first.y * MM_TO_M);
  for (let i = 1; i < outerRingMm.length; i++) {
    const p = outerRingMm[i]!;
    shape.lineTo(p.x * MM_TO_M, p.y * MM_TO_M);
  }
  shape.closePath();

  for (const holeRing of holesMm) {
    if (holeRing.length < 3) continue;
    const hole = new THREE.Path();
    const h0 = holeRing[0]!;
    hole.moveTo(h0.x * MM_TO_M, h0.y * MM_TO_M);
    for (let i = 1; i < holeRing.length; i++) {
      const p = holeRing[i]!;
      hole.lineTo(p.x * MM_TO_M, p.y * MM_TO_M);
    }
    hole.closePath();
    shape.holes.push(hole);
  }

  const thicknessM = thicknessMm * MM_TO_M;
  const geom = new THREE.ExtrudeGeometry(shape, {
    depth: thicknessM,
    bevelEnabled: false,
    curveSegments: 1,
    steps: 1,
  });
  // Extrusion goes from local z=0..thicknessM; rotateX(-PI/2) sends local +Z to world +Y.
  geom.rotateX(-Math.PI / 2);
  // Shift so top face sits at topElevationMm * MM_TO_M
  geom.translate(0, topElevationMm * MM_TO_M - thicknessM, 0);
  geom.computeVertexNormals();
  geom.computeBoundingBox();
  return geom;
}

export function numericRingToPoints(ring: ReadonlyArray<ReadonlyArray<number>>): RingPoint[] {
  const pts: RingPoint[] = [];
  for (const pair of ring) {
    const x = pair[0];
    const y = pair[1];
    if (typeof x === "number" && typeof y === "number") {
      pts.push({ x, y });
    }
  }
  // Strip duplicated closing vertex if present
  if (pts.length >= 2) {
    const first = pts[0]!;
    const last = pts[pts.length - 1]!;
    if (Math.abs(first.x - last.x) < 1e-6 && Math.abs(first.y - last.y) < 1e-6) {
      pts.pop();
    }
  }
  return pts;
}
