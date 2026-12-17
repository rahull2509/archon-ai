"use client";

import React, { useState } from "react";
import type { DesignCommandType } from "@archon/api-client";
import { useStudioStore, type CadTool, type LayerVisibility } from "@/lib/studio-store";

interface StudioLeftPanelProps {
  onCommand: (type: DesignCommandType, payload: Record<string, unknown>) => void;
}

const TOOLS: Array<{ id: CadTool; label: string; keyHint: string }> = [
  { id: "select", label: "Select", keyHint: "V" },
  { id: "wall", label: "Wall", keyHint: "W" },
  { id: "rect", label: "Rectangle", keyHint: "B" },
  { id: "room", label: "Room Tag", keyHint: "R" },
  { id: "door", label: "Door", keyHint: "D" },
  { id: "window", label: "Window", keyHint: "N" },
  { id: "dimension", label: "Dimension", keyHint: "T" },
  { id: "measure", label: "Measure", keyHint: "M" },
  { id: "split", label: "Split Wall", keyHint: "S" },
  { id: "erase", label: "Erase", keyHint: "X" },
  { id: "pan", label: "Pan", keyHint: "H" },
];

const LAYER_LABELS: Array<{ key: keyof LayerVisibility; label: string }> = [
  { key: "grid", label: "Snap Grid" },
  { key: "plot", label: "Plot & Setbacks" },
  { key: "walls", label: "Walls" },
  { key: "openings", label: "Doors & Windows" },
  { key: "rooms", label: "Rooms & Areas" },
  { key: "dimensions", label: "Dimensions" },
  { key: "validation", label: "Validation Highlights" },
];

