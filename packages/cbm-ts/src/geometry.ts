/**
 * Non-authoritative 2D CAD display geometry, snapping engine, culling, hit-testing,
 * and deterministic SVG export adapter over the Canonical Building Model.
 *
 * The backend Python kernel (archon-geometry) remains the sole authority for
 * validation, area calculation, and persisted mutations.
 */

import type { BuildingModel, ChangeSet, Dimension, Point2D, Wall } from "./types";

export type SnapKind = "joint" | "intersection" | "wall" | "grid" | "none";

export interface SnapSettings {
  gridStepMm: number;
  snapToGrid: boolean;
  snapToEndpoints: boolean;
  snapToIntersections: boolean;
  snapToWalls: boolean;
  orthoLock: boolean;
  angleStepDeg: number | null; // e.g. 15 deg
  toleranceMm: number;
}

export interface SnapResult {
  point: Point2D;
  kind: SnapKind;
  targetId?: string;
}

export interface ViewportBBox {
  minX: number;
  minY: number;
  maxX: number;
  maxY: number;
}

export function distanceMm(a: Point2D, b: Point2D): number {
  return Math.hypot(b.x - a.x, b.y - a.y);
}

export function formatLength(mm: number, unit: "mm" | "m" = "m"): string {
  if (unit === "mm") {
    return `${Math.round(mm)} mm`;
  }
  return `${(mm / 1000).toFixed(2)} m`;
}

export function applyAngleConstraint(
  anchor: Point2D,
  raw: Point2D,
  orthoLock: boolean,
  angleStepDeg: number | null
): Point2D {
  const dx = raw.x - anchor.x;
  const dy = raw.y - anchor.y;
  const dist = Math.hypot(dx, dy);
  if (dist < 1) return raw;

  if (orthoLock) {
    return Math.abs(dx) >= Math.abs(dy)
      ? { x: Math.round(raw.x), y: anchor.y }
      : { x: anchor.x, y: Math.round(raw.y) };
  }
  if (angleStepDeg && angleStepDeg > 0) {
    const rawDeg = (Math.atan2(dy, dx) * 180) / Math.PI;
    const snappedDeg = Math.round(rawDeg / angleStepDeg) * angleStepDeg;
    const rad = (snappedDeg * Math.PI) / 180;
    return {
      x: Math.round(anchor.x + Math.cos(rad) * dist),
      y: Math.round(anchor.y + Math.sin(rad) * dist),
    };
  }
  return { x: Math.round(raw.x), y: Math.round(raw.y) };
}

export function projectPointToSegment(
  p: Point2D,
  a: Point2D,
  b: Point2D
): { point: Point2D; t: number; dist: number } {
  const dx = b.x - a.x;
  const dy = b.y - a.y;
  const lenSq = dx * dx + dy * dy;
  if (lenSq === 0) {
    return { point: a, t: 0, dist: distanceMm(p, a) };
  }
  const t = Math.max(0, Math.min(1, ((p.x - a.x) * dx + (p.y - a.y) * dy) / lenSq));
  const proj = { x: Math.round(a.x + t * dx), y: Math.round(a.y + t * dy) };
  return { point: proj, t, dist: distanceMm(p, proj) };
}

export function snapPoint(
  model: BuildingModel,
  levelId: string,
  rawWorld: Point2D,
  settings: SnapSettings,
  anchor?: Point2D | null
): SnapResult {
  const constrained = anchor
    ? applyAngleConstraint(anchor, rawWorld, settings.orthoLock, settings.angleStepDeg)
    : { x: Math.round(rawWorld.x), y: Math.round(rawWorld.y) };

  // Priority 1: snap to existing wall joints (endpoints)
  if (settings.snapToEndpoints) {
    let bestDist = settings.toleranceMm;
    let best: SnapResult | null = null;
    for (const joint of Object.values(model.wall_joints)) {
      if (joint.level_id !== levelId) continue;
      const d = distanceMm(constrained, joint.position);
      if (d <= bestDist) {
        bestDist = d;
        best = { point: joint.position, kind: "joint", targetId: joint.id };
      }
    }
    if (best) return best;
  }

  // Priority 2: snap to wall centerline
  if (settings.snapToWalls) {
    let bestDist = settings.toleranceMm;
    let best: SnapResult | null = null;
    for (const wall of Object.values(model.walls)) {
      if (wall.level_id !== levelId) continue;
      const ja = model.wall_joints[wall.start_joint_id];
      const jb = model.wall_joints[wall.end_joint_id];
      if (!ja || !jb) continue;
      const proj = projectPointToSegment(constrained, ja.position, jb.position);
      if (proj.dist <= bestDist) {
        bestDist = proj.dist;
        best = { point: proj.point, kind: "wall", targetId: wall.id };
      }
    }
    if (best) return best;
  }

  // Priority 3: snap to grid
  if (settings.snapToGrid && settings.gridStepMm > 0) {
    const step = settings.gridStepMm;
    return {
      point: {
        x: Math.round(constrained.x / step) * step,
        y: Math.round(constrained.y / step) * step,
      },
      kind: "grid",
    };
  }

  return { point: constrained, kind: "none" };
}

