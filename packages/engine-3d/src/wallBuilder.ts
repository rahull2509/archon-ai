import * as THREE from "three";
import type { BuildingModel, Door, Wall, WindowEntity } from "@archon/cbm-ts";
import { MM_TO_M, cbmToThree, type Vec3Tuple } from "./coordinates";

export interface WallMeshData {
  wallId: string;
  levelId: string;
  geometry: THREE.BufferGeometry;
  position: Vec3Tuple;
  rotationY: number;
  lengthM: number;
  heightM: number;
  thicknessM: number;
  openingCutoutCount: number;
}

export interface BoxPart {
  key: string;
  size: Vec3Tuple;
  position: Vec3Tuple;
  rotationY?: number;
  materialRole: "frame" | "leaf" | "glass" | "hardware";
}

export interface OpeningMeshData {
  id: string;
  entityKind: "door" | "window";
  wallId: string;
  levelId: string;
  position: Vec3Tuple;
  rotationY: number;
  parts: BoxPart[];
}

interface CutoutRect {
  u0: number;
  u1: number;
  v0: number;
  v1: number;
}

function getWallFrame(model: BuildingModel, wall: Wall) {
  const ja = model.wall_joints[wall.start_joint_id];
  const jb = model.wall_joints[wall.end_joint_id];
  const level = model.levels[wall.level_id];
  if (!ja || !jb || !level) return null;

  const dxMm = jb.position.x - ja.position.x;
  const dyMm = jb.position.y - ja.position.y;
  const lengthMm = Math.hypot(dxMm, dyMm);
  if (lengthMm < 1) return null;

  const heightMm = wall.height_mm ?? level.default_wall_height_mm;
  const baseZMm = level.elevation_mm + (wall.base_offset_mm ?? 0);
  // In Three.js (+X east, -Z north), rotating local +X by rotationY aligns with (dx, -dy)
  const rotationY = Math.atan2(dyMm, dxMm);

  return {
    start: ja.position,
    lengthMm,
    lengthM: lengthMm * MM_TO_M,
    heightMm,
    heightM: heightMm * MM_TO_M,
    thicknessM: wall.thickness_mm * MM_TO_M,
    baseZMm,
    position: cbmToThree(ja.position.x, ja.position.y, baseZMm),
    rotationY,
  };
}

/**
 * Deterministically extrudes a canonical CBM wall with true rectangular cutouts for every
 * attached Door and Window. Geometry is built in local wall space:
 *   u in [0, lengthM] along +X, v in [0, heightM] along +Y, thickness in [-t/2, +t/2] along Z.
 */
export function buildWallMeshData(model: BuildingModel, wall: Wall): WallMeshData | null {
  const frame = getWallFrame(model, wall);
  if (!frame) return null;

  const cutouts: CutoutRect[] = [];
  const collect = (o: { wall_id: string; center_offset_mm: number; width_mm: number; height_mm: number; sill_height_mm: number }) => {
    if (o.wall_id !== wall.id) return;
    const u0 = Math.max(0.015, (o.center_offset_mm - o.width_mm / 2) * MM_TO_M);
    const u1 = Math.min(frame.lengthM - 0.015, (o.center_offset_mm + o.width_mm / 2) * MM_TO_M);
    const v0 = Math.max(0, o.sill_height_mm * MM_TO_M);
    const v1 = Math.min(frame.heightM - 0.015, (o.sill_height_mm + o.height_mm) * MM_TO_M);
    if (u1 - u0 > 0.05 && v1 - v0 > 0.05) {
      cutouts.push({ u0, u1, v0, v1 });
    }
  };

  for (const door of Object.values(model.doors)) collect(door);
  for (const win of Object.values(model.windows)) collect(win);

  // Build wall elevation polygon with true holes (and notched bottom for floor-level doors!)
  cutouts.sort((a, b) => a.u0 - b.u0);

  const shape = new THREE.Shape();
  const floorCutouts = cutouts.filter((c) => c.v0 <= 0.005);
  const interiorHoles = cutouts.filter((c) => c.v0 > 0.005);

  // Trace outer boundary starting at (0, 0), stepping up around floor-level door openings
  shape.moveTo(0, 0);
  for (const c of floorCutouts) {
    shape.lineTo(c.u0, 0);
    shape.lineTo(c.u0, c.v1);
    shape.lineTo(c.u1, c.v1);
    shape.lineTo(c.u1, 0);
  }
  shape.lineTo(frame.lengthM, 0);
  shape.lineTo(frame.lengthM, frame.heightM);
  shape.lineTo(0, frame.heightM);
  shape.closePath();

  // Add interior rectangular holes (windows / elevated openings) wound CW
  for (const h of interiorHoles) {
    const hole = new THREE.Path();
    hole.moveTo(h.u0, h.v0);
    hole.lineTo(h.u0, h.v1);
    hole.lineTo(h.u1, h.v1);
    hole.lineTo(h.u1, h.v0);
    hole.closePath();
    shape.holes.push(hole);
  }

  const geometry = new THREE.ExtrudeGeometry(shape, {
    depth: frame.thicknessM,
    bevelEnabled: false,
    curveSegments: 1,
    steps: 1,
  });
  geometry.translate(0, 0, -frame.thicknessM / 2);
  geometry.computeVertexNormals();
  geometry.computeBoundingBox();

  return {
    wallId: wall.id,
    levelId: wall.level_id,
    geometry,
    position: frame.position,
    rotationY: frame.rotationY,
    lengthM: frame.lengthM,
    heightM: frame.heightM,
    thicknessM: frame.thicknessM,
    openingCutoutCount: cutouts.length,
  };
}

