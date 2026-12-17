import { describe, expect, it } from "vitest";
import type { BuildingModel, FurnitureItem, Wall, WallJoint } from "@archon/cbm-ts";
import { createEmptyScene3DCache, disposeScene3DCache, updateScene3DCache } from "../src";

function buildMultiFloorModel(wallGridCols = 10, wallGridRows = 5): BuildingModel {
  const levels = {
    lvl_0: {
      id: "lvl_0",
      building_id: "bld_0",
      name: "Ground",
      index: 0,
      elevation_mm: 0,
      height_mm: 3200,
      default_wall_height_mm: 3000,
    },
    lvl_1: {
      id: "lvl_1",
      building_id: "bld_0",
      name: "First",
      index: 1,
      elevation_mm: 3200,
      height_mm: 3200,
      default_wall_height_mm: 3000,
    },
  };

  const joints: Record<string, WallJoint> = {};
  const walls: Record<string, Wall> = {};
  const furniture: Record<string, FurnitureItem> = {};
  const step = 4000;

  for (const levelId of ["lvl_0", "lvl_1"]) {
    for (let r = 0; r <= wallGridRows; r++) {
      for (let c = 0; c <= wallGridCols; c++) {
        const jid = `${levelId}_j_${r}_${c}`;
        joints[jid] = { id: jid, level_id: levelId, position: { x: c * step, y: r * step } };
      }
    }
    for (let r = 0; r <= wallGridRows; r++) {
      for (let c = 0; c < wallGridCols; c++) {
        const wid = `${levelId}_wh_${r}_${c}`;
        walls[wid] = {
          id: wid,
          level_id: levelId,
          start_joint_id: `${levelId}_j_${r}_${c}`,
          end_joint_id: `${levelId}_j_${r}_${c + 1}`,
          kind: r === 0 || r === wallGridRows ? "exterior" : "interior",
          thickness_mm: 200,
          is_load_bearing: false,
        };
      }
    }
    for (let r = 0; r < wallGridRows; r++) {
      for (let c = 0; c <= wallGridCols; c++) {
        const wid = `${levelId}_wv_${r}_${c}`;
        walls[wid] = {
          id: wid,
          level_id: levelId,
          start_joint_id: `${levelId}_j_${r}_${c}`,
          end_joint_id: `${levelId}_j_${r + 1}_${c}`,
          kind: c === 0 || c === wallGridCols ? "exterior" : "interior",
          thickness_mm: 200,
          is_load_bearing: false,
        };
      }
    }
    for (let i = 0; i < 10; i++) {
      const fid = `${levelId}_f_${i}`;
      furniture[fid] = {
        id: fid,
        level_id: levelId,
        catalog_key: "sofa_3seat",
        position: { x: 2000 + i * 3500, y: 2000 },
        rotation_deg: 0,
        size: { width_mm: 2200, depth_mm: 900, height_mm: 820 },
        elevation_offset_mm: 0,
      };
    }
  }

  return {
    schema_version: "1.0.0",
    model_id: "mdl_inc",
    project_id: "prj_inc",
    revision: 0,
    units: "mm",
    metadata: { name: "Incremental 3D Test" },
    site: {
      id: "sit_0",
      name: "Site",
      true_north_deg: 0,
      plot: {
        id: "plt_0",
        boundary: {
          outer: [
            { x: 0, y: 0 },
            { x: 40000, y: 0 },
            { x: 40000, y: 20000 },
            { x: 0, y: 20000 },
          ],
          holes: [],
        },
        road_edge_indices: [0],
      },
    },
    materials: {},
    wall_assemblies: {},
    buildings: { bld_0: { id: "bld_0", site_id: "sit_0", name: "B", use: "commercial" } },
    levels,
    wall_joints: joints,
    walls,
    doors: {},
    windows: {},
    rooms: {},
    staircases: {},
    columns: {},
    beams: {},
    slabs: {},
    roofs: {},
    furniture,
    dimensions: {},
    constraints: {},
  };
}

describe("3D incremental mesh cache (< 100 ms update gate)", () => {
  it("rebuilds only touched entities and preserves untouched BufferGeometries", () => {
    const model = buildMultiFloorModel();
    const totalEntities = Object.keys(model.walls).length + Object.keys(model.furniture).length;
    expect(totalEntities).toBeGreaterThan(240);

    // 1. Initial cold build
    const init = updateScene3DCache(createEmptyScene3DCache(), model, {});
    expect(init.stats.rebuilt).toBe(totalEntities);
    expect(init.stats.reused).toBe(0);

    const untouchedWallId = "lvl_1_wh_0_0";
    const editedWallId = "lvl_0_wh_0_0";
    const untouchedGeomRef = init.cache.walls.get(untouchedWallId)!.mesh.geometry;

    // 2. Edit 1 single wall thickness -> only 1 entity should rebuild in < 100 ms
    const mutated: BuildingModel = {
      ...model,
      revision: 1,
      walls: {
        ...model.walls,
        [editedWallId]: { ...model.walls[editedWallId]!, thickness_mm: 300 },
      },
    };
    const inc = updateScene3DCache(init.cache, mutated, {});
    expect(inc.stats.rebuilt).toBe(1);
    expect(inc.stats.reused).toBe(totalEntities - 1);
    expect(inc.stats.removed).toBe(0);
    expect(inc.stats.elapsedMs).toBeLessThan(100);
    // Exact object identity preserved for untouched geometry!
    expect(inc.cache.walls.get(untouchedWallId)!.mesh.geometry).toBe(untouchedGeomRef);

    // 3. Delete 1 wall -> removed === 1, rebuilt === 0
    const { [editedWallId]: _deleted, ...remainingWalls } = mutated.walls;
    const afterDel = updateScene3DCache(inc.cache, { ...mutated, walls: remainingWalls }, {});
    expect(afterDel.stats.removed).toBe(1);
    expect(afterDel.stats.rebuilt).toBe(0);

    disposeScene3DCache(afterDel.cache);
  });
});
