import { describe, expect, it } from "vitest";
import { isWallVisible, snapPoint, type SnapSettings } from "../src/geometry";
import type { BuildingModel, Wall, WallJoint } from "../src/types";

function build2000WallModel(): BuildingModel {
  const joints: Record<string, WallJoint> = {};
  const walls: Record<string, Wall> = {};
  const cols = 40;
  const rows = 25;
  const step = 4000;

  for (let r = 0; r <= rows; r++) {
    for (let c = 0; c <= cols; c++) {
      const id = `jnt_${r}_${c}`;
      joints[id] = { id, level_id: "lvl_0", position: { x: c * step, y: r * step } };
    }
  }

  let wCount = 0;
  for (let r = 0; r <= rows; r++) {
    for (let c = 0; c < cols; c++) {
      const id = `wal_h_${wCount++}`;
      walls[id] = {
        id,
        level_id: "lvl_0",
        start_joint_id: `jnt_${r}_${c}`,
        end_joint_id: `jnt_${r}_${c + 1}`,
        kind: r === 0 || r === rows ? "exterior" : "interior",
        thickness_mm: 200,
        is_load_bearing: false,
      };
    }
  }
  for (let r = 0; r < rows; r++) {
    for (let c = 0; c <= cols; c++) {
      const id = `wal_v_${wCount++}`;
      walls[id] = {
        id,
        level_id: "lvl_0",
        start_joint_id: `jnt_${r}_${c}`,
        end_joint_id: `jnt_${r + 1}_${c}`,
        kind: c === 0 || c === cols ? "exterior" : "interior",
        thickness_mm: 200,
        is_load_bearing: false,
      };
    }
  }

  return {
    schema_version: "1.0.0",
    model_id: "mdl_bench",
    project_id: "prj_bench",
    revision: 0,
    units: "mm",
    metadata: { name: "2000-Entity Benchmark" },
    site: {
      id: "sit_0",
      name: "Site",
      true_north_deg: 0,
      plot: {
        id: "plt_0",
        boundary: {
          outer: [
            { x: 0, y: 0 },
            { x: 160000, y: 0 },
            { x: 160000, y: 100000 },
            { x: 0, y: 100000 },
          ],
          holes: [],
        },
        road_edge_indices: [0],
      },
    },
    materials: {},
    wall_assemblies: {},
    buildings: { bld_0: { id: "bld_0", site_id: "sit_0", name: "B", use: "commercial" } },
    levels: {
      lvl_0: {
        id: "lvl_0",
        building_id: "bld_0",
        name: "Ground",
        index: 0,
        elevation_mm: 0,
        height_mm: 3200,
        default_wall_height_mm: 3000,
      },
    },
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
    furniture: {},
    dimensions: {},
    constraints: {},
  };
}

describe("2D CAD 2,000-entity 60 FPS frame-budget benchmark", () => {
  it("culls 2,065 walls and resolves snapping well under the 16.6 ms 60 FPS budget", () => {
    const model = build2000WallModel();
    const wallList = Object.values(model.walls);
    expect(wallList.length).toBeGreaterThanOrEqual(2000);

    const visibleWorld = { minX: 10000, maxX: 40000, minY: 10000, maxY: 35000 };
    const snapCfg: SnapSettings = {
      gridStepMm: 500,
      snapToGrid: true,
      snapToEndpoints: true,
      snapToIntersections: true,
      snapToWalls: true,
      orthoLock: false,
      angleStepDeg: 15,
      toleranceMm: 300,
    };

    // Warm up JIT
    wallList.filter((w) =>
      isWallVisible(
        model.wall_joints[w.start_joint_id]!.position,
        model.wall_joints[w.end_joint_id]!.position,
        w.thickness_mm,
        visibleWorld
      )
    );
    snapPoint(model, "lvl_0", { x: 20120, y: 20080 }, snapCfg);

    const iterations = 20;
    const t0 = performance.now();
    let visibleCount = 0;
    for (let i = 0; i < iterations; i++) {
      visibleCount = 0;
      for (const w of wallList) {
        const ja = model.wall_joints[w.start_joint_id]!;
        const jb = model.wall_joints[w.end_joint_id]!;
        if (isWallVisible(ja.position, jb.position, w.thickness_mm, visibleWorld)) {
          visibleCount++;
        }
      }
      snapPoint(model, "lvl_0", { x: 20120 + i, y: 20080 + i }, snapCfg);
    }
    const avgMs = (performance.now() - t0) / iterations;

    expect(visibleCount).toBeGreaterThan(50);
    expect(visibleCount).toBeLessThan(300);
    // 60 FPS frame budget is 16.67 ms; culling + snapping must stay comfortably below 12 ms
    expect(avgMs).toBeLessThan(12);
  });
});
