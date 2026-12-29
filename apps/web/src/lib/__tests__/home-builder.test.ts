import { describe, expect, it } from "vitest";
import type { BuildingModel } from "@archon/cbm-ts";
import {
  HOME_BUILDER_CATALOG,
  PALETTE_CATEGORIES,
  filterCatalogItems,
  resolveCatalogDrop,
} from "../home-builder-catalog";
import {
  formatFriendlyArea,
  formatFriendlyDimensions,
  formatFriendlyLength,
  translateApiError,
  translateValidationIssue,
} from "../friendly-messages";
import { useStudioStore } from "../studio-store";

function makeTestModel(withWall = true, secondFloor = false): BuildingModel {
  const levels: BuildingModel["levels"] = {
    lvl_01: {
      id: "lvl_01",
      building_id: "bld_01",
      name: "Ground Floor",
      index: 0,
      elevation_mm: 0,
      height_mm: 3200,
      default_wall_height_mm: 3000,
    },
  };
  if (secondFloor) {
    levels.lvl_02 = {
      id: "lvl_02",
      building_id: "bld_01",
      name: "First Floor",
      index: 1,
      elevation_mm: 3200,
      height_mm: 3200,
      default_wall_height_mm: 3000,
    };
  }
  const wallJoints: BuildingModel["wall_joints"] = withWall
    ? {
        jnt_a: { id: "jnt_a", level_id: "lvl_01", position: { x: 2000, y: 2000 } },
        jnt_b: { id: "jnt_b", level_id: "lvl_01", position: { x: 7000, y: 2000 } },
      }
    : {};
  const walls: BuildingModel["walls"] = withWall
    ? {
        wal_01: {
          id: "wal_01",
          level_id: "lvl_01",
          start_joint_id: "jnt_a",
          end_joint_id: "jnt_b",
          kind: "exterior",
          thickness_mm: 200,
          height_mm: 3000,
          is_load_bearing: false,
        },
      }
    : {};
  return {
    schema_version: "1.0.0",
    model_id: "mdl_01",
    project_id: "prj_01",
    revision: 0,
    units: "mm",
    metadata: { name: "Test Home" },
    site: {
      id: "sit_01",
      name: "Main Site",
      true_north_deg: 0,
      plot: {
        id: "plt_01",
        boundary: {
          outer: [
            { x: 0, y: 0 },
            { x: 15000, y: 0 },
            { x: 15000, y: 20000 },
            { x: 0, y: 20000 },
          ],
          holes: [],
        },
        setbacks: {
          front_edge_index: 0,
          front_mm: 2000,
          rear_mm: 1500,
          left_mm: 1500,
          right_mm: 1500,
        },
        road_edge_indices: [0],
      },
    },
    buildings: { bld_01: { id: "bld_01", site_id: "sit_01", name: "Main Home", use: "residential" } },
    levels,
    wall_joints: wallJoints,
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
    materials: {},
    wall_assemblies: {},
    dimensions: {},
    constraints: {},
  };
}

