"use client";

import { create } from "zustand";
import type { BuildingModel, Point2D, SnapResult, SnapSettings } from "@archon/cbm-ts";
import type { DerivedSummaryDTO, ValidationIssueDTO } from "@archon/api-client";

export type ViewMode = "2d" | "3d" | "split";
export type FloorDisplayMode = "all" | "up_to_active" | "active_only";
export type CameraPreset = "perspective" | "top" | "front" | "side" | "walk";

export type CadTool =
  | "select"
  | "wall"
  | "rect"
  | "room"
  | "door"
  | "window"
  | "furniture"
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
  showIntelligence: boolean;
  showConstruction: boolean;
  showWorkflows: boolean;

  viewMode: ViewMode;
  floorDisplayMode: FloorDisplayMode;
  showCeilings3D: boolean;
  showRoofs3D: boolean;
  showFurniture3D: boolean;
  cameraPreset: CameraPreset;
  cameraFitTick: number;
  sunHour: number;
  activeFurnitureKey: string;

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
  toggleIntelligence: () => void;
  toggleConstruction: () => void;
  toggleWorkflows: () => void;
  setViewMode: (mode: ViewMode) => void;
  setFloorDisplayMode: (mode: FloorDisplayMode) => void;
  toggleCeilings3D: () => void;
  toggleRoofs3D: () => void;
  toggleFurniture3D: () => void;
  setCameraPreset: (preset: CameraPreset) => void;
  triggerCameraFit: () => void;
  setSunHour: (hour: number) => void;
  setActiveFurnitureKey: (key: string) => void;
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
  showIntelligence: false,
  showConstruction: false,
  showWorkflows: false,

  viewMode: "2d",
  floorDisplayMode: "all",
  showCeilings3D: false,
  showRoofs3D: true,
  showFurniture3D: true,
  cameraPreset: "perspective",
  cameraFitTick: 0,
  sunHour: 13.5,
  activeFurnitureKey: "sofa_3seat",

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
  toggleCopilot: () =>
    set((s) => ({
      showCopilot: !s.showCopilot,
      showIntelligence: false,
      showConstruction: false,
      showWorkflows: false,
    })),
  toggleIntelligence: () =>
    set((s) => ({
      showIntelligence: !s.showIntelligence,
      showCopilot: false,
      showConstruction: false,
      showWorkflows: false,
    })),
  toggleConstruction: () =>
    set((s) => ({
      showConstruction: !s.showConstruction,
      showCopilot: false,
      showIntelligence: false,
      showWorkflows: false,
    })),
  toggleWorkflows: () =>
    set((s) => ({
      showWorkflows: !s.showWorkflows,
      showCopilot: false,
      showIntelligence: false,
      showConstruction: false,
    })),
  setViewMode: (viewMode) => set({ viewMode }),
  setFloorDisplayMode: (floorDisplayMode) => set({ floorDisplayMode }),
  toggleCeilings3D: () => set((s) => ({ showCeilings3D: !s.showCeilings3D })),
  toggleRoofs3D: () => set((s) => ({ showRoofs3D: !s.showRoofs3D })),
  toggleFurniture3D: () => set((s) => ({ showFurniture3D: !s.showFurniture3D })),
  setCameraPreset: (cameraPreset) => set((s) => ({ cameraPreset, cameraFitTick: s.cameraFitTick + 1 })),
  triggerCameraFit: () => set((s) => ({ cameraFitTick: s.cameraFitTick + 1 })),
  setSunHour: (sunHour) => set({ sunHour: Math.max(6, Math.min(19, sunHour)) }),
  setActiveFurnitureKey: (activeFurnitureKey) => set({ activeFurnitureKey }),
  setViewport: (viewport) => set({ viewport }),
  setCursor: (cursorWorld, activeSnap) => set({ cursorWorld, activeSnap }),
  setNumericInput: (numericInput) => set({ numericInput }),
}));
