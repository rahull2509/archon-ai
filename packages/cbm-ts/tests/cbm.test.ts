import { describe, expect, it } from "vitest";
import {
  applyChangeSet,
  exportLevelToSvg,
  invertChangeSet,
  isWallVisible,
  selectWallsInBox,
  snapPoint,
} from "../src";
import type { BuildingModel, ChangeSet, SnapSettings } from "../src";

const sampleModel: BuildingModel = {
  schema_version: "1.0.0",
  model_id: "mdl_01HF7YAT000000000000000001",
  project_id: "00000000-0000-7000-8000-000000000001",
  revision: 0,
  units: "mm",
  metadata: { name: "Test Plan" },
  site: {
    id: "sit_01HF7YAT000000000000000001",
    name: "Site",
    true_north_deg: 0,
    plot: {
      id: "plt_01HF7YAT000000000000000001",
      boundary: {
        outer: [
          { x: 0, y: 0 },
          { x: 15000, y: 0 },
          { x: 15000, y: 20000 },
          { x: 0, y: 20000 },
        ],
        holes: [],
      },
      road_edge_indices: [0],
    },
  },
  materials: {},
  wall_assemblies: {},
  buildings: { bld_1: { id: "bld_1", site_id: "sit_01HF7YAT000000000000000001", name: "House", use: "residential" } },
  levels: {
    lvl_1: {
      id: "lvl_1",
      building_id: "bld_1",
      name: "Ground",
      index: 0,
      elevation_mm: 0,
      height_mm: 3200,
      default_wall_height_mm: 3000,
    },
  },
  wall_joints: {
    jnt_1: { id: "jnt_1", level_id: "lvl_1", position: { x: 2000, y: 3000 } },
    jnt_2: { id: "jnt_2", level_id: "lvl_1", position: { x: 7000, y: 3000 } },
  },
  walls: {
    wal_1: {
      id: "wal_1",
      level_id: "lvl_1",
      start_joint_id: "jnt_1",
      end_joint_id: "jnt_2",
      kind: "exterior",
      thickness_mm: 200,
      is_load_bearing: true,
    },
  },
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

const defaultSnap: SnapSettings = {
  gridStepMm: 500,
  snapToGrid: true,
  snapToEndpoints: true,
  snapToIntersections: true,
  snapToWalls: true,
  orthoLock: false,
  angleStepDeg: 15,
  toleranceMm: 250,
};

describe("@archon/cbm-ts geometry adapter & ChangeSets", () => {
  it("prioritizes joint > wall > grid snapping and supports ortho lock", () => {
    const sJoint = snapPoint(sampleModel, "lvl_1", { x: 2080, y: 3050 }, defaultSnap);
    expect(sJoint.kind).toBe("joint");
    expect(sJoint.point).toEqual({ x: 2000, y: 3000 });

    const sWall = snapPoint(sampleModel, "lvl_1", { x: 4500, y: 3120 }, defaultSnap);
    expect(sWall.kind).toBe("wall");
    expect(sWall.point).toEqual({ x: 4500, y: 3000 });

    const sGrid = snapPoint(sampleModel, "lvl_1", { x: 4620, y: 8110 }, defaultSnap);
    expect(sGrid.kind).toBe("grid");
    expect(sGrid.point).toEqual({ x: 4500, y: 8000 });

    const sOrtho = snapPoint(
      sampleModel,
      "lvl_1",
      { x: 6400, y: 3400 },
      { ...defaultSnap, snapToEndpoints: false, snapToWalls: false, orthoLock: true },
      { x: 2000, y: 3000 }
    );
    expect(sOrtho.point.y).toBe(3000);
  });

  it("applies and inverts ChangeSets restoring exact original model state", () => {
    const cs: ChangeSet = {
      changeset_id: "cs-1",
      base_revision: 0,
      summary: "Move joint 2",
      ops: [
        {
          op: "update",
          section: "wall_joints",
          id: "jnt_2",
          before: { id: "jnt_2", level_id: "lvl_1", position: { x: 7000, y: 3000 } },
          after: { id: "jnt_2", level_id: "lvl_1", position: { x: 8000, y: 3000 } },
        },
      ],
    };
    const m1 = applyChangeSet(sampleModel, cs);
    expect(m1.revision).toBe(1);
    expect(m1.wall_joints.jnt_2?.position.x).toBe(8000);

    const m2 = applyChangeSet(m1, invertChangeSet(cs, "undo-1"));
    expect(m2.revision).toBe(2);
    expect(m2.wall_joints.jnt_2?.position).toEqual(sampleModel.wall_joints.jnt_2?.position);
  });

  it("handles viewport culling, box selection, and SVG export", () => {
    expect(
      isWallVisible({ x: 2000, y: 3000 }, { x: 7000, y: 3000 }, 200, {
        minX: 0,
        minY: 0,
        maxX: 10000,
        maxY: 10000,
      })
    ).toBe(true);
    expect(
      isWallVisible({ x: 2000, y: 3000 }, { x: 7000, y: 3000 }, 200, {
        minX: 9000,
        minY: 9000,
        maxX: 12000,
        maxY: 12000,
      })
    ).toBe(false);

    // Crossing selection (right->left) selects wall touching only one endpoint
    expect(selectWallsInBox(sampleModel, "lvl_1", { x: 3000, y: 4000 }, { x: 1000, y: 2000 })).toEqual([
      "wal_1",
    ]);
    // Contained selection (left->right) requires both endpoints inside
    expect(selectWallsInBox(sampleModel, "lvl_1", { x: 1000, y: 2000 }, { x: 3000, y: 4000 })).toEqual([]);

    const svg = exportLevelToSvg(sampleModel, "lvl_1", {});
    expect(svg).toContain("<svg");
    expect(svg).toContain("ARCHON AI");
  });
});