describe("Milestone 1 — Simple Mode & Home Builder Catalog", () => {
  it("defaults Studio store to beginner-friendly Simple Mode and supports Pro toggle", () => {
    const state = useStudioStore.getState();
    expect(state.uiMode).toBe("simple");
    expect(state.displayUnit).toBe("ft");
    expect(state.activePaletteCategory).toBe("rooms");

    state.setUIMode("pro");
    expect(useStudioStore.getState().uiMode).toBe("pro");
    expect(useStudioStore.getState().displayUnit).toBe("m");

    state.setUIMode("simple");
    expect(useStudioStore.getState().uiMode).toBe("simple");
  });

  it("covers all 12 home-builder categories and all 16 required room templates", () => {
    expect(PALETTE_CATEGORIES).toHaveLength(12);
    const rooms = filterCatalogItems({ category: "rooms" });
    expect(rooms).toHaveLength(16);
    const doors = filterCatalogItems({ category: "doors" });
    expect(doors).toHaveLength(8);
    const windows = filterCatalogItems({ category: "windows" });
    expect(windows).toHaveLength(8);

    const searchFan = filterCatalogItems({ search: "ceiling fan" });
    expect(searchFan.some((i) => i.id === "elec_ceiling_fan")).toBe(true);
  });

  it("resolves dragging a Room onto the canvas into an atomic room+walls command with edge snapping", () => {
    const model = makeTestModel(true);
    const living = HOME_BUILDER_CATALOG.find((i) => i.id === "room_living")!;
    // Drop near y=2000 wall edge -> should snap minY cleanly to 2000
    const res = resolveCatalogDrop(model, "lvl_01", living, { x: 4500, y: 4100 }, 250);
    expect(res.valid).toBe(true);
    expect(res.command?.type).toBe("create_wall_rectangle");
    expect(res.command?.payload.room_name).toBe("Living Room");
    expect(res.command?.payload.room_function).toBe("living");
    expect((res.command?.payload.start as { y: number }).y).toBe(2000);
  });

  it("snaps a dragged Door to a nearby wall and rejects dropping a door into open air", () => {
    const model = makeTestModel(true);
    const door = HOME_BUILDER_CATALOG.find((i) => i.id === "door_single")!;

    const validDrop = resolveCatalogDrop(model, "lvl_01", door, { x: 4500, y: 2150 }, 250);
    expect(validDrop.valid).toBe(true);
    expect(validDrop.command?.type).toBe("add_door");
    expect(validDrop.targetWallId).toBe("wal_01");

    const invalidDrop = resolveCatalogDrop(model, "lvl_01", door, { x: 4500, y: 8000 }, 250);
    expect(invalidDrop.valid).toBe(false);
    expect(invalidDrop.reason).toContain("closer to a wall");
  });

  it("places ceiling lights and fans at ceiling elevation and requires a 2nd floor for stairs", () => {
    const singleFloor = makeTestModel(true, false);
    const fan = HOME_BUILDER_CATALOG.find((i) => i.id === "elec_ceiling_fan")!;
    const fanDrop = resolveCatalogDrop(singleFloor, "lvl_01", fan, { x: 4000, y: 4000 }, 250);
    expect(fanDrop.valid).toBe(true);
    expect(fanDrop.command?.type).toBe("add_furniture");
    // 3000mm wall height - 350mm fan height = 2650mm ceiling mount
    expect(fanDrop.command?.payload.elevation_offset_mm).toBe(2650);

    const stair = HOME_BUILDER_CATALOG.find((i) => i.id === "stair_straight")!;
    const blockedStair = resolveCatalogDrop(singleFloor, "lvl_01", stair, { x: 4000, y: 4000 }, 250);
    expect(blockedStair.valid).toBe(false);
    expect(blockedStair.reason).toContain("second floor");

    const twoFloor = makeTestModel(true, true);
    const okStair = resolveCatalogDrop(twoFloor, "lvl_01", stair, { x: 4000, y: 4000 }, 250);
    expect(okStair.valid).toBe(true);
    expect(okStair.command?.type).toBe("add_staircase");
    expect(okStair.command?.payload.top_level_id).toBe("lvl_02");
  });

  it("translates technical geometry errors and formats homeowner-friendly dimensions", () => {
    const msg = translateValidationIssue({
      code: "OPENING_OUT_OF_BOUNDS",
      severity: "error",
      entity_id: "win_01",
      message: "Opening exceeds wall bounds",
      related_ids: [],
    });
    expect(msg.title).toContain("too wide");
    expect(msg.suggestion).toContain("narrower");

    expect(translateApiError("Invalid polygon topology")).toContain("connect cleanly");
    expect(formatFriendlyLength(3048, "ft")).toBe("10'");
    expect(formatFriendlyDimensions(4800, 4000, "m")).toBe("4.80 m × 4.00 m");
    expect(formatFriendlyArea(20, "ft")).toBe("215 sq ft");
  });
});
