"use client";

import { create } from "zustand";
import type { BuildingModel, Point2D, SnapResult, SnapSettings } from "@archon/cbm-ts";
import type { DerivedSummaryDTO, ValidationIssueDTO } from "@archon/api-client";
import type { FriendlyUnit } from "./friendly-messages";
import type { HomeBuilderCatalogItem, PaletteCategory } from "./home-builder-catalog";

export type StudioUIMode = "simple" | "pro";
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

  /** Simple Mode is the beginner-friendly default; Pro Mode unlocks full precision CAD. */
  uiMode: StudioUIMode;
  activePaletteCategory: PaletteCategory;
  activeDragItem: HomeBuilderCatalogItem | null;
  leftPanelOpen: boolean;
  rightPanelOpen: boolean;
  showEmptyCanvasTip: boolean;
  favoriteItemIds: string[];
  recentItemIds: string[];

  activeTool: CadTool;
  activeLevelId: string | null;
  selectedIds: string[];
  layers: LayerVisibility;
  snapSettings: SnapSettings;
  displayUnit: FriendlyUnit;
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
  setUIMode: (mode: StudioUIMode) => void;
  setActivePaletteCategory: (category: PaletteCategory) => void;
  setActiveDragItem: (item: HomeBuilderCatalogItem | null) => void;
  toggleLeftPanel: () => void;
  toggleRightPanel: () => void;
  dismissEmptyCanvasTip: () => void;
  toggleFavoriteItem: (itemId: string) => void;
  recordRecentItem: (itemId: string) => void;
  setSaveStatus: (status: StudioState["saveStatus"], message?: string | null) => void;
  setActiveTool: (tool: CadTool) => void;
  setActiveLevelId: (levelId: string) => void;
  setSelectedIds: (ids: string[]) => void;
  toggleLayer: (key: keyof LayerVisibility) => void;
  updateSnapSettings: (patch: Partial<SnapSettings>) => void;
  setDisplayUnit: (unit: FriendlyUnit) => void;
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

  uiMode: "simple",
  activePaletteCategory: "rooms",
  activeDragItem: null,
  leftPanelOpen: true,
  rightPanelOpen: true,
  showEmptyCanvasTip: true,
  favoriteItemIds: ["room_living", "room_master_bedroom", "room_kitchen", "door_single", "win_double"],
  recentItemIds: [],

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
    gridStepMm: 250,
    snapToGrid: true,
    snapToEndpoints: true,
    snapToIntersections: true,
    snapToWalls: true,
    orthoLock: false,
    angleStepDeg: 15,
    toleranceMm: 300,
  },
  displayUnit: "ft",
  defaultWallThicknessMm: 200,
  defaultWallKind: "exterior",
  editorTheme: "light",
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
  setUIMode: (uiMode) =>
    set((s) => ({
      uiMode,
      activeDragItem: null,
      displayUnit: uiMode === "pro" && s.displayUnit === "ft" ? "m" : s.displayUnit,
    })),
  setActivePaletteCategory: (activePaletteCategory) => set({ activePaletteCategory }),
  setActiveDragItem: (activeDragItem) => set({ activeDragItem }),
  toggleLeftPanel: () => set((s) => ({ leftPanelOpen: !s.leftPanelOpen })),
  toggleRightPanel: () => set((s) => ({ rightPanelOpen: !s.rightPanelOpen })),
  dismissEmptyCanvasTip: () => set({ showEmptyCanvasTip: false }),
  toggleFavoriteItem: (itemId) =>
    set((s) => ({
      favoriteItemIds: s.favoriteItemIds.includes(itemId)
        ? s.favoriteItemIds.filter((id) => id !== itemId)
        : [itemId, ...s.favoriteItemIds],
    })),
  recordRecentItem: (itemId) =>
    set((s) => ({
      recentItemIds: [itemId, ...s.recentItemIds.filter((id) => id !== itemId)].slice(0, 12),
    })),
  setSaveStatus: (saveStatus, statusMessage = null) => set({ saveStatus, statusMessage }),
  setActiveTool: (activeTool) => set({ activeTool, numericInput: "" }),
  setActiveLevelId: (activeLevelId) => set({ activeLevelId, selectedIds: [] }),
  setSelectedIds: (selectedIds) =>
    set((s) => ({
      selectedIds,
      rightPanelOpen: selectedIds.length > 0 ? true : s.rightPanelOpen,
    })),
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
      rightPanelOpen: !s.showCopilot ? true : s.rightPanelOpen,
    })),
  toggleIntelligence: () =>
    set((s) => ({
      showIntelligence: !s.showIntelligence,
      showCopilot: false,
      showConstruction: false,
      showWorkflows: false,
      rightPanelOpen: !s.showIntelligence ? true : s.rightPanelOpen,
    })),
  toggleConstruction: () =>
    set((s) => ({
      showConstruction: !s.showConstruction,
      showCopilot: false,
      showIntelligence: false,
      showWorkflows: false,
      rightPanelOpen: !s.showConstruction ? true : s.rightPanelOpen,
    })),
  toggleWorkflows: () =>
    set((s) => ({
      showWorkflows: !s.showWorkflows,
      showCopilot: false,
      showIntelligence: false,
      showConstruction: false,
      rightPanelOpen: !s.showWorkflows ? true : s.rightPanelOpen,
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
