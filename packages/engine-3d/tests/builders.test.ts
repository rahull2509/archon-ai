import { describe, expect, it } from "vitest";
import type { BuildingModel, Level, Roof, Staircase } from "@archon/cbm-ts";
import {
  FURNITURE_CATALOG,
  buildDoorMeshData,
  buildFurnitureMeshData,
  buildHorizontalPolygonGeometry,
  buildRoofGeometry,
  buildStaircaseMeshData,
  buildWallMeshData,
  buildWindowMeshData,
  cbmToThree,
  computeModelBounds3D,
  resolveRoomFloorMaterial,
  resolveWallMaterial,
  threeToCbm,
} from "../src";

function makeSampleModel(): BuildingModel {
  return {
    schema_version: "1.0.0",
    model_id: "mdl_3d_test",
    project_id: "prj_1",
    revision: 1,
    units: "mm",
    metadata: { name: "3D Unit Test House" },
    site: {
      id: "sit_1",
      name: "Site",
      true_north_deg: 0,
      plot: {
        id: "plt_1",
        boundary: {
          outer: [
            { x: 0, y: 0 },
            { x: 12000, y: 0 },
            { x: 12000, y: 12000 },
            { x: 0, y: 12000 },
          ],
          holes: [],
        },
        road_edge_indices: [0],
      },
    },
    materials: {
      mat_stucco: {
        id: "mat_stucco",
        name: "Stucco",
        category: "plaster",
        appearance: { base_color: "#F0EDE5", roughness: 0.8, metalness: 0.0 },
      },
      mat_oak: {
        id: "mat_oak",
        name: "Oak",
        category: "timber",
        appearance: { base_color: "#B88B5A", roughness: 0.6, metalness: 0.0 },
      },
    },
    wall_assemblies: {
      asm_ext: {
        id: "asm_ext",
        name: "Ext",
        layers: [{ material_id: "mat_stucco", thickness_mm: 200, function: "finish_exterior" }],
      },
    },
    buildings: { bld_1: { id: "bld_1", site_id: "sit_1", name: "Main", use: "residential" } },
    levels: {
      lvl_0: {
        id: "lvl_0",
        building_id: "bld_1",
        name: "Ground",
        index: 0,
        elevation_mm: 0,
        height_mm: 3200,
        default_wall_height_mm: 3000,
      },
      lvl_1: {
        id: "lvl_1",
        building_id: "bld_1",
        name: "First",
        index: 1,
        elevation_mm: 3200,
        height_mm: 3200,
        default_wall_height_mm: 3000,
      },
    },
    wall_joints: {
      j0: { id: "j0", level_id: "lvl_0", position: { x: 0, y: 0 } },
      j1: { id: "j1", level_id: "lvl_0", position: { x: 6000, y: 0 } },
    },
    walls: {
      w1: {
        id: "w1",
        level_id: "lvl_0",
        start_joint_id: "j0",
        end_joint_id: "j1",
        kind: "exterior",
        thickness_mm: 200,
        assembly_id: "asm_ext",
        is_load_bearing: true,
      },
    },
    doors: {
      d1: {
        id: "d1",
        wall_id: "w1",
        center_offset_mm: 1500,
        width_mm: 900,
        height_mm: 2100,
        sill_height_mm: 0,
        kind: "single_swing",
        hinge_end: "start",
        swing_side: "left",
      },
    },
    windows: {
      win1: {
        id: "win1",
        wall_id: "w1",
        center_offset_mm: 4200,
        width_mm: 1400,
        height_mm: 1200,
        sill_height_mm: 900,
        kind: "casement",
      },
    },
    rooms: {
      rm1: {
        id: "rm1",
        level_id: "lvl_0",
        name: "Living",
        function: "living",
        boundary_mode: "manual",
        floor_finish_id: "mat_oak",
        boundary: {
          outer: [
            { x: 0, y: 0 },
            { x: 6000, y: 0 },
            { x: 6000, y: 5000 },
            { x: 0, y: 5000 },
          ],
          holes: [],
        },
      },
    },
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

describe("@archon/engine-3d parametric geometry builders", () => {
  it("converts CBM mm coordinates to Three.js metres with exact round-trip", () => {
    const [tx, ty, tz] = cbmToThree(4500, 3200, 2800);
    expect(tx).toBeCloseTo(4.5, 6);
    expect(ty).toBeCloseTo(2.8, 6);
    expect(tz).toBeCloseTo(-3.2, 6);
    expect(threeToCbm(tx, ty, tz)).toEqual({ x: 4500, y: 3200, z: 2800 });
  });

  it("extrudes a wall with true door and window cutouts and exact bounding dimensions", () => {
    const model = makeSampleModel();
    const withOpenings = buildWallMeshData(model, model.walls.w1!);
    expect(withOpenings).not.toBeNull();
    expect(withOpenings!.openingCutoutCount).toBe(2);
    expect(withOpenings!.lengthM).toBeCloseTo(6.0, 5);
    expect(withOpenings!.heightM).toBeCloseTo(3.0, 5);
    expect(withOpenings!.thicknessM).toBeCloseTo(0.2, 5);

    const bbox = withOpenings!.geometry.boundingBox!;
    expect(bbox.min.x).toBeCloseTo(0, 4);
    expect(bbox.max.x).toBeCloseTo(6.0, 4);
    expect(bbox.min.y).toBeCloseTo(0, 4);
    expect(bbox.max.y).toBeCloseTo(3.0, 4);
    expect(bbox.min.z).toBeCloseTo(-0.1, 4);
    expect(bbox.max.z).toBeCloseTo(0.1, 4);

    // Compare against solid wall without openings — cutout wall must have strictly more vertices
    const solidModel: BuildingModel = { ...model, doors: {}, windows: {} };
    const solid = buildWallMeshData(solidModel, solidModel.walls.w1!);
    expect(withOpenings!.geometry.attributes.position!.count).toBeGreaterThan(
      solid!.geometry.attributes.position!.count
    );

    withOpenings!.geometry.dispose();
    solid!.geometry.dispose();
  });

  it("builds parametric door frames + angled leaves and glazed window assemblies", () => {
    const model = makeSampleModel();
    const door = buildDoorMeshData(model, model.doors.d1!);
    const win = buildWindowMeshData(model, model.windows.win1!);
    expect(door).not.toBeNull();
    expect(door!.parts.some((p) => p.materialRole === "leaf")).toBe(true);
    expect(win).not.toBeNull();
    expect(win!.parts.some((p) => p.materialRole === "glass")).toBe(true);
    expect(win!.parts.some((p) => p.key === "mullion-center")).toBe(true);
  });

  it("extrudes horizontal floor slabs at exact level elevation", () => {
    const geom = buildHorizontalPolygonGeometry(
      [
        { x: 0, y: 0 },
        { x: 5000, y: 0 },
        { x: 5000, y: 4000 },
        { x: 0, y: 4000 },
      ],
      [],
      200,
      3200
    );
    expect(geom).not.toBeNull();
    const bb = geom!.boundingBox!;
    expect(bb.max.y).toBeCloseTo(3.2, 4);
    expect(bb.min.y).toBeCloseTo(3.0, 4);
    geom!.dispose();
  });

  it("generates all 4 CBM roof kinds (flat, shed, gable, hip) above level eaves", () => {
    const lv: Level = {
      id: "lvl_0",
      building_id: "bld_1",
      name: "Ground",
      index: 0,
      elevation_mm: 0,
      height_mm: 3200,
      default_wall_height_mm: 3000,
    };
    const boundary = {
      outer: [
        { x: 0, y: 0 },
        { x: 8000, y: 0 },
        { x: 8000, y: 6000 },
        { x: 0, y: 6000 },
      ],
      holes: [],
    };

    for (const kind of ["flat", "shed", "gable", "hip"] as const) {
      const roof: Roof = {
        id: `rf_${kind}`,
        level_id: "lvl_0",
        kind,
        boundary,
        slope_deg: kind === "flat" ? 0 : 25,
        ridge_direction_deg: kind === "gable" || kind === "shed" ? 0 : null,
        overhang_mm: 400,
        thickness_mm: 200,
      };
      const geom = buildRoofGeometry(roof, lv);
      expect(geom).not.toBeNull();
      expect(geom!.attributes.position!.count).toBeGreaterThanOrEqual(24);
      const bb = geom!.boundingBox!;
      expect(bb.min.y).toBeGreaterThanOrEqual(3.15);
      if (kind !== "flat") {
        expect(bb.max.y).toBeGreaterThan(4.2);
      }
      geom!.dispose();
    }
  });

  it("generates monotonic multi-floor staircase steps and all 10 furniture presets", () => {
    const model = makeSampleModel();
    const stair: Staircase = {
      id: "st_1",
      base_level_id: "lvl_0",
      top_level_id: "lvl_1",
      kind: "straight",
      walkline: { points: [{ x: 1000, y: 1000 }, { x: 5000, y: 1000 }] },
      width_mm: 1100,
      riser_count: 16,
      tread_depth_mm: 280,
    };
    const built = buildStaircaseMeshData(stair, model.levels.lvl_0!, model.levels.lvl_1!);
    expect(built).not.toBeNull();
    expect(built!.steps).toHaveLength(16);
    expect(built!.steps[15]!.position[1]).toBeGreaterThan(built!.steps[0]!.position[1]);

    for (const entry of FURNITURE_CATALOG) {
      const mesh = buildFurnitureMeshData(
        {
          id: `f_${entry.key}`,
          level_id: "lvl_0",
          catalog_key: entry.key,
          position: { x: 2000, y: 2000 },
          rotation_deg: 90,
          size: entry.defaultSize,
          elevation_offset_mm: 0,
        },
        model.levels.lvl_0!
      );
      expect(mesh.parts.length).toBeGreaterThanOrEqual(1);
    }
  });

  it("resolves PBR materials from CBM assemblies/finishes and computes 3D bounds", () => {
    const model = makeSampleModel();
    expect(resolveWallMaterial(model, model.walls.w1!).color).toBe("#F0EDE5");
    expect(resolveRoomFloorMaterial(model, model.rooms.rm1!).color).toBe("#B88B5A");
    const bounds = computeModelBounds3D(model);
    expect(bounds.size[0]).toBeCloseTo(12, 3);
    expect(bounds.size[1]).toBeCloseTo(6.4, 3);
    expect(bounds.radius).toBeGreaterThan(6);
  });
});
