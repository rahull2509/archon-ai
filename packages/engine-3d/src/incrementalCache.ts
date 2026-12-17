import type * as THREE from "three";
import type { BuildingModel } from "@archon/cbm-ts";
import { buildFurnitureMeshData, type FurnitureMeshData } from "./furnitureBuilder";
import {
  resolveRoofMaterial,
  resolveRoomCeilingMaterial,
  resolveRoomFloorMaterial,
  resolveSlabMaterial,
  resolveWallMaterial,
  type PbrMaterialSpec,
} from "./materials";
import { buildRoofGeometry } from "./roofBuilder";
import { buildHorizontalPolygonGeometry, numericRingToPoints } from "./slabBuilder";
import { buildStaircaseMeshData, type StaircaseMeshData } from "./stairBuilder";
import {
  buildDoorMeshData,
  buildWallMeshData,
  buildWindowMeshData,
  type OpeningMeshData,
  type WallMeshData,
} from "./wallBuilder";

export interface DerivedRoomRingInput {
  net_outer_ring: ReadonlyArray<ReadonlyArray<number>>;
}

export interface CachedWallEntry {
  signature: string;
  mesh: WallMeshData;
  material: PbrMaterialSpec;
}

export interface CachedRoomSurfaceEntry {
  signature: string;
  roomId: string;
  levelId: string;
  floorGeometry: THREE.BufferGeometry;
  ceilingGeometry: THREE.BufferGeometry;
  floorMaterial: PbrMaterialSpec;
  ceilingMaterial: PbrMaterialSpec;
}

export interface CachedSlabEntry {
  signature: string;
  slabId: string;
  levelId: string;
  kind: "floor" | "landing" | "ceiling";
  geometry: THREE.BufferGeometry;
  material: PbrMaterialSpec;
}

export interface CachedRoofEntry {
  signature: string;
  roofId: string;
  levelId: string;
  geometry: THREE.BufferGeometry;
  material: PbrMaterialSpec;
}

export interface CachedOpeningEntry {
  signature: string;
  data: OpeningMeshData;
}

export interface CachedStairEntry {
  signature: string;
  data: StaircaseMeshData;
}

export interface CachedFurnitureEntry {
  signature: string;
  data: FurnitureMeshData;
}

export interface Scene3DCache {
  walls: Map<string, CachedWallEntry>;
  openings: Map<string, CachedOpeningEntry>;
  rooms: Map<string, CachedRoomSurfaceEntry>;
  slabs: Map<string, CachedSlabEntry>;
  roofs: Map<string, CachedRoofEntry>;
  stairs: Map<string, CachedStairEntry>;
  furniture: Map<string, CachedFurnitureEntry>;
}

export interface IncrementalUpdateStats {
  rebuilt: number;
  reused: number;
  removed: number;
  elapsedMs: number;
}

export function createEmptyScene3DCache(): Scene3DCache {
  return {
    walls: new Map(),
    openings: new Map(),
    rooms: new Map(),
    slabs: new Map(),
    roofs: new Map(),
    stairs: new Map(),
    furniture: new Map(),
  };
}

export function disposeScene3DCache(cache: Scene3DCache): void {
  for (const w of cache.walls.values()) w.mesh.geometry.dispose();
  for (const r of cache.rooms.values()) {
    r.floorGeometry.dispose();
    r.ceilingGeometry.dispose();
  }
  for (const s of cache.slabs.values()) s.geometry.dispose();
  for (const rf of cache.roofs.values()) rf.geometry.dispose();
}

/**
 * Incrementally synchronizes the 3D geometry cache from the Canonical Building Model.
 * Untouched entities keep their existing BufferGeometries (zero redundant triangulation).
 * Removed or superseded BufferGeometries are deterministically disposed.
 */
