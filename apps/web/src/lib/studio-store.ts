"use client";

import { create } from "zustand";
import type { BuildingModel, Point2D, SnapResult, SnapSettings } from "@archon/cbm-ts";
import type { DerivedSummaryDTO, ValidationIssueDTO } from "@archon/api-client";

export type CadTool =
  | "select"
  | "wall"
  | "rect"
  | "room"
  | "door"
  | "window"
  | "dimension"
  | "measure"
  | "split"
  | "erase"
  | "pan";

export interface LayerVisibility {
  grid: boolean;
  plot: boolean;
  walls: boolean;
  openings: boolean;
  rooms: boolean;
  dimensions: boolean;
  validation: boolean;
}

export interface StudioViewport {
  /** Pixels per millimetre (e.g. 0.04 px/mm = 40 px/m). */
  scale: number;
  offsetX: number;
  offsetY: number;
}

export interface StudioState {
  model: BuildingModel | null;
  derived: DerivedSummaryDTO | null;
  validationIssues: ValidationIssueDTO[];
  canUndo: boolean;
  canRedo: boolean;
  saveStatus: "saved" | "saving" | "conflict" | "error";
  statusMessage: string | null;

  activeTool: CadTool;
  activeLevelId: string | null;
  selectedIds: string[];
  layers: LayerVisibility;
  snapSettings: SnapSettings;
  displayUnit: "m" | "mm";
  defaultWallThicknessMm: number;
  defaultWallKind: "exterior" | "interior";
  editorTheme: "dark" | "light";
  showHistory: boolean;
  showCopilot: boolean;

  viewport: StudioViewport;
  cursorWorld: Point2D;
  activeSnap: SnapResult | null;
  numericInput: string;

  hydrateFromServer: (payload: {
    model: BuildingModel;
    derived: DerivedSummaryDTO;
    validationIssues: ValidationIssueDTO[];
    canUndo: boolean;
    canRedo: boolean;
  }) => void;
  setSaveStatus: (status: StudioState["saveStatus"], message?: string | null) => void;
  setActiveTool: (tool: CadTool) => void;
  setActiveLevelId: (levelId: string) => void;
  setSelectedIds: (ids: string[]) => void;
  toggleLayer: (key: keyof LayerVisibility) => void;
  updateSnapSettings: (patch: Partial<SnapSettings>) => void;
  setDisplayUnit: (unit: "m" | "mm") => void;
  setDefaultWallThicknessMm: (mm: number) => void;
  setDefaultWallKind: (kind: "exterior" | "interior") => void;
  toggleTheme: () => void;
  toggleHistory: () => void;
  toggleCopilot: () => void;
  setViewport: (vp: StudioViewport) => void;
  setCursor: (world: Point2D, snap: SnapResult | null) => void;
  setNumericInput: (value: string) => void;
}

export const useStudioStore = create<StudioState>((set) => ({
  model: null,
  derived: null,
  validationIssues: [],
  canUndo: false,
  canRedo: false,
  saveStatus: "saved",
  statusMessage: null,

  activeTool: "select",
  activeLevelId: null,
  selectedIds: [],
  layers: {
    grid: true,
    plot: true,
    walls: true,
    openings: true,
    rooms: true,
    dimensions: true,
    validation: true,
  },
  snapSettings: {
    gridStepMm: 500,
    snapToGrid: true,
    snapToEndpoints: true,
    snapToIntersections: true,
    snapToWalls: true,
    orthoLock: false,
    angleStepDeg: 15,
    toleranceMm: 300,
  },
  displayUnit: "m",
  defaultWallThicknessMm: 200,
  defaultWallKind: "exterior",
  editorTheme: "dark",
  showHistory: false,
  showCopilot: false,

  viewport: { scale: 0.035, offsetX: 120, offsetY: 720 },
  cursorWorld: { x: 0, y: 0 },
  activeSnap: null,
  numericInput: "",

  hydrateFromServer: ({ model, derived, validationIssues, canUndo, canRedo }) =>
    set((state) => {
      const levelIds = Object.keys(model.levels).sort(
        (a, b) => (model.levels[a]?.index ?? 0) - (model.levels[b]?.index ?? 0)
      );
      const activeLevelId =
        state.activeLevelId && model.levels[state.activeLevelId]
          ? state.activeLevelId
          : (levelIds[0] ?? null);
      return {
        model,
        derived,
        validationIssues,
        canUndo,
        canRedo,
        activeLevelId,
        saveStatus: "saved",
        statusMessage: null,
      };
    }),
  setSaveStatus: (saveStatus, statusMessage = null) => set({ saveStatus, statusMessage }),
  setActiveTool: (activeTool) => set({ activeTool, numericInput: "" }),
  setActiveLevelId: (activeLevelId) => set({ activeLevelId, selectedIds: [] }),
  setSelectedIds: (selectedIds) => set({ selectedIds }),
  toggleLayer: (key) => set((s) => ({ layers: { ...s.layers, [key]: !s.layers[key] } })),
  updateSnapSettings: (patch) => set((s) => ({ snapSettings: { ...s.snapSettings, ...patch } })),
  setDisplayUnit: (displayUnit) => set({ displayUnit }),
  setDefaultWallThicknessMm: (defaultWallThicknessMm) => set({ defaultWallThicknessMm }),
  setDefaultWallKind: (defaultWallKind) => set({ defaultWallKind }),
  toggleTheme: () => set((s) => ({ editorTheme: s.editorTheme === "dark" ? "light" : "dark" })),
  toggleHistory: () => set((s) => ({ showHistory: !s.showHistory })),
  toggleCopilot: () => set((s) => ({ showCopilot: !s.showCopilot })),
  setViewport: (viewport) => set({ viewport }),
  setCursor: (cursorWorld, activeSnap) => set({ cursorWorld, activeSnap }),
  setNumericInput: (numericInput) => set({ numericInput }),
}));
