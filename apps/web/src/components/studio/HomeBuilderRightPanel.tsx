"use client";

import React, { useEffect, useState } from "react";
import {
  AlertTriangle,
  Box,
  CheckCircle2,
  Copy,
  FlipHorizontal2,
  PanelRightClose,
  PanelRightOpen,
  RotateCcw,
  RotateCw,
  Sparkles,
  Trash2,
} from "lucide-react";
import type { CommandExecutionResponse, DesignCommandType } from "@archon/api-client";
import type { DoorKind, RoomFunction, WallKind, WindowKind } from "@archon/cbm-ts";
import { distanceMm } from "@archon/cbm-ts";
import { useStudioStore } from "@/lib/studio-store";
import {
  formatFriendlyArea,
  formatFriendlyLength,
  translateValidationIssue,
} from "@/lib/friendly-messages";
import { HOME_BUILDER_CATALOG } from "@/lib/home-builder-catalog";
import { StudioConstructionPanel } from "./StudioConstructionPanel";
import { StudioCopilotPanel } from "./StudioCopilotPanel";
import { StudioInspector } from "./StudioInspector";
import { StudioIntelligencePanel } from "./StudioIntelligencePanel";
import { StudioWorkflowsPanel } from "./StudioWorkflowsPanel";

interface HomeBuilderRightPanelProps {
  projectId: string;
  modelId: string;
  onCommand: (type: DesignCommandType, payload: Record<string, unknown>) => void;
  onProposalApplied: (res: CommandExecutionResponse) => void;
}

const ROOM_PRESET_TYPES: Array<{ value: RoomFunction; label: string }> = [
  { value: "living", label: "Living Room" },
  { value: "bedroom", label: "Bedroom" },
  { value: "kitchen", label: "Kitchen" },
  { value: "dining", label: "Dining Room" },
  { value: "bathroom", label: "Bathroom" },
  { value: "toilet", label: "Powder / Toilet" },
  { value: "study", label: "Study Room" },
  { value: "office", label: "Home Office" },
  { value: "balcony", label: "Balcony" },
  { value: "utility", label: "Utility Room" },
  { value: "storage", label: "Store Room" },
  { value: "garage", label: "Garage" },
  { value: "prayer", label: "Pooja Room" },
  { value: "other", label: "Other Room" },
];

const WALL_STYLE_PRESETS: Array<{ label: string; kind: WallKind; thicknessMm: number }> = [
  { label: "Exterior (Thick)", kind: "exterior", thicknessMm: 230 },
  { label: "Interior Room", kind: "interior", thicknessMm: 150 },
  { label: "Slim Partition", kind: "partition", thicknessMm: 100 },
  { label: "Balcony Wall", kind: "parapet", thicknessMm: 150 },
];

const FLOOR_SWATCHES = [
  { name: "Warm Oak Wood", color: "#c89f74", category: "timber" },
  { name: "Polished Marble", color: "#f1f5f9", category: "stone" },
  { name: "Modern Light Tile", color: "#e2e8f0", category: "tile" },
  { name: "Soft Warm Carpet", color: "#d6ccc2", category: "other" },
  { name: "Charcoal Slate", color: "#475569", category: "stone" },
];

