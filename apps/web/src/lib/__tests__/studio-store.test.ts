import { beforeEach, describe, expect, it } from "vitest";
import type { BuildingModel } from "@archon/cbm-ts";
import { useStudioStore } from "../studio-store";
import { resolveStudioShortcut } from "../studio-shortcuts";

const sampleModel: BuildingModel = {
  schema_version: "1.0.0",
  model_id: "mdl_1",
  project_id: "prj_1",
  revision: 3,
  units: "mm",
  metadata: { name: "Test Villa" },
  site: {
    id: "sit_1",
    name: "Site",
    true_north_deg: 0,
    plot: {
      id: "plt_1",
      boundary: {
        outer: [
          { x: 0, y: 0 },
          { x: 10000, y: 0 },
          { x: 10000, y: 10000 },
          { x: 0, y: 10000 },
        ],
        holes: [],
      },
      road_edge_indices: [0],
    },
  },
  materials: {},
  wall_assemblies: {},
  buildings: { bld_1: { id: "bld_1", site_id: "sit_1", name: "Main", use: "residential" } },
  levels: {
    lvl_1: {
      id: "lvl_1",
      building_id: "bld_1",
      name: "First Floor",
      index: 1,
      elevation_mm: 3200,
      height_mm: 3200,
      default_wall_height_mm: 3000,
    },
    lvl_0: {
      id: "lvl_0",
      building_id: "bld_1",
      name: "Ground Floor",
      index: 0,
      elevation_mm: 0,
      height_mm: 3200,
      default_wall_height_mm: 3000,
    },
  },
  wall_joints: {},
  walls: {},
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

describe("useStudioStore", () => {
  beforeEach(() => {
    useStudioStore.setState({
      model: null,
      activeLevelId: null,
      selectedIds: [],
      activeTool: "select",
      editorTheme: "dark",
    });
  });

  it("hydrates canonical model and selects lowest-index level by default", () => {
    useStudioStore.getState().hydrateFromServer({
      model: sampleModel,
      derived: {
        plot: {
          area_mm2: 100_000_000,
          area_m2: 100,
          perimeter_mm: 40_000,
          buildable_area_mm2: 64_000_000,
          buildable_area_m2: 64,
          buildable_outer_ring: [],
        },
        rooms: {},
      },
      validationIssues: [],
      canUndo: true,
      canRedo: false,
    });

    const s = useStudioStore.getState();
    expect(s.model?.revision).toBe(3);
    expect(s.activeLevelId).toBe("lvl_0");
    expect(s.canUndo).toBe(true);
    expect(s.canRedo).toBe(false);
    expect(s.saveStatus).toBe("saved");
  });

  it("clears selection on level switch and toggles layers, snap, and theme", () => {
    const store = useStudioStore.getState();
    store.setSelectedIds(["wal_1"]);
    store.setActiveLevelId("lvl_1");
    expect(useStudioStore.getState().selectedIds).toEqual([]);
    expect(useStudioStore.getState().activeLevelId).toBe("lvl_1");

    store.toggleLayer("grid");
    expect(useStudioStore.getState().layers.grid).toBe(false);

    store.updateSnapSettings({ orthoLock: true, gridStepMm: 250 });
    expect(useStudioStore.getState().snapSettings.orthoLock).toBe(true);
    expect(useStudioStore.getState().snapSettings.gridStepMm).toBe(250);

    store.toggleTheme();
    expect(useStudioStore.getState().editorTheme).toBe("light");

    store.setViewMode("split");
    store.setFloorDisplayMode("up_to_active");
    store.toggleCeilings3D();
    store.toggleRoofs3D();
    store.setCameraPreset("walk");
    store.setSunHour(16.5);
    const s3 = useStudioStore.getState();
    expect(s3.viewMode).toBe("split");
    expect(s3.floorDisplayMode).toBe("up_to_active");
    expect(s3.showCeilings3D).toBe(true);
    expect(s3.showRoofs3D).toBe(false);
    expect(s3.cameraPreset).toBe("walk");
    expect(s3.sunHour).toBe(16.5);

    store.toggleCopilot();
    expect(useStudioStore.getState().showCopilot).toBe(true);
    expect(useStudioStore.getState().showIntelligence).toBe(false);
    expect(useStudioStore.getState().showConstruction).toBe(false);
    store.toggleIntelligence();
    expect(useStudioStore.getState().showIntelligence).toBe(true);
    expect(useStudioStore.getState().showCopilot).toBe(false);
    expect(useStudioStore.getState().showConstruction).toBe(false);
    store.toggleConstruction();
    expect(useStudioStore.getState().showConstruction).toBe(true);
    expect(useStudioStore.getState().showIntelligence).toBe(false);
    expect(useStudioStore.getState().showCopilot).toBe(false);
    expect(useStudioStore.getState().showWorkflows).toBe(false);
    store.toggleWorkflows();
    expect(useStudioStore.getState().showWorkflows).toBe(true);
    expect(useStudioStore.getState().showConstruction).toBe(false);
  });
});

describe("resolveStudioShortcut", () => {
  const base = { ctrlKey: false, metaKey: false, shiftKey: false, isEditableTarget: false };

  it("maps CAD drawing tools and viewport shortcuts", () => {
    expect(resolveStudioShortcut({ ...base, key: "w" })).toEqual({ type: "tool", tool: "wall" });
    expect(resolveStudioShortcut({ ...base, key: "B" })).toEqual({ type: "tool", tool: "rect" });
    expect(resolveStudioShortcut({ ...base, key: "d" })).toEqual({ type: "tool", tool: "door" });
    expect(resolveStudioShortcut({ ...base, key: "n" })).toEqual({ type: "tool", tool: "window" });
    expect(resolveStudioShortcut({ ...base, key: "u" })).toEqual({ type: "tool", tool: "furniture" });
    expect(resolveStudioShortcut({ ...base, key: "1" })).toEqual({ type: "view_mode", mode: "2d" });
    expect(resolveStudioShortcut({ ...base, key: "2" })).toEqual({ type: "view_mode", mode: "3d" });
    expect(resolveStudioShortcut({ ...base, key: "3" })).toEqual({ type: "view_mode", mode: "split" });
    expect(resolveStudioShortcut({ ...base, key: "r" })).toEqual({ type: "tool", tool: "room" });
    expect(resolveStudioShortcut({ ...base, key: "t" })).toEqual({ type: "tool", tool: "dimension" });
    expect(resolveStudioShortcut({ ...base, key: "m" })).toEqual({ type: "tool", tool: "measure" });
    expect(resolveStudioShortcut({ ...base, key: "s" })).toEqual({ type: "tool", tool: "split" });
    expect(resolveStudioShortcut({ ...base, key: "x" })).toEqual({ type: "tool", tool: "erase" });
    expect(resolveStudioShortcut({ ...base, key: "h" })).toEqual({ type: "tool", tool: "pan" });
    expect(resolveStudioShortcut({ ...base, key: "f" })).toEqual({ type: "fit" });
    expect(resolveStudioShortcut({ ...base, key: "o" })).toEqual({ type: "toggle_ortho" });
    expect(resolveStudioShortcut({ ...base, key: "Escape" })).toEqual({ type: "escape" });
    expect(resolveStudioShortcut({ ...base, key: "Delete" })).toEqual({ type: "delete_selected" });
  });

  it("maps undo/redo chords and ignores editable inputs", () => {
    expect(resolveStudioShortcut({ ...base, key: "z", ctrlKey: true })).toEqual({ type: "undo" });
    expect(resolveStudioShortcut({ ...base, key: "z", ctrlKey: true, shiftKey: true })).toEqual({
      type: "redo",
    });
    expect(resolveStudioShortcut({ ...base, key: "y", metaKey: true })).toEqual({ type: "redo" });
    expect(resolveStudioShortcut({ ...base, key: "w", isEditableTarget: true })).toBeNull();
  });
});