/** Parametric 3D door frame + angled leaf respecting hinge_end and swing_side. */
export function buildDoorMeshData(model: BuildingModel, door: Door): OpeningMeshData | null {
  const wall = model.walls[door.wall_id];
  if (!wall) return null;
  const frame = getWallFrame(model, wall);
  if (!frame) return null;

  const w = door.width_mm * MM_TO_M;
  const h = door.height_mm * MM_TO_M;
  const sill = door.sill_height_mm * MM_TO_M;
  const uCenter = door.center_offset_mm * MM_TO_M;
  const frameDepth = frame.thicknessM + 0.03;
  const jamb = 0.05;
  const leafThick = 0.045;

  const parts: BoxPart[] = [
    {
      key: "jamb-left",
      size: [jamb, h, frameDepth],
      position: [uCenter - w / 2 + jamb / 2, sill + h / 2, 0],
      materialRole: "frame",
    },
    {
      key: "jamb-right",
      size: [jamb, h, frameDepth],
      position: [uCenter + w / 2 - jamb / 2, sill + h / 2, 0],
      materialRole: "frame",
    },
    {
      key: "header",
      size: [w, jamb, frameDepth],
      position: [uCenter, sill + h - jamb / 2, 0],
      materialRole: "frame",
    },
  ];

  if (door.kind !== "cased_opening") {
    const leafW = Math.max(0.2, w - jamb * 2);
    const leafH = Math.max(0.5, h - jamb);
    const swingDir = door.swing_side === "left" ? -1 : 1;
    const openAngle = door.kind === "sliding" || door.kind === "pocket" ? 0 : (35 * Math.PI) / 180;
    const hingeAtStart = door.hinge_end !== "end";

    if (door.kind === "double_swing") {
      const halfW = leafW / 2 - 0.005;
      parts.push(
        {
          key: "leaf-l",
          size: [halfW, leafH, leafThick],
          position: [
            uCenter - leafW / 2 + (halfW / 2) * Math.cos(openAngle),
            sill + leafH / 2,
            swingDir * (halfW / 2) * Math.sin(openAngle),
          ],
          rotationY: -swingDir * openAngle,
          materialRole: "leaf",
        },
        {
          key: "leaf-r",
          size: [halfW, leafH, leafThick],
          position: [
            uCenter + leafW / 2 - (halfW / 2) * Math.cos(openAngle),
            sill + leafH / 2,
            swingDir * (halfW / 2) * Math.sin(openAngle),
          ],
          rotationY: swingDir * openAngle,
          materialRole: "leaf",
        }
      );
    } else {
      const hingeU = hingeAtStart ? uCenter - leafW / 2 : uCenter + leafW / 2;
      const dirSign = hingeAtStart ? 1 : -1;
      parts.push({
        key: "leaf",
        size: [leafW, leafH, leafThick],
        position: [
          hingeU + dirSign * (leafW / 2) * Math.cos(openAngle),
          sill + leafH / 2,
          swingDir * (leafW / 2) * Math.sin(openAngle),
        ],
        rotationY: -dirSign * swingDir * openAngle,
        materialRole: "leaf",
      });
    }
  }

  return {
    id: door.id,
    entityKind: "door",
    wallId: wall.id,
    levelId: wall.level_id,
    position: frame.position,
    rotationY: frame.rotationY,
    parts,
  };
}

/** Parametric 3D window perimeter frame, center mullion, and glazed pane. */
export function buildWindowMeshData(model: BuildingModel, win: WindowEntity): OpeningMeshData | null {
  const wall = model.walls[win.wall_id];
  if (!wall) return null;
  const frame = getWallFrame(model, wall);
  if (!frame) return null;

  const w = win.width_mm * MM_TO_M;
  const h = win.height_mm * MM_TO_M;
  const sill = win.sill_height_mm * MM_TO_M;
  const uCenter = win.center_offset_mm * MM_TO_M;
  const frameDepth = frame.thicknessM + 0.025;
  const bar = 0.045;

  const parts: BoxPart[] = [
    {
      key: "frame-bottom",
      size: [w, bar, frameDepth + 0.03],
      position: [uCenter, sill + bar / 2, 0],
      materialRole: "frame",
    },
    {
      key: "frame-top",
      size: [w, bar, frameDepth],
      position: [uCenter, sill + h - bar / 2, 0],
      materialRole: "frame",
    },
    {
      key: "frame-left",
      size: [bar, h, frameDepth],
      position: [uCenter - w / 2 + bar / 2, sill + h / 2, 0],
      materialRole: "frame",
    },
    {
      key: "frame-right",
      size: [bar, h, frameDepth],
      position: [uCenter + w / 2 - bar / 2, sill + h / 2, 0],
      materialRole: "frame",
    },
    {
      key: "glass",
      size: [Math.max(0.1, w - bar * 2), Math.max(0.1, h - bar * 2), 0.018],
      position: [uCenter, sill + h / 2, 0],
      materialRole: "glass",
    },
  ];

  if (w >= 0.9 && win.kind !== "fixed") {
    parts.push({
      key: "mullion-center",
      size: [0.03, Math.max(0.1, h - bar * 2), frameDepth * 0.6],
      position: [uCenter, sill + h / 2, 0],
      materialRole: "frame",
    });
  }

  return {
    id: win.id,
    entityKind: "window",
    wallId: wall.id,
    levelId: wall.level_id,
    position: frame.position,
    rotationY: frame.rotationY,
    parts,
  };
}