export function wallQuadPoints(a: Point2D, b: Point2D, thicknessMm: number): [Point2D, Point2D, Point2D, Point2D] {
  const dx = b.x - a.x;
  const dy = b.y - a.y;
  const len = Math.hypot(dx, dy) || 1;
  const nx = (-dy / len) * (thicknessMm / 2);
  const ny = (dx / len) * (thicknessMm / 2);
  return [
    { x: a.x - nx, y: a.y - ny },
    { x: b.x - nx, y: b.y - ny },
    { x: b.x + nx, y: b.y + ny },
    { x: a.x + nx, y: a.y + ny },
  ];
}

export function isWallVisible(a: Point2D, b: Point2D, thicknessMm: number, viewport: ViewportBBox): boolean {
  const pad = thicknessMm;
  const minX = Math.min(a.x, b.x) - pad;
  const maxX = Math.max(a.x, b.x) + pad;
  const minY = Math.min(a.y, b.y) - pad;
  const maxY = Math.max(a.y, b.y) + pad;
  return !(maxX < viewport.minX || minX > viewport.maxX || maxY < viewport.minY || minY > viewport.maxY);
}

export function resolveDimensionEndpoints(
  model: BuildingModel,
  dim: Dimension
): { start: Point2D; end: Point2D } | null {
  const start =
    dim.start.kind === "point"
      ? dim.start.point
      : model.wall_joints[dim.start.joint_id]?.position ?? null;
  const end =
    dim.end.kind === "point"
      ? dim.end.point
      : model.wall_joints[dim.end.joint_id]?.position ?? null;
  if (!start || !end) return null;
  return { start, end };
}

export function selectWallsInBox(
  model: BuildingModel,
  levelId: string,
  boxStart: Point2D,
  boxEnd: Point2D
): string[] {
  const minX = Math.min(boxStart.x, boxEnd.x);
  const maxX = Math.max(boxStart.x, boxEnd.x);
  const minY = Math.min(boxStart.y, boxEnd.y);
  const maxY = Math.max(boxStart.y, boxEnd.y);
  // CAD convention: left->right = strictly contained; right->left = crossing
  const crossing = boxEnd.x < boxStart.x;
  const selected: string[] = [];

  for (const wall of Object.values(model.walls)) {
    if (wall.level_id !== levelId) continue;
    const ja = model.wall_joints[wall.start_joint_id];
    const jb = model.wall_joints[wall.end_joint_id];
    if (!ja || !jb) continue;
    const inA = ja.position.x >= minX && ja.position.x <= maxX && ja.position.y >= minY && ja.position.y <= maxY;
    const inB = jb.position.x >= minX && jb.position.x <= maxX && jb.position.y >= minY && jb.position.y <= maxY;
    if (crossing ? inA || inB : inA && inB) {
      selected.push(wall.id);
    }
  }
  return selected.sort();
}

/** Pure client-side ChangeSet applier mirroring Python's archon_cbm.apply_changeset. */
export function applyChangeSet(model: BuildingModel, changeset: ChangeSet): BuildingModel {
  if (changeset.base_revision !== model.revision) {
    throw new Error(
      `Stale revision: changeset base ${changeset.base_revision} != model revision ${model.revision}`
    );
  }
  const clone = structuredClone(model) as unknown as Record<string, unknown>;
  for (const op of changeset.ops) {
    if (op.section === "site" || op.section === "metadata") {
      clone[op.section] = structuredClone(op.after);
      continue;
    }
    const collection = clone[op.section] as Record<string, unknown>;
    if (op.op === "add" || op.op === "update") {
      collection[op.id] = structuredClone(op.after);
    } else {
      delete collection[op.id];
    }
  }
  clone.revision = model.revision + 1;
  return clone as unknown as BuildingModel;
}