export function HomeBuilderRightPanel({
  projectId,
  modelId,
  onCommand,
  onProposalApplied,
}: HomeBuilderRightPanelProps): React.ReactElement {
  const uiMode = useStudioStore((s) => s.uiMode);
  const model = useStudioStore((s) => s.model);
  const derived = useStudioStore((s) => s.derived);
  const validationIssues = useStudioStore((s) => s.validationIssues);
  const activeLevelId = useStudioStore((s) => s.activeLevelId);
  const selectedIds = useStudioStore((s) => s.selectedIds);
  const setSelectedIds = useStudioStore((s) => s.setSelectedIds);
  const displayUnit = useStudioStore((s) => s.displayUnit);
  const editorTheme = useStudioStore((s) => s.editorTheme);
  const rightPanelOpen = useStudioStore((s) => s.rightPanelOpen);
  const toggleRightPanel = useStudioStore((s) => s.toggleRightPanel);
  const setViewMode = useStudioStore((s) => s.setViewMode);
  const showCopilot = useStudioStore((s) => s.showCopilot);
  const toggleCopilot = useStudioStore((s) => s.toggleCopilot);
  const showIntelligence = useStudioStore((s) => s.showIntelligence);
  const showConstruction = useStudioStore((s) => s.showConstruction);
  const showWorkflows = useStudioStore((s) => s.showWorkflows);

  const primaryId = selectedIds.length === 1 ? selectedIds[0] : null;
  const selectedWall = primaryId && model ? model.walls[primaryId] : undefined;
  const selectedDoor = primaryId && model ? model.doors[primaryId] : undefined;
  const selectedWindow = primaryId && model ? model.windows[primaryId] : undefined;
  const selectedRoom = primaryId && model ? model.rooms[primaryId] : undefined;
  const selectedFurniture = primaryId && model ? model.furniture[primaryId] : undefined;

  const [roomName, setRoomName] = useState("");
  const [roomFn, setRoomFn] = useState<RoomFunction>("living");

  useEffect(() => {
    if (selectedRoom) {
      setRoomName(selectedRoom.name);
      setRoomFn(selectedRoom.function);
    }
  }, [selectedRoom]);

  if (uiMode === "pro") {
    return (
      <StudioInspector
        projectId={projectId}
        modelId={modelId}
        onCommand={onCommand}
        onProposalApplied={onProposalApplied}
      />
    );
  }

  const dark = editorTheme === "dark";
  const panelCls = dark
    ? "border-slate-800 bg-slate-900 text-slate-100"
    : "border-slate-200 bg-white text-slate-900";
  const subtleCls = dark ? "text-slate-400" : "text-slate-500";
  const cardCls = dark
    ? "rounded-xl border border-slate-800 bg-slate-950/70 p-3"
    : "rounded-xl border border-slate-200 bg-slate-50/70 p-3";
  const inputCls = dark
    ? "mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-100"
    : "mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-900";

  if (!rightPanelOpen) {
    return (
      <div
        className={`flex w-11 shrink-0 flex-col items-center border-l py-2 ${
          dark ? "border-slate-800 bg-slate-950" : "border-slate-200 bg-slate-50"
        }`}
      >
        <button
          type="button"
          onClick={toggleRightPanel}
          className="rounded-lg p-2 text-slate-500 hover:bg-blue-500/10 hover:text-blue-600"
          title="Open Properties & AI Assistant"
          aria-label="Open Properties Panel"
        >
          <PanelRightOpen className="h-4 w-4" />
        </button>
      </div>
    );
  }

  if (!model || !activeLevelId) {
    return <aside className={`w-80 shrink-0 border-l p-4 text-xs ${panelCls}`}>Loading your home…</aside>;
  }

  const anySpecialDrawer = showCopilot || showIntelligence || showConstruction || showWorkflows;
  const levelRooms = Object.values(model.rooms).filter((r) => r.level_id === activeLevelId);
  const totalAreaM2 = levelRooms.reduce((sum, r) => sum + (derived?.rooms[r.id]?.area_m2 ?? 0), 0);
  const levelFurnitureCount = Object.values(model.furniture).filter(
    (f) => f.level_id === activeLevelId
  ).length;
  const friendlyIssues = validationIssues.map(translateValidationIssue);

  const catalogMatch = selectedFurniture
    ? HOME_BUILDER_CATALOG.find(
        (c) => c.catalogKey === selectedFurniture.catalog_key || c.id === selectedFurniture.catalog_key
      )
    : undefined;

  return (
    <aside className={`flex w-80 shrink-0 flex-col overflow-y-auto border-l text-xs ${panelCls}`}>
      {/* Header */}
      <div className="flex items-center justify-between border-b border-slate-200 px-3.5 py-2.5 dark:border-slate-800">
        <h2 className="text-sm font-semibold tracking-tight">
          {showCopilot
            ? "AI Home Assistant"
            : selectedRoom
              ? selectedRoom.name
              : selectedWall
                ? "Wall Settings"
                : selectedDoor
                  ? "Door Settings"
                  : selectedWindow
                    ? "Window Settings"
                    : selectedFurniture
                      ? catalogMatch?.label ?? "Object Settings"
                      : "Home Overview"}
        </h2>
        <button
          type="button"
          onClick={toggleRightPanel}
          className={`rounded p-1 hover:bg-slate-200/60 dark:hover:bg-slate-800 ${subtleCls}`}
          title="Collapse panel"
          aria-label="Collapse panel"
        >
          <PanelRightClose className="h-4 w-4" />
        </button>
      </div>

      {/* Special AI / Engineering Drawers */}
      {anySpecialDrawer ? (
        <div className="flex-1 overflow-y-auto p-3">
          {showCopilot && (
            <StudioCopilotPanel
              projectId={projectId}
              modelId={modelId}
              onProposalApplied={onProposalApplied}
            />
          )}
          {showIntelligence && (
            <StudioIntelligencePanel
              projectId={projectId}
              modelId={modelId}
              onProposalApplied={onProposalApplied}
            />
          )}
          {showConstruction && <StudioConstructionPanel projectId={projectId} modelId={modelId} />}
          {showWorkflows && <StudioWorkflowsPanel projectId={projectId} modelId={modelId} />}
        </div>
      ) : (
        <div className="flex-1 space-y-3 overflow-y-auto p-3.5">
          {/* ROOM INSPECTOR */}
          {selectedRoom && (
            <div className="space-y-3">
              <div className={cardCls}>
                <p className={`text-[11px] font-medium ${subtleCls}`}>Room Size</p>
                <p className="mt-0.5 text-lg font-bold text-blue-600 dark:text-blue-400">
                  {derived?.rooms[selectedRoom.id]
                    ? formatFriendlyArea(derived.rooms[selectedRoom.id]!.area_m2, displayUnit)
                    : "Calculating…"}
                </p>
              </div>

              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  onCommand("update_room", {
                    room_id: selectedRoom.id,
                    name: roomName.trim() || selectedRoom.name,
                    function: roomFn,
                  });
                }}
                className="space-y-3"
              >
                <div>
                  <label className="block text-[11px] font-medium opacity-80">Room Name</label>
                  <input
                    value={roomName}
                    onChange={(e) => setRoomName(e.target.value)}
                    className={inputCls}
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-medium opacity-80">Room Type</label>
                  <select
                    value={roomFn}
                    onChange={(e) => setRoomFn(e.target.value as RoomFunction)}
                    className={inputCls}
                  >
                    {ROOM_PRESET_TYPES.map((t) => (
                      <option key={t.value} value={t.value}>
                        {t.label}
                      </option>
                    ))}
                  </select>
                </div>
                <button
                  type="submit"
                  className="w-full rounded-lg bg-blue-600 py-2 text-xs font-semibold text-white hover:bg-blue-500"
                >
                  Save Room Changes
                </button>
              </form>

              <div className={cardCls}>
                <p className="mb-2 text-[11px] font-semibold">Flooring Style</p>
                <div className="grid grid-cols-5 gap-1.5">
                  {FLOOR_SWATCHES.map((sw) => (
                    <button
                      key={sw.name}
                      type="button"
                      title={sw.name}
                      onClick={() => {
                        const existing = Object.values(model.materials).find(
                          (m) => m.name === sw.name
                        );
                        if (existing) {
                          onCommand("update_room", {
                            room_id: selectedRoom.id,
                            floor_finish_id: existing.id,
                          });
                        } else {
                          onCommand("add_material", {
                            name: sw.name,
                            category: sw.category,
                            appearance: { base_color: sw.color, roughness: 0.7, metalness: 0.05 },
                          });
                        }
                      }}
                      className="h-8 rounded-lg border border-slate-300 shadow-sm transition-transform hover:scale-105 dark:border-slate-700"
                      style={{ backgroundColor: sw.color }}
                    />
                  ))}
                </div>
              </div>

              <button
                type="button"
                onClick={() => {
                  onCommand("delete_room", { room_id: selectedRoom.id });
                  setSelectedIds([]);
                }}
                className="flex w-full items-center justify-center gap-1.5 rounded-lg border border-red-500/30 bg-red-500/10 py-2 text-xs font-medium text-red-600 hover:bg-red-500/20 dark:text-red-400"
              >
                <Trash2 className="h-3.5 w-3.5" />
                Remove Room Label
              </button>
            </div>
          )}

          {/* WALL INSPECTOR */}
          {selectedWall && (
            <div className="space-y-3">
              <div className={cardCls}>
                <p className={`text-[11px] font-medium ${subtleCls}`}>Wall Length</p>
                <p className="mt-0.5 text-lg font-bold text-blue-600 dark:text-blue-400">
                  {(() => {
                    const ja = model.wall_joints[selectedWall.start_joint_id];
                    const jb = model.wall_joints[selectedWall.end_joint_id];
                    return ja && jb
                      ? formatFriendlyLength(distanceMm(ja.position, jb.position), displayUnit)
                      : "—";
                  })()}
                </p>
              </div>

              <div className="space-y-1.5">
                <p className="text-[11px] font-semibold">Wall Type Preset</p>
                <div className="grid grid-cols-2 gap-1.5">
                  {WALL_STYLE_PRESETS.map((preset) => {
                    const active =
                      selectedWall.kind === preset.kind &&
                      selectedWall.thickness_mm === preset.thicknessMm;
                    return (
                      <button
                        key={preset.label}
                        type="button"
                        onClick={() =>
                          onCommand("update_wall", {
                            wall_id: selectedWall.id,
                            kind: preset.kind,
                            thickness_mm: preset.thicknessMm,
                          })
                        }
                        className={`rounded-lg border px-2.5 py-2 text-left text-[11px] font-medium transition-colors ${
                          active
                            ? "border-blue-500 bg-blue-600/15 text-blue-600 dark:text-blue-400"
                            : dark
                              ? "border-slate-700 hover:bg-slate-800"
                              : "border-slate-200 hover:bg-slate-50"
                        }`}
                      >
                        {preset.label}
                      </button>
                    );
                  })}
                </div>
              </div>

              <button
                type="button"
                onClick={() => {
                  onCommand("delete_wall", { wall_id: selectedWall.id, cascade_openings: true });
                  setSelectedIds([]);
                }}
                className="flex w-full items-center justify-center gap-1.5 rounded-lg border border-red-500/30 bg-red-500/10 py-2 text-xs font-medium text-red-600 hover:bg-red-500/20 dark:text-red-400"
              >
                <Trash2 className="h-3.5 w-3.5" />
                Delete Wall
              </button>
            </div>
          )}

          {/* DOOR INSPECTOR */}
          {selectedDoor && (
            <div className="space-y-3">
              <div className={cardCls}>
                <p className={`text-[11px] ${subtleCls}`}>Current Opening</p>
                <p className="mt-0.5 text-base font-bold text-amber-600 dark:text-amber-400">
                  {formatFriendlyLength(selectedDoor.width_mm, displayUnit)} wide ×{" "}
                  {formatFriendlyLength(selectedDoor.height_mm, displayUnit)} tall
                </p>
              </div>

              <div>
                <label className="block text-[11px] font-semibold">Door Style</label>
                <select
                  value={selectedDoor.kind}
                  onChange={(e) =>
                    onCommand("update_door", {
                      door_id: selectedDoor.id,
                      kind: e.target.value as DoorKind,
                    })
                  }
                  className={inputCls}
                >
                  <option value="single_swing">Single Swing Door</option>
                  <option value="double_swing">Double Door</option>
                  <option value="sliding">Sliding Glass Door</option>
                  <option value="pocket">Pocket Door</option>
                  <option value="folding">Folding Bi-Fold Door</option>
                </select>
              </div>

              <div>
                <p className="mb-1.5 text-[11px] font-semibold">Door Width</p>
                <div className="grid grid-cols-4 gap-1">
                  {[750, 900, 1200, 1600].map((w) => (
                    <button
                      key={w}
                      type="button"
                      onClick={() => onCommand("update_door", { door_id: selectedDoor.id, width_mm: w })}
                      className={`rounded-lg border py-1.5 text-[11px] font-medium ${
                        selectedDoor.width_mm === w
                          ? "border-blue-500 bg-blue-600 text-white"
                          : dark
                            ? "border-slate-700 hover:bg-slate-800"
                            : "border-slate-200 hover:bg-slate-100"
                      }`}
                    >
                      {formatFriendlyLength(w, displayUnit)}
                    </button>
                  ))}
                </div>
              </div>

              <button
                type="button"
                onClick={() =>
                  onCommand("update_door", {
                    door_id: selectedDoor.id,
                    swing_side: selectedDoor.swing_side === "left" ? "right" : "left",
                  })
                }
                className={`flex w-full items-center justify-center gap-1.5 rounded-lg border py-2 text-xs font-medium ${
                  dark ? "border-slate-700 hover:bg-slate-800" : "border-slate-300 hover:bg-slate-100"
                }`}
              >
                <FlipHorizontal2 className="h-3.5 w-3.5" />
                Flip Swing Direction
              </button>

              <button
                type="button"
                onClick={() => {
                  onCommand("delete_door", { door_id: selectedDoor.id });
                  setSelectedIds([]);
                }}
                className="flex w-full items-center justify-center gap-1.5 rounded-lg border border-red-500/30 bg-red-500/10 py-2 text-xs font-medium text-red-600 hover:bg-red-500/20 dark:text-red-400"
              >
                <Trash2 className="h-3.5 w-3.5" />
                Delete Door
              </button>
            </div>
          )}

          {/* WINDOW INSPECTOR */}
          {selectedWindow && (
            <div className="space-y-3">
              <div className={cardCls}>
                <p className={`text-[11px] ${subtleCls}`}>Window Opening</p>
                <p className="mt-0.5 text-base font-bold text-sky-600 dark:text-sky-400">
                  {formatFriendlyLength(selectedWindow.width_mm, displayUnit)} ×{" "}
                  {formatFriendlyLength(selectedWindow.height_mm, displayUnit)}
                </p>
              </div>

              <div>
                <label className="block text-[11px] font-semibold">Window Style</label>
                <select
                  value={selectedWindow.kind}
                  onChange={(e) =>
                    onCommand("update_window", {
                      window_id: selectedWindow.id,
                      kind: e.target.value as WindowKind,
                    })
                  }
                  className={inputCls}
                >
                  <option value="casement">Casement Window</option>
                  <option value="sliding">Sliding Window</option>
                  <option value="fixed">Large Fixed Glass</option>
                  <option value="awning">Awning Window</option>
                  <option value="louvered">Ventilator</option>
                </select>
              </div>

              <div>
                <p className="mb-1.5 text-[11px] font-semibold">Window Width</p>
                <div className="grid grid-cols-4 gap-1">
                  {[900, 1200, 1500, 2100].map((w) => (
                    <button
                      key={w}
                      type="button"
                      onClick={() => onCommand("update_window", { window_id: selectedWindow.id, width_mm: w })}
                      className={`rounded-lg border py-1.5 text-[11px] font-medium ${
                        selectedWindow.width_mm === w
                          ? "border-blue-500 bg-blue-600 text-white"
                          : dark
                            ? "border-slate-700 hover:bg-slate-800"
                            : "border-slate-200 hover:bg-slate-100"
                      }`}
                    >
                      {formatFriendlyLength(w, displayUnit)}
                    </button>
                  ))}
                </div>
              </div>

              <button
                type="button"
                onClick={() => {
                  onCommand("delete_window", { window_id: selectedWindow.id });
                  setSelectedIds([]);
                }}
                className="flex w-full items-center justify-center gap-1.5 rounded-lg border border-red-500/30 bg-red-500/10 py-2 text-xs font-medium text-red-600 hover:bg-red-500/20 dark:text-red-400"
              >
                <Trash2 className="h-3.5 w-3.5" />
                Delete Window
              </button>
            </div>
          )}

          {/* FURNITURE / LIGHTING / ELECTRICAL INSPECTOR */}
          {selectedFurniture && (
            <div className="space-y-3">
              <div className={cardCls}>
                <div className="flex items-center justify-between">
                  <span className="font-semibold">
                    {catalogMatch?.label ?? selectedFurniture.catalog_key}
                  </span>
                  <span className="rounded-full bg-blue-600/15 px-2 py-0.5 text-[10px] font-medium text-blue-600 dark:text-blue-400">
                    {selectedFurniture.elevation_offset_mm >= 2000
                      ? "Ceiling"
                      : selectedFurniture.elevation_offset_mm > 0
                        ? "Wall"
                        : "Floor"}
                  </span>
                </div>
                <p className={`mt-1 text-[11px] ${subtleCls}`}>
                  Size: {formatFriendlyLength(selectedFurniture.size.width_mm, displayUnit)} ×{" "}
                  {formatFriendlyLength(selectedFurniture.size.depth_mm, displayUnit)} · Rotated{" "}
                  {Math.round(selectedFurniture.rotation_deg)}°
                </p>
              </div>

              <div className="grid grid-cols-2 gap-1.5">
                <button
                  type="button"
                  onClick={() =>
                    onCommand("update_furniture", {
                      furniture_id: selectedFurniture.id,
                      rotation_deg: (selectedFurniture.rotation_deg + 270) % 360,
                    })
                  }
                  className={`flex items-center justify-center gap-1 rounded-lg border py-2 text-xs font-medium ${
                    dark ? "border-slate-700 hover:bg-slate-800" : "border-slate-300 hover:bg-slate-100"
                  }`}
                >
                  <RotateCcw className="h-3.5 w-3.5" />
                  Rotate -90°
                </button>
                <button
                  type="button"
                  onClick={() =>
                    onCommand("update_furniture", {
                      furniture_id: selectedFurniture.id,
                      rotation_deg: (selectedFurniture.rotation_deg + 90) % 360,
                    })
                  }
                  className={`flex items-center justify-center gap-1 rounded-lg border py-2 text-xs font-medium ${
                    dark ? "border-slate-700 hover:bg-slate-800" : "border-slate-300 hover:bg-slate-100"
                  }`}
                >
                  <RotateCw className="h-3.5 w-3.5" />
                  Rotate +90°
                </button>
              </div>

              <button
                type="button"
                onClick={() =>
                  onCommand("add_furniture", {
                    level_id: selectedFurniture.level_id,
                    catalog_key: selectedFurniture.catalog_key,
                    position: {
                      x: selectedFurniture.position.x + 600,
                      y: selectedFurniture.position.y + 600,
                    },
                    elevation_offset_mm: selectedFurniture.elevation_offset_mm,
                    rotation_deg: selectedFurniture.rotation_deg,
                    size: selectedFurniture.size,
                  })
                }
                className={`flex w-full items-center justify-center gap-1.5 rounded-lg border py-2 text-xs font-medium ${
                  dark ? "border-slate-700 hover:bg-slate-800" : "border-slate-300 hover:bg-slate-100"
                }`}
              >
                <Copy className="h-3.5 w-3.5" />
                Duplicate Item
              </button>

              <button
                type="button"
                onClick={() => {
                  onCommand("delete_furniture", { furniture_id: selectedFurniture.id });
                  setSelectedIds([]);
                }}
                className="flex w-full items-center justify-center gap-1.5 rounded-lg border border-red-500/30 bg-red-500/10 py-2 text-xs font-medium text-red-600 hover:bg-red-500/20 dark:text-red-400"
              >
                <Trash2 className="h-3.5 w-3.5" />
                Delete Item
              </button>
            </div>
          )}

          {/* EMPTY SELECTION -> FRIENDLY HOME OVERVIEW & DESIGN HEALTH */}
          {!selectedRoom && !selectedWall && !selectedDoor && !selectedWindow && !selectedFurniture && (
            <>
              <div className={cardCls}>
                <p className={`text-[11px] font-medium ${subtleCls}`}>Your Floor Plan</p>
                <div className="mt-2 grid grid-cols-2 gap-2">
                  <div>
                    <p className="text-lg font-bold text-blue-600 dark:text-blue-400">
                      {formatFriendlyArea(totalAreaM2, displayUnit)}
                    </p>
                    <p className={`text-[10px] ${subtleCls}`}>Total Room Area</p>
                  </div>
                  <div>
                    <p className="text-lg font-bold">{levelRooms.length}</p>
                    <p className={`text-[10px] ${subtleCls}`}>Rooms Designed</p>
                  </div>
                  <div>
                    <p className="text-sm font-semibold">
                      {Object.keys(model.doors).length} Doors · {Object.keys(model.windows).length} Windows
                    </p>
                    <p className={`text-[10px] ${subtleCls}`}>Openings</p>
                  </div>
                  <div>
                    <p className="text-sm font-semibold">{levelFurnitureCount}</p>
                    <p className={`text-[10px] ${subtleCls}`}>Furniture &amp; Lights</p>
                  </div>
                </div>
              </div>

              <div className="grid grid-cols-2 gap-2">
                <button
                  type="button"
                  onClick={() => setViewMode("3d")}
                  className="flex items-center justify-center gap-1.5 rounded-xl bg-blue-600 px-3 py-2.5 text-xs font-semibold text-white shadow-sm hover:bg-blue-500"
                >
                  <Box className="h-4 w-4" />
                  View in 3D
                </button>
                <button
                  type="button"
                  onClick={toggleCopilot}
                  className="flex items-center justify-center gap-1.5 rounded-xl bg-violet-600 px-3 py-2.5 text-xs font-semibold text-white shadow-sm hover:bg-violet-500"
                >
                  <Sparkles className="h-4 w-4" />
                  Ask AI
                </button>
              </div>

              {/* Friendly Design Health */}
              <div className={cardCls}>
                <div className="flex items-center gap-1.5">
                  {friendlyIssues.length === 0 ? (
                    <CheckCircle2 className="h-4 w-4 text-emerald-500" />
                  ) : (
                    <AlertTriangle className="h-4 w-4 text-amber-500" />
                  )}
                  <h3 className="text-xs font-semibold">
                    {friendlyIssues.length === 0
                      ? "Your layout looks great!"
                      : `${friendlyIssues.length} helpful suggestion${friendlyIssues.length > 1 ? "s" : ""}`}
                  </h3>
                </div>
                {friendlyIssues.length === 0 ? (
                  <p className={`mt-1.5 text-[11px] ${subtleCls}`}>
                    Click any room, wall, door, window, or object on the canvas to customize its
                    style, size, or rotation.
                  </p>
                ) : (
                  <div className="mt-2 space-y-2">
                    {friendlyIssues.slice(0, 5).map((msg, idx) => (
                      <button
                        key={`${msg.code}-${msg.entityId}-${idx}`}
                        type="button"
                        onClick={() => setSelectedIds([msg.entityId])}
                        className={`block w-full rounded-lg border p-2 text-left transition-colors ${
                          msg.severity === "error"
                            ? "border-red-500/30 bg-red-500/10 hover:bg-red-500/15"
                            : "border-amber-500/30 bg-amber-500/10 hover:bg-amber-500/15"
                        }`}
                      >
                        <p className="text-[11px] font-semibold">{msg.title}</p>
                        <p className={`mt-0.5 text-[10px] ${subtleCls}`}>{msg.suggestion}</p>
                      </button>
                    ))}
                  </div>
                )}
              </div>
            </>
          )}
        </div>
      )}
    </aside>
  );
}