export function StudioLeftPanel({ onCommand }: StudioLeftPanelProps): React.ReactElement {
  const model = useStudioStore((s) => s.model);
  const activeTool = useStudioStore((s) => s.activeTool);
  const setActiveTool = useStudioStore((s) => s.setActiveTool);
  const activeLevelId = useStudioStore((s) => s.activeLevelId);
  const setActiveLevelId = useStudioStore((s) => s.setActiveLevelId);
  const layers = useStudioStore((s) => s.layers);
  const toggleLayer = useStudioStore((s) => s.toggleLayer);
  const defaultWallThicknessMm = useStudioStore((s) => s.defaultWallThicknessMm);
  const setDefaultWallThicknessMm = useStudioStore((s) => s.setDefaultWallThicknessMm);
  const defaultWallKind = useStudioStore((s) => s.defaultWallKind);
  const setDefaultWallKind = useStudioStore((s) => s.setDefaultWallKind);
  const snapSettings = useStudioStore((s) => s.snapSettings);
  const updateSnapSettings = useStudioStore((s) => s.updateSnapSettings);
  const editorTheme = useStudioStore((s) => s.editorTheme);

  const [addingFloor, setAddingFloor] = useState(false);
  const [newFloorName, setNewFloorName] = useState("");
  const [newFloorHeight, setNewFloorHeight] = useState(3200);

  const dark = editorTheme === "dark";
  const panelCls = dark
    ? "border-slate-800 bg-slate-900/95 text-slate-200"
    : "border-slate-200 bg-white text-slate-800";
  const sectionBorder = dark ? "border-slate-800" : "border-slate-200";
  const inputCls = dark
    ? "w-full rounded border border-slate-700 bg-slate-950 px-2 py-1 text-xs text-slate-100"
    : "w-full rounded border border-slate-300 bg-white px-2 py-1 text-xs text-slate-900";

  const sortedLevels = model
    ? Object.values(model.levels).sort((a, b) => a.index - b.index)
    : [];

  return (
    <aside className={`flex w-56 shrink-0 flex-col overflow-y-auto border-r text-xs ${panelCls}`}>
      {/* Drawing Tools */}
      <div className={`border-b p-3 ${sectionBorder}`}>
        <h2 className="mb-2 text-[11px] font-semibold uppercase tracking-wider opacity-60">Drawing Tools</h2>
        <div className="grid grid-cols-2 gap-1">
          {TOOLS.map((tool) => {
            const active = activeTool === tool.id;
            return (
              <button
                key={tool.id}
                type="button"
                onClick={() => setActiveTool(tool.id)}
                className={`flex items-center justify-between rounded px-2 py-1.5 text-left transition-colors ${
                  active
                    ? "bg-blue-600 font-medium text-white"
                    : dark
                      ? "bg-slate-800/70 text-slate-200 hover:bg-slate-800"
                      : "bg-slate-100 text-slate-800 hover:bg-slate-200"
                }`}
              >
                <span className="truncate">{tool.label}</span>
                <kbd className="font-mono text-[10px] opacity-65">{tool.keyHint}</kbd>
              </button>
            );
          })}
        </div>

        {(activeTool === "wall" || activeTool === "rect") && (
          <div className={`mt-3 space-y-2 border-t pt-2.5 ${sectionBorder}`}>
            <p className="text-[11px] font-medium opacity-70">Wall Defaults</p>
            <div className="grid grid-cols-2 gap-1.5">
              <div>
                <label htmlFor="wall-kind-default" className="block text-[10px] opacity-60">
                  Kind
                </label>
                <select
                  id="wall-kind-default"
                  value={defaultWallKind}
                  onChange={(e) => setDefaultWallKind(e.target.value as "exterior" | "interior")}
                  className={inputCls}
                >
                  <option value="exterior">Exterior</option>
                  <option value="interior">Interior</option>
                </select>
              </div>
              <div>
                <label htmlFor="wall-thick-default" className="block text-[10px] opacity-60">
                  Thickness (mm)
                </label>
                <select
                  id="wall-thick-default"
                  value={defaultWallThicknessMm}
                  onChange={(e) => setDefaultWallThicknessMm(Number(e.target.value))}
                  className={inputCls}
                >
                  {[100, 150, 200, 250, 300].map((v) => (
                    <option key={v} value={v}>
                      {v} mm
                    </option>
                  ))}
                </select>
              </div>
            </div>
          </div>
        )}

        <div className={`mt-3 border-t pt-2.5 ${sectionBorder}`}>
          <label htmlFor="grid-step-select" className="block text-[10px] opacity-60">
            Grid Increment
          </label>
          <select
            id="grid-step-select"
            value={snapSettings.gridStepMm}
            onChange={(e) => updateSnapSettings({ gridStepMm: Number(e.target.value) })}
            className={`mt-1 ${inputCls}`}
          >
            {[100, 250, 500, 1000].map((step) => (
              <option key={step} value={step}>
                {step} mm
              </option>
            ))}
          </select>
        </div>
      </div>

      {/* Multi-Floor Manager */}
      <div className={`border-b p-3 ${sectionBorder}`}>
        <div className="mb-2 flex items-center justify-between">
          <h2 className="text-[11px] font-semibold uppercase tracking-wider opacity-60">Building Levels</h2>
          <button
            type="button"
            onClick={() => {
              setNewFloorName(`Level ${sortedLevels.length}`);
              setAddingFloor((v) => !v);
            }}
            className="rounded bg-blue-600/20 px-1.5 py-0.5 text-[11px] font-medium text-blue-400 hover:bg-blue-600/30"
          >
            + Floor
          </button>
        </div>

        <div className="space-y-1">
          {sortedLevels.map((lv) => {
            const active = lv.id === activeLevelId;
            return (
              <button
                key={lv.id}
                type="button"
                onClick={() => setActiveLevelId(lv.id)}
                className={`flex w-full items-center justify-between rounded px-2 py-1.5 text-left ${
                  active
                    ? "bg-blue-600/20 font-medium text-blue-300 ring-1 ring-blue-500/40"
                    : dark
                      ? "hover:bg-slate-800"
                      : "hover:bg-slate-100"
                }`}
              >
                <span className="truncate">{lv.name}</span>
                <span className="font-mono text-[10px] opacity-65">
                  +{(lv.elevation_mm / 1000).toFixed(1)}m
                </span>
              </button>
            );
          })}
        </div>

        {addingFloor && (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              if (!newFloorName.trim()) return;
              onCommand("create_level", {
                name: newFloorName.trim(),
                height_mm: newFloorHeight,
                default_wall_height_mm: Math.max(2400, newFloorHeight - 200),
              });
              setAddingFloor(false);
            }}
            className="mt-2 space-y-1.5 rounded border border-slate-700/60 p-2"
          >
            <input
              value={newFloorName}
              onChange={(e) => setNewFloorName(e.target.value)}
              placeholder="Level name"
              className={inputCls}
            />
            <input
              type="number"
              min={2200}
              max={6000}
              step={100}
              value={newFloorHeight}
              onChange={(e) => setNewFloorHeight(Number(e.target.value))}
              className={inputCls}
              aria-label="Floor-to-floor height in mm"
            />
            <div className="flex justify-end gap-1">
              <button
                type="button"
                onClick={() => setAddingFloor(false)}
                className="rounded px-2 py-0.5 text-[11px] opacity-70 hover:opacity-100"
              >
                Cancel
              </button>
              <button
                type="submit"
                className="rounded bg-blue-600 px-2 py-0.5 text-[11px] font-medium text-white hover:bg-blue-500"
              >
                Add
              </button>
            </div>
          </form>
        )}
      </div>

      {/* Layers */}
      <div className="p-3">
        <h2 className="mb-2 text-[11px] font-semibold uppercase tracking-wider opacity-60">Layers</h2>
        <div className="space-y-1.5">
          {LAYER_LABELS.map(({ key, label }) => (
            <label key={key} className="flex cursor-pointer items-center justify-between gap-2">
              <span>{label}</span>
              <input
                type="checkbox"
                checked={layers[key]}
                onChange={() => toggleLayer(key)}
                className="h-3.5 w-3.5 accent-blue-600"
              />
            </label>
          ))}
        </div>
      </div>
    </aside>
  );
}