export function invertChangeSet(changeset: ChangeSet, newChangesetId: string): ChangeSet {
  const inverseOp = { add: "remove", remove: "add", update: "update" } as const;
  return {
    changeset_id: newChangesetId,
    base_revision: changeset.base_revision + 1,
    summary: `Undo: ${changeset.summary}`,
    command_type: "undo",
    ops: [...changeset.ops].reverse().map((op) => ({
      op: inverseOp[op.op],
      section: op.section,
      id: op.id,
      before: op.after ?? null,
      after: op.before ?? null,
    })),
  };
}

/** Generate a clean, scaled, dimensioned architectural SVG sheet for a level. */
export function exportLevelToSvg(
  model: BuildingModel,
  levelId: string,
  roomAreas: Record<string, { area_m2: number; net_outer_ring: number[][] }>
): string {
  const plotPts = model.site.plot.boundary.outer;
  const xs = plotPts.map((p) => p.x);
  const ys = plotPts.map((p) => p.y);
  const minX = Math.min(...xs) - 1000;
  const maxX = Math.max(...xs) + 1000;
  const minY = Math.min(...ys) - 1000;
  const maxY = Math.max(...ys) + 1000;
  const width = maxX - minX;
  const height = maxY - minY;
  // Flip Y so +Y north points UP in architectural drawing space
  const sy = (y: number) => maxY - (y - minY);

  const lines: string[] = [
    `<svg xmlns="http://www.w3.org/2000/svg" viewBox="${minX} ${minY} ${width} ${height}" width="1200" height="${Math.round((1200 * height) / width)}">`,
    `<rect x="${minX}" y="${minY}" width="${width}" height="${height}" fill="#ffffff"/>`,
    `<polygon points="${plotPts.map((p) => `${p.x},${sy(p.y)}`).join(" ")}" fill="#f8fafc" stroke="#64748b" stroke-width="40" stroke-dasharray="250 150"/>`,
  ];

  // Rooms
  for (const room of Object.values(model.rooms)) {
    if (room.level_id !== levelId) continue;
    const derived = roomAreas[room.id];
    if (derived && derived.net_outer_ring.length >= 3) {
      const pts = derived.net_outer_ring.map((p) => `${p[0]},${sy(p[1] ?? 0)}`).join(" ");
      lines.push(`<polygon points="${pts}" fill="#eff6ff" stroke="none"/>`);
      const cx = derived.net_outer_ring.reduce((acc, p) => acc + (p[0] ?? 0), 0) / derived.net_outer_ring.length;
      const cy = derived.net_outer_ring.reduce((acc, p) => acc + (p[1] ?? 0), 0) / derived.net_outer_ring.length;
      lines.push(
        `<text x="${cx}" y="${sy(cy)}" text-anchor="middle" font-family="sans-serif" font-size="260" fill="#0f172a">${room.name}</text>`,
        `<text x="${cx}" y="${sy(cy) + 320}" text-anchor="middle" font-family="monospace" font-size="220" fill="#334155">${derived.area_m2.toFixed(2)} m²</text>`
      );
    }
  }

  // Walls
  for (const wall of Object.values(model.walls) as Wall[]) {
    if (wall.level_id !== levelId) continue;
    const ja = model.wall_joints[wall.start_joint_id];
    const jb = model.wall_joints[wall.end_joint_id];
    if (!ja || !jb) continue;
    const quad = wallQuadPoints(ja.position, jb.position, wall.thickness_mm);
    lines.push(
      `<polygon points="${quad.map((p) => `${p.x},${sy(p.y)}`).join(" ")}" fill="#1e293b" stroke="#0f172a" stroke-width="20"/>`
    );
  }

  // Dimensions
  for (const dim of Object.values(model.dimensions)) {
    if (dim.level_id !== levelId) continue;
    const resolved = resolveDimensionEndpoints(model, dim);
    if (!resolved) continue;
    const { start, end } = resolved;
    const len = distanceMm(start, end);
    const mx = (start.x + end.x) / 2;
    const my = (start.y + end.y) / 2;
    lines.push(
      `<line x1="${start.x}" y1="${sy(start.y)}" x2="${end.x}" y2="${sy(end.y)}" stroke="#2563eb" stroke-width="25"/>`,
      `<text x="${mx}" y="${sy(my) - 120}" text-anchor="middle" font-family="monospace" font-size="220" fill="#1d4ed8">${formatLength(len, "m")}</text>`
    );
  }

  // Title block footer
  const levelName = model.levels[levelId]?.name ?? "Floor Plan";
  lines.push(
    `<text x="${minX + 300}" y="${maxY - 250}" font-family="monospace" font-size="240" fill="#0f172a">ARCHON AI · ${model.metadata.name} · ${levelName} · Rev ${model.revision} · Units: mm</text>`,
    "</svg>"
  );
  return lines.join("\n");
}
