import * as THREE from "three";
import type { Level, Roof } from "@archon/cbm-ts";
import { MM_TO_M } from "./coordinates";
import { buildHorizontalPolygonGeometry } from "./slabBuilder";

/**
 * Generates deterministic 3D geometry for all 4 CBM roof kinds (`flat`, `shed`, `gable`, `hip`).
 * Sits atop `level.elevation_mm + level.height_mm` (eaves height) with outward overhang.
 */
export function buildRoofGeometry(roof: Roof, level: Level): THREE.BufferGeometry | null {
  const pts = roof.boundary.outer;
  if (pts.length < 3) return null;

  const eavesY = (level.elevation_mm + level.height_mm) * MM_TO_M;
  const thickM = Math.max(0.08, roof.thickness_mm * MM_TO_M);
  const overhangM = roof.overhang_mm * MM_TO_M;

  if (roof.kind === "flat") {
    // Expand rectangular bounds outward by overhang if simple axis-aligned, else extrude polygon
    const expanded = expandPolygonOutward(pts, roof.overhang_mm);
    return buildHorizontalPolygonGeometry(
      expanded,
      [],
      roof.thickness_mm,
      level.elevation_mm + level.height_mm + roof.thickness_mm
    );
  }

  // Compute oriented bounding frame aligned with ridge_direction_deg (default 0 = along +X)
  const ridgeRad = ((roof.ridge_direction_deg ?? 0) * Math.PI) / 180;
  const cosR = Math.cos(ridgeRad);
  const sinR = Math.sin(ridgeRad);

  let cx = 0;
  let cy = 0;
  for (const p of pts) {
    cx += p.x * MM_TO_M;
    cy += p.y * MM_TO_M;
  }
  cx /= pts.length;
  cy /= pts.length;

  let minU = Infinity;
  let maxU = -Infinity;
  let minV = Infinity;
  let maxV = -Infinity;
  for (const p of pts) {
    const px = p.x * MM_TO_M - cx;
    const py = p.y * MM_TO_M - cy;
    const u = px * cosR + py * sinR;
    const v = -px * sinR + py * cosR;
    if (u < minU) minU = u;
    if (u > maxU) maxU = u;
    if (v < minV) minV = v;
    if (v > maxV) maxV = v;
  }

  const halfL = (maxU - minU) / 2 + overhangM;
  const halfW = (maxV - minV) / 2 + overhangM;
  const slopeRad = (Math.max(5, Math.min(60, roof.slope_deg)) * Math.PI) / 180;

  let geom: THREE.BufferGeometry;

  if (roof.kind === "gable") {
    const ridgeH = halfW * Math.tan(slopeRad);
    // Cross-section in (v, y) extruded along u in [-halfL, +halfL]
    const profile = new THREE.Shape();
    profile.moveTo(-halfW, 0);
    profile.lineTo(0, ridgeH);
    profile.lineTo(halfW, 0);
    profile.lineTo(halfW, thickM);
    profile.lineTo(0, ridgeH + thickM);
    profile.lineTo(-halfW, thickM);
    profile.closePath();

    geom = new THREE.ExtrudeGeometry(profile, {
      depth: halfL * 2,
      bevelEnabled: false,
      curveSegments: 1,
    });
    // Center extrusion along Z, then rotate so ridge runs along local X
    geom.translate(0, 0, -halfL);
    geom.rotateY(Math.PI / 2);
  } else if (roof.kind === "shed") {
    const rise = halfW * 2 * Math.tan(slopeRad);
    const profile = new THREE.Shape();
    profile.moveTo(-halfW, 0);
    profile.lineTo(halfW, rise);
    profile.lineTo(halfW, rise + thickM);
    profile.lineTo(-halfW, thickM);
    profile.closePath();

    geom = new THREE.ExtrudeGeometry(profile, {
      depth: halfL * 2,
      bevelEnabled: false,
      curveSegments: 1,
    });
    geom.translate(0, 0, -halfL);
    geom.rotateY(Math.PI / 2);
  } else {
    // Hip roof: 4 sloped planes meeting at a shorter central ridge
    const ridgeH = Math.min(halfL, halfW) * Math.tan(slopeRad);
    const ridgeHalf = Math.max(0.05, halfL - halfW);

    const v0: [number, number, number] = [-halfL, 0, -halfW];
    const v1: [number, number, number] = [halfL, 0, -halfW];
    const v2: [number, number, number] = [halfL, 0, halfW];
    const v3: [number, number, number] = [-halfL, 0, halfW];
    const r0: [number, number, number] = [-ridgeHalf, ridgeH + thickM, 0];
    const r1: [number, number, number] = [ridgeHalf, ridgeH + thickM, 0];

    const positions = new Float32Array([
      // Front slope (v3, v2, r1) + (v3, r1, r0)
      ...v3, ...v2, ...r1,
      ...v3, ...r1, ...r0,
      // Back slope (v1, v0, r0) + (v1, r0, r1)
      ...v1, ...v0, ...r0,
      ...v1, ...r0, ...r1,
      // Left hip (v0, v3, r0)
      ...v0, ...v3, ...r0,
      // Right hip (v2, v1, r1)
      ...v2, ...v1, ...r1,
      // Soffit base (v0, v1, v2) + (v0, v2, v3)
      ...v0, ...v1, ...v2,
      ...v0, ...v2, ...v3,
    ]);
    geom = new THREE.BufferGeometry();
    geom.setAttribute("position", new THREE.BufferAttribute(positions, 3));
  }

  geom.rotateY(ridgeRad);
  geom.translate(cx, eavesY, -cy);
  geom.computeVertexNormals();
  geom.computeBoundingBox();
  return geom;
}

function expandPolygonOutward(
  pts: ReadonlyArray<{ x: number; y: number }>,
  overhangMm: number
): Array<{ x: number; y: number }> {
  if (overhangMm <= 0) return pts.map((p) => ({ x: p.x, y: p.y }));
  let cx = 0;
  let cy = 0;
  for (const p of pts) {
    cx += p.x;
    cy += p.y;
  }
  cx /= pts.length;
  cy /= pts.length;

  return pts.map((p) => {
    const dx = p.x - cx;
    const dy = p.y - cy;
    const len = Math.hypot(dx, dy) || 1;
    return {
      x: Math.round(p.x + (dx / len) * overhangMm),
      y: Math.round(p.y + (dy / len) * overhangMm),
    };
  });
}