export function updateScene3DCache(
  prev: Scene3DCache,
  model: BuildingModel,
  derivedRooms: Readonly<Record<string, DerivedRoomRingInput>>
): { cache: Scene3DCache; stats: IncrementalUpdateStats } {
  const t0 = performance.now();
  let rebuilt = 0;
  let reused = 0;
  let removed = 0;

  const next: Scene3DCache = createEmptyScene3DCache();

  // Pre-group openings by wall_id so wall signatures detect opening mutations in O(1)
  const openingsByWall = new Map<string, string[]>();
  for (const d of Object.values(model.doors)) {
    const arr = openingsByWall.get(d.wall_id) ?? [];
    arr.push(`d:${d.id}:${d.center_offset_mm}:${d.width_mm}:${d.height_mm}:${d.sill_height_mm}`);
    openingsByWall.set(d.wall_id, arr);
  }
  for (const w of Object.values(model.windows)) {
    const arr = openingsByWall.get(w.wall_id) ?? [];
    arr.push(`w:${w.id}:${w.center_offset_mm}:${w.width_mm}:${w.height_mm}:${w.sill_height_mm}`);
    openingsByWall.set(w.wall_id, arr);
  }

  // 1. Walls
  for (const wall of Object.values(model.walls)) {
    const ja = model.wall_joints[wall.start_joint_id];
    const jb = model.wall_joints[wall.end_joint_id];
    const lv = model.levels[wall.level_id];
    if (!ja || !jb || !lv) continue;
    const mat = resolveWallMaterial(model, wall);
    const oSig = (openingsByWall.get(wall.id) ?? []).sort().join("|");
    const sig = `${wall.id}:${ja.position.x},${ja.position.y}:${jb.position.x},${jb.position.y}:${wall.thickness_mm}:${wall.height_mm ?? lv.default_wall_height_mm}:${wall.base_offset_mm ?? 0}:${lv.elevation_mm}:${mat.color}:${mat.roughness}:${mat.metalness}:${oSig}`;

    const existing = prev.walls.get(wall.id);
    if (existing && existing.signature === sig) {
      next.walls.set(wall.id, existing);
      reused++;
    } else {
      existing?.mesh.geometry.dispose();
      const mesh = buildWallMeshData(model, wall);
      if (mesh) {
        next.walls.set(wall.id, { signature: sig, mesh, material: mat });
        rebuilt++;
      }
    }
  }
  for (const [id, old] of prev.walls) {
    if (!next.walls.has(id)) {
      old.mesh.geometry.dispose();
      removed++;
    }
  }

  // 2. Doors & Windows
  for (const door of Object.values(model.doors)) {
    const wall = model.walls[door.wall_id];
    const ja = wall ? model.wall_joints[wall.start_joint_id] : undefined;
    const jb = wall ? model.wall_joints[wall.end_joint_id] : undefined;
    const lv = wall ? model.levels[wall.level_id] : undefined;
    if (!wall || !ja || !jb || !lv) continue;
    const sig = `door:${door.id}:${wall.id}:${ja.position.x},${ja.position.y}:${jb.position.x},${jb.position.y}:${wall.thickness_mm}:${lv.elevation_mm}:${door.center_offset_mm}:${door.width_mm}:${door.height_mm}:${door.sill_height_mm}:${door.kind}:${door.hinge_end}:${door.swing_side}`;
    const existing = prev.openings.get(door.id);
    if (existing && existing.signature === sig) {
      next.openings.set(door.id, existing);
      reused++;
    } else {
      const data = buildDoorMeshData(model, door);
      if (data) {
        next.openings.set(door.id, { signature: sig, data });
        rebuilt++;
      }
    }
  }
  for (const win of Object.values(model.windows)) {
    const wall = model.walls[win.wall_id];
    const ja = wall ? model.wall_joints[wall.start_joint_id] : undefined;
    const jb = wall ? model.wall_joints[wall.end_joint_id] : undefined;
    const lv = wall ? model.levels[wall.level_id] : undefined;
    if (!wall || !ja || !jb || !lv) continue;
    const sig = `win:${win.id}:${wall.id}:${ja.position.x},${ja.position.y}:${jb.position.x},${jb.position.y}:${wall.thickness_mm}:${lv.elevation_mm}:${win.center_offset_mm}:${win.width_mm}:${win.height_mm}:${win.sill_height_mm}:${win.kind}`;
    const existing = prev.openings.get(win.id);
    if (existing && existing.signature === sig) {
      next.openings.set(win.id, existing);
      reused++;
    } else {
      const data = buildWindowMeshData(model, win);
      if (data) {
        next.openings.set(win.id, { signature: sig, data });
        rebuilt++;
      }
    }
  }
  for (const id of prev.openings.keys()) {
    if (!next.openings.has(id)) removed++;
  }

  // 3. Rooms (derived floor + ceiling finishes)
  for (const room of Object.values(model.rooms)) {
    const lv = model.levels[room.level_id];
    if (!lv) continue;
    const dRoom = derivedRooms[room.id];
    const ringPts = dRoom?.net_outer_ring.length
      ? numericRingToPoints(dRoom.net_outer_ring)
      : (room.boundary?.outer ?? []);
    if (ringPts.length < 3) continue;

    const floorMat = resolveRoomFloorMaterial(model, room);
    const ceilMat = resolveRoomCeilingMaterial(model, room);
    const ringKey = ringPts.map((p) => `${Math.round(p.x)},${Math.round(p.y)}`).join(";");
    const sig = `rm:${room.id}:${lv.elevation_mm}:${lv.default_wall_height_mm}:${floorMat.color}:${ceilMat.color}:${ringKey}`;

    const existing = prev.rooms.get(room.id);
    if (existing && existing.signature === sig) {
      next.rooms.set(room.id, existing);
      reused++;
    } else {
      existing?.floorGeometry.dispose();
      existing?.ceilingGeometry.dispose();
      const floorGeometry = buildHorizontalPolygonGeometry(ringPts, [], 150, lv.elevation_mm + 12);
      const ceilingGeometry = buildHorizontalPolygonGeometry(
        ringPts,
        [],
        120,
        lv.elevation_mm + lv.default_wall_height_mm + 120
      );
      if (floorGeometry && ceilingGeometry) {
        next.rooms.set(room.id, {
          signature: sig,
          roomId: room.id,
          levelId: room.level_id,
          floorGeometry,
          ceilingGeometry,
          floorMaterial: floorMat,
          ceilingMaterial: ceilMat,
        });
        rebuilt++;
      }
    }
  }
  for (const [id, old] of prev.rooms) {
    if (!next.rooms.has(id)) {
      old.floorGeometry.dispose();
      old.ceilingGeometry.dispose();
      removed++;
    }
  }

  // 4. Explicit Slabs
  for (const slab of Object.values(model.slabs)) {
    const lv = model.levels[slab.level_id];
    if (!lv) continue;
    const mat = resolveSlabMaterial(model, slab);
    const ptsKey = slab.boundary.outer.map((p) => `${p.x},${p.y}`).join(";");
    const sig = `slab:${slab.id}:${lv.elevation_mm}:${slab.kind}:${slab.thickness_mm}:${slab.top_offset_mm}:${mat.color}:${ptsKey}`;
    const existing = prev.slabs.get(slab.id);
    if (existing && existing.signature === sig) {
      next.slabs.set(slab.id, existing);
      reused++;
    } else {
      existing?.geometry.dispose();
      const geom = buildHorizontalPolygonGeometry(
        slab.boundary.outer,
        slab.boundary.holes,
        slab.thickness_mm,
        lv.elevation_mm + slab.top_offset_mm
      );
      if (geom) {
        next.slabs.set(slab.id, {
          signature: sig,
          slabId: slab.id,
          levelId: slab.level_id,
          kind: slab.kind,
          geometry: geom,
          material: mat,
        });
        rebuilt++;
      }
    }
  }
  for (const [id, old] of prev.slabs) {
    if (!next.slabs.has(id)) {
      old.geometry.dispose();
      removed++;
    }
  }

  // 5. Roofs
  for (const roof of Object.values(model.roofs)) {
    const lv = model.levels[roof.level_id];
    if (!lv) continue;
    const mat = resolveRoofMaterial(model, roof);
    const ptsKey = roof.boundary.outer.map((p) => `${p.x},${p.y}`).join(";");
    const sig = `roof:${roof.id}:${lv.elevation_mm}:${lv.height_mm}:${roof.kind}:${roof.slope_deg}:${roof.ridge_direction_deg ?? ""}:${roof.overhang_mm}:${roof.thickness_mm}:${mat.color}:${ptsKey}`;
    const existing = prev.roofs.get(roof.id);
    if (existing && existing.signature === sig) {
      next.roofs.set(roof.id, existing);
      reused++;
    } else {
      existing?.geometry.dispose();
      const geom = buildRoofGeometry(roof, lv);
      if (geom) {
        next.roofs.set(roof.id, {
          signature: sig,
          roofId: roof.id,
          levelId: roof.level_id,
          geometry: geom,
          material: mat,
        });
        rebuilt++;
      }
    }
  }
  for (const [id, old] of prev.roofs) {
    if (!next.roofs.has(id)) {
      old.geometry.dispose();
      removed++;
    }
  }

  // 6. Staircases
  for (const stair of Object.values(model.staircases)) {
    const baseLv = model.levels[stair.base_level_id];
    const topLv = model.levels[stair.top_level_id];
    if (!baseLv || !topLv) continue;
    const wKey = stair.walkline.points.map((p) => `${p.x},${p.y}`).join(";");
    const sig = `stair:${stair.id}:${baseLv.elevation_mm}:${topLv.elevation_mm}:${stair.kind}:${stair.width_mm}:${stair.riser_count}:${stair.tread_depth_mm}:${wKey}`;
    const existing = prev.stairs.get(stair.id);
    if (existing && existing.signature === sig) {
      next.stairs.set(stair.id, existing);
      reused++;
    } else {
      const data = buildStaircaseMeshData(stair, baseLv, topLv);
      if (data) {
        next.stairs.set(stair.id, { signature: sig, data });
        rebuilt++;
      }
    }
  }
  for (const id of prev.stairs.keys()) {
    if (!next.stairs.has(id)) removed++;
  }

  // 7. Furniture
  for (const item of Object.values(model.furniture)) {
    const lv = model.levels[item.level_id];
    if (!lv) continue;
    const sig = `furn:${item.id}:${lv.elevation_mm}:${item.catalog_key}:${item.position.x},${item.position.y}:${item.rotation_deg}:${item.size.width_mm}x${item.size.depth_mm}x${item.size.height_mm}:${item.elevation_offset_mm}`;
    const existing = prev.furniture.get(item.id);
    if (existing && existing.signature === sig) {
      next.furniture.set(item.id, existing);
      reused++;
    } else {
      const data = buildFurnitureMeshData(item, lv);
      next.furniture.set(item.id, { signature: sig, data });
      rebuilt++;
    }
  }
  for (const id of prev.furniture.keys()) {
    if (!next.furniture.has(id)) removed++;
  }

  return {
    cache: next,
    stats: {
      rebuilt,
      reused,
      removed,
      elapsedMs: performance.now() - t0,
    },
  };
}
