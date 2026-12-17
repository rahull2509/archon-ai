"use client";

import React, { useEffect, useState } from "react";
import type { DesignCommandType } from "@archon/api-client";
import type { DoorKind, RoomFunction, WallKind, WindowKind } from "@archon/cbm-ts";
import { distanceMm, formatLength, resolveDimensionEndpoints } from "@archon/cbm-ts";
import { useStudioStore } from "@/lib/studio-store";

interface StudioInspectorProps {
  onCommand: (type: DesignCommandType, payload: Record<string, unknown>) => void;
}

const WALL_KINDS: WallKind[] = ["exterior", "interior", "partition", "parapet", "boundary"];
const DOOR_KINDS: DoorKind[] = [
  "single_swing",
  "double_swing",
  "sliding",
  "pocket",
  "folding",
  "cased_opening",
];
const WINDOW_KINDS: WindowKind[] = ["casement", "sliding", "fixed", "awning", "louvered"];
const ROOM_FUNCTIONS: RoomFunction[] = [
  "living",
  "dining",
  "kitchen",
  "bedroom",
  "bathroom",
  "toilet",
  "utility",
  "storage",
  "circulation",
  "staircase",
  "lobby",
  "study",
  "office",
  "prayer",
  "balcony",
  "terrace",
  "garage",
  "other",
];

export function StudioInspector({ onCommand }: StudioInspectorProps): React.ReactElement {
  const model = useStudioStore((s) => s.model);
  const derived = useStudioStore((s) => s.derived);
  const validationIssues = useStudioStore((s) => s.validationIssues);
  const activeLevelId = useStudioStore((s) => s.activeLevelId);
  const selectedIds = useStudioStore((s) => s.selectedIds);
  const setSelectedIds = useStudioStore((s) => s.setSelectedIds);
  const displayUnit = useStudioStore((s) => s.displayUnit);
  const editorTheme = useStudioStore((s) => s.editorTheme);
  const showCopilot = useStudioStore((s) => s.showCopilot);

  const primaryId = selectedIds.length === 1 ? selectedIds[0] : null;
  const selectedWall = primaryId && model ? model.walls[primaryId] : undefined;
  const selectedDoor = primaryId && model ? model.doors[primaryId] : undefined;
  const selectedWindow = primaryId && model ? model.windows[primaryId] : undefined;
  const selectedRoom = primaryId && model ? model.rooms[primaryId] : undefined;
  const selectedDim = primaryId && model ? model.dimensions[primaryId] : undefined;

  // Local controlled form states synced to selected entity
  const [wallKind, setWallKind] = useState<WallKind>("exterior");
  const [wallThick, setWallThick] = useState(200);
  const [wallHeight, setWallHeight] = useState(3000);
  const [wallLoadBearing, setWallLoadBearing] = useState(false);
  const [wallAssembly, setWallAssembly] = useState("");

  const [openingOffset, setOpeningOffset] = useState(1000);
  const [openingWidth, setOpeningWidth] = useState(900);
  const [openingHeight, setOpeningHeight] = useState(2100);
  const [openingSill, setOpeningSill] = useState(0);
  const [doorKind, setDoorKind] = useState<DoorKind>("single_swing");
  const [doorSwing, setDoorSwing] = useState<"left" | "right">("left");
  const [windowKind, setWindowKind] = useState<WindowKind>("casement");

  const [roomName, setRoomName] = useState("");
  const [roomFn, setRoomFn] = useState<RoomFunction>("living");

  useEffect(() => {
    if (selectedWall && model) {
      const lv = model.levels[selectedWall.level_id];
      setWallKind(selectedWall.kind);
      setWallThick(selectedWall.thickness_mm);
      setWallHeight(selectedWall.height_mm ?? lv?.default_wall_height_mm ?? 3000);
      setWallLoadBearing(selectedWall.is_load_bearing);
      setWallAssembly(selectedWall.assembly_id ?? "");
    } else if (selectedDoor) {
      setOpeningOffset(selectedDoor.center_offset_mm);
      setOpeningWidth(selectedDoor.width_mm);
      setOpeningHeight(selectedDoor.height_mm);
      setOpeningSill(selectedDoor.sill_height_mm);
      setDoorKind(selectedDoor.kind);
      setDoorSwing(selectedDoor.swing_side);
    } else if (selectedWindow) {
      setOpeningOffset(selectedWindow.center_offset_mm);
      setOpeningWidth(selectedWindow.width_mm);
      setOpeningHeight(selectedWindow.height_mm);
      setOpeningSill(selectedWindow.sill_height_mm);
      setWindowKind(selectedWindow.kind);
    } else if (selectedRoom) {
      setRoomName(selectedRoom.name);
      setRoomFn(selectedRoom.function);
    }
  }, [selectedWall, selectedDoor, selectedWindow, selectedRoom, model]);

  const dark = editorTheme === "dark";
  const panelCls = dark
    ? "border-slate-800 bg-slate-900/95 text-slate-200"
    : "border-slate-200 bg-white text-slate-800";
  const borderCls = dark ? "border-slate-800" : "border-slate-200";
  const inputCls = dark
    ? "mt-1 w-full rounded border border-slate-700 bg-slate-950 px-2 py-1 text-xs text-slate-100"
    : "mt-1 w-full rounded border border-slate-300 bg-white px-2 py-1 text-xs text-slate-900";

  if (!model || !activeLevelId) {
    return <aside className={`w-72 shrink-0 border-l p-3 text-xs ${panelCls}`}>Loading model…</aside>;
  }

  const activeLevel = model.levels[activeLevelId];
  const levelRooms = Object.values(model.rooms).filter((r) => r.level_id === activeLevelId);
  const totalRoomAreaM2 = levelRooms.reduce((sum, r) => sum + (derived?.rooms[r.id]?.area_m2 ?? 0), 0);
  const twoWallsSelected =
    selectedIds.length === 2 && selectedIds.every((id) => Boolean(model.walls[id]));

  const assemblies = Object.keys(model.wall_assemblies);

  return (
    <aside className={`flex w-72 shrink-0 flex-col overflow-y-auto border-l text-xs ${panelCls}`}>
      {/* Properties Inspector */}
      <div className={`border-b p-3 ${borderCls}`}>
        <h2 className="mb-2 text-[11px] font-semibold uppercase tracking-wider opacity-60">Properties</h2>

        {selectedWall ? (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              onCommand("update_wall", {
                wall_id: selectedWall.id,
                kind: wallKind,
                thickness_mm: wallThick,
                height_mm: wallHeight,
                is_load_bearing: wallLoadBearing,
                assembly_id: wallAssembly || null,
              });
            }}
            className="space-y-2.5"
          >
            <div className="flex items-center justify-between">
              <span className="font-mono text-[11px] text-blue-400">{selectedWall.id}</span>
              <span className="font-mono text-[11px] opacity-75">
                {(() => {
                  const ja = model.wall_joints[selectedWall.start_joint_id];
                  const jb = model.wall_joints[selectedWall.end_joint_id];
                  return ja && jb ? formatLength(distanceMm(ja.position, jb.position), displayUnit) : "—";
                })()}
              </span>
            </div>

            <div>
              <label className="block text-[11px] opacity-70">Wall Kind</label>
              <select
                value={wallKind}
                onChange={(e) => setWallKind(e.target.value as WallKind)}
                className={inputCls}
              >
                {WALL_KINDS.map((k) => (
                  <option key={k} value={k}>
                    {k}
                  </option>
                ))}
              </select>
            </div>

            <div className="grid grid-cols-2 gap-2">
              <div>
                <label className="block text-[11px] opacity-70">Thickness (mm)</label>
                <input
                  type="number"
                  min={50}
                  max={1000}
                  step={10}
                  value={wallThick}
                  onChange={(e) => setWallThick(Number(e.target.value))}
                  className={inputCls}
                />
              </div>
              <div>
                <label className="block text-[11px] opacity-70">Height (mm)</label>
                <input
                  type="number"
                  min={300}
                  max={12000}
                  step={50}
                  value={wallHeight}
                  onChange={(e) => setWallHeight(Number(e.target.value))}
                  className={inputCls}
                />
              </div>
            </div>

            {assemblies.length > 0 && (
              <div>
                <label className="block text-[11px] opacity-70">Material Assembly</label>
                <select
                  value={wallAssembly}
                  onChange={(e) => setWallAssembly(e.target.value)}
                  className={inputCls}
                >
                  <option value="">Default assembly</option>
                  {assemblies.map((aid) => (
                    <option key={aid} value={aid}>
                      {String(model.wall_assemblies[aid]?.name ?? aid)}
                    </option>
                  ))}
                </select>
              </div>
            )}

            <label className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={wallLoadBearing}
                onChange={(e) => setWallLoadBearing(e.target.checked)}
                className="accent-blue-600"
              />
              <span>Load-bearing wall</span>
            </label>

            <div className="flex gap-2 pt-1">
              <button
                type="submit"
                className="flex-1 rounded bg-blue-600 py-1.5 font-medium text-white hover:bg-blue-500"
              >
                Apply
              </button>
              <button
                type="button"
                onClick={() => {
                  onCommand("delete_wall", { wall_id: selectedWall.id, cascade_openings: true });
                  setSelectedIds([]);
                }}
                className="rounded border border-red-500/40 px-2.5 py-1.5 text-red-400 hover:bg-red-500/15"
              >
                Delete
              </button>
            </div>
          </form>
        ) : selectedDoor ? (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              onCommand("update_door", {
                door_id: selectedDoor.id,
                center_offset_mm: openingOffset,
                width_mm: openingWidth,
                height_mm: openingHeight,
                sill_height_mm: openingSill,
                kind: doorKind,
                swing_side: doorSwing,
              });
            }}
            className="space-y-2.5"
          >
            <div className="font-mono text-[11px] text-amber-400">{selectedDoor.id}</div>
            <div className="grid grid-cols-2 gap-2">
              <div>
                <label className="block text-[11px] opacity-70">Offset (mm)</label>
                <input
                  type="number"
                  step={50}
                  value={openingOffset}
                  onChange={(e) => setOpeningOffset(Number(e.target.value))}
                  className={inputCls}
                />
              </div>
              <div>
                <label className="block text-[11px] opacity-70">Width (mm)</label>
                <input
                  type="number"
                  min={500}
                  max={3600}
                  step={50}
                  value={openingWidth}
                  onChange={(e) => setOpeningWidth(Number(e.target.value))}
                  className={inputCls}
                />
              </div>
              <div>
                <label className="block text-[11px] opacity-70">Height (mm)</label>
                <input
                  type="number"
                  min={1800}
                  max={3000}
                  step={50}
                  value={openingHeight}
                  onChange={(e) => setOpeningHeight(Number(e.target.value))}
                  className={inputCls}
                />
              </div>
              <div>
                <label className="block text-[11px] opacity-70">Swing Side</label>
                <select
                  value={doorSwing}
                  onChange={(e) => setDoorSwing(e.target.value as "left" | "right")}
                  className={inputCls}
                >
                  <option value="left">Left</option>
                  <option value="right">Right</option>
                </select>
              </div>
            </div>
            <div>
              <label className="block text-[11px] opacity-70">Door Type</label>
              <select
                value={doorKind}
                onChange={(e) => setDoorKind(e.target.value as DoorKind)}
                className={inputCls}
              >
                {DOOR_KINDS.map((k) => (
                  <option key={k} value={k}>
                    {k}
                  </option>
                ))}
              </select>
            </div>
            <div className="flex gap-2 pt-1">
              <button
                type="submit"
                className="flex-1 rounded bg-blue-600 py-1.5 font-medium text-white hover:bg-blue-500"
              >
                Apply
              </button>
              <button
                type="button"
                onClick={() => {
                  onCommand("delete_door", { door_id: selectedDoor.id });
                  setSelectedIds([]);
                }}
                className="rounded border border-red-500/40 px-2.5 py-1.5 text-red-400 hover:bg-red-500/15"
              >
                Delete
              </button>
            </div>
          </form>
        ) : selectedWindow ? (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              onCommand("update_window", {
                window_id: selectedWindow.id,
                center_offset_mm: openingOffset,
                width_mm: openingWidth,
                height_mm: openingHeight,
                sill_height_mm: openingSill,
                kind: windowKind,
              });
            }}
            className="space-y-2.5"
          >
            <div className="font-mono text-[11px] text-sky-400">{selectedWindow.id}</div>
            <div className="grid grid-cols-2 gap-2">
              <div>
                <label className="block text-[11px] opacity-70">Offset (mm)</label>
                <input
                  type="number"
                  step={50}
                  value={openingOffset}
                  onChange={(e) => setOpeningOffset(Number(e.target.value))}
                  className={inputCls}
                />
              </div>
              <div>
                <label className="block text-[11px] opacity-70">Width (mm)</label>
                <input
                  type="number"
                  min={400}
                  max={4800}
                  step={50}
                  value={openingWidth}
                  onChange={(e) => setOpeningWidth(Number(e.target.value))}
                  className={inputCls}
                />
              </div>
              <div>
                <label className="block text-[11px] opacity-70">Height (mm)</label>
                <input
                  type="number"
                  min={400}
                  max={2800}
                  step={50}
                  value={openingHeight}
                  onChange={(e) => setOpeningHeight(Number(e.target.value))}
                  className={inputCls}
                />
              </div>
              <div>
                <label className="block text-[11px] opacity-70">Sill (mm)</label>
                <input
                  type="number"
                  min={0}
                  max={2200}
                  step={50}
                  value={openingSill}
                  onChange={(e) => setOpeningSill(Number(e.target.value))}
                  className={inputCls}
                />
              </div>
            </div>
            <div>
              <label className="block text-[11px] opacity-70">Window Type</label>
              <select
                value={windowKind}
                onChange={(e) => setWindowKind(e.target.value as WindowKind)}
                className={inputCls}
              >
                {WINDOW_KINDS.map((k) => (
                  <option key={k} value={k}>
                    {k}
                  </option>
                ))}
              </select>
            </div>
            <div className="flex gap-2 pt-1">
              <button
                type="submit"
                className="flex-1 rounded bg-blue-600 py-1.5 font-medium text-white hover:bg-blue-500"
              >
                Apply
              </button>
              <button
                type="button"
                onClick={() => {
                  onCommand("delete_window", { window_id: selectedWindow.id });
                  setSelectedIds([]);
                }}
                className="rounded border border-red-500/40 px-2.5 py-1.5 text-red-400 hover:bg-red-500/15"
              >
                Delete
              </button>
            </div>
          </form>
        ) : selectedRoom ? (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              onCommand("update_room", {
                room_id: selectedRoom.id,
                name: roomName.trim() || selectedRoom.name,
                function: roomFn,
              });
            }}
            className="space-y-2.5"
          >
            <div className="flex items-center justify-between">
              <span className="font-mono text-[11px] text-emerald-400">{selectedRoom.id}</span>
              <span className="font-mono text-[11px]">
                {derived?.rooms[selectedRoom.id]?.area_m2.toFixed(2) ?? "—"} m²
              </span>
            </div>
            <div>
              <label className="block text-[11px] opacity-70">Room Name</label>
              <input value={roomName} onChange={(e) => setRoomName(e.target.value)} className={inputCls} />
            </div>
            <div>
              <label className="block text-[11px] opacity-70">Function</label>
              <select
                value={roomFn}
                onChange={(e) => setRoomFn(e.target.value as RoomFunction)}
                className={inputCls}
              >
                {ROOM_FUNCTIONS.map((f) => (
                  <option key={f} value={f}>
                    {f}
                  </option>
                ))}
              </select>
            </div>
            {derived?.rooms[selectedRoom.id] && (
              <div className="grid grid-cols-2 gap-2 rounded bg-slate-800/40 p-2 font-mono text-[11px]">
                <div>
                  <span className="block text-[10px] opacity-60">Net Area</span>
                  {derived.rooms[selectedRoom.id]!.area_m2.toFixed(2)} m²
                </div>
                <div>
                  <span className="block text-[10px] opacity-60">Perimeter</span>
                  {(derived.rooms[selectedRoom.id]!.perimeter_mm / 1000).toFixed(2)} m
                </div>
              </div>
            )}
            <div className="flex gap-2 pt-1">
              <button
                type="submit"
                className="flex-1 rounded bg-blue-600 py-1.5 font-medium text-white hover:bg-blue-500"
              >
                Apply
              </button>
              <button
                type="button"
                onClick={() => {
                  onCommand("delete_room", { room_id: selectedRoom.id });
                  setSelectedIds([]);
                }}
                className="rounded border border-red-500/40 px-2.5 py-1.5 text-red-400 hover:bg-red-500/15"
              >
                Delete
              </button>
            </div>
          </form>
        ) : selectedDim ? (
          <div className="space-y-2.5">
            <div className="font-mono text-[11px] text-blue-400">{selectedDim.id}</div>
            <p className="font-mono text-sm">
              {(() => {
                const ep = resolveDimensionEndpoints(model, selectedDim);
                return ep ? formatLength(distanceMm(ep.start, ep.end), displayUnit) : "—";
              })()}
            </p>
            <button
              type="button"
              onClick={() => {
                onCommand("delete_dimension", { dimension_id: selectedDim.id });
                setSelectedIds([]);
              }}
              className="w-full rounded border border-red-500/40 py-1.5 text-red-400 hover:bg-red-500/15"
            >
              Delete Dimension
            </button>
          </div>
        ) : selectedIds.length > 1 ? (
          <div className="space-y-2.5">
            <p className="font-medium">{selectedIds.length} entities selected</p>
            {twoWallsSelected && (
              <button
                type="button"
                onClick={() => {
                  onCommand("merge_walls", { wall_a_id: selectedIds[0], wall_b_id: selectedIds[1] });
                  setSelectedIds([]);
                }}
                className="w-full rounded bg-blue-600 py-1.5 font-medium text-white hover:bg-blue-500"
              >
                Merge 2 Collinear Walls
              </button>
            )}
            <button
              type="button"
              onClick={() => setSelectedIds([])}
              className="w-full rounded border border-slate-700 py-1.5 opacity-80 hover:opacity-100"
            >
              Clear Selection
            </button>
          </div>
        ) : (
          /* Model & Level Summary when nothing is selected */
          <div className="space-y-2.5">
            <div className="grid grid-cols-2 gap-2 font-mono text-[11px]">
              <div className="rounded bg-slate-800/40 p-2">
                <span className="block text-[10px] opacity-60">Plot Area</span>
                {derived ? `${derived.plot.area_m2.toFixed(1)} m²` : "—"}
              </div>
              <div className="rounded bg-slate-800/40 p-2">
                <span className="block text-[10px] opacity-60">Buildable</span>
                {derived ? `${derived.plot.buildable_area_m2.toFixed(1)} m²` : "—"}
              </div>
              <div className="rounded bg-slate-800/40 p-2">
                <span className="block text-[10px] opacity-60">Room Area</span>
                {totalRoomAreaM2.toFixed(1)} m²
              </div>
              <div className="rounded bg-slate-800/40 p-2">
                <span className="block text-[10px] opacity-60">Entities</span>
                {Object.keys(model.walls).length}W · {Object.keys(model.rooms).length}R
              </div>
            </div>
            {activeLevel && (
              <div className="space-y-1 text-[11px] opacity-80">
                <div className="flex justify-between">
                  <span>Active Level</span>
                  <span className="font-medium">{activeLevel.name}</span>
                </div>
                <div className="flex justify-between">
                  <span>Floor-to-Floor</span>
                  <span className="font-mono">{activeLevel.height_mm} mm</span>
                </div>
                <div className="flex justify-between">
                  <span>Elevation</span>
                  <span className="font-mono">+{activeLevel.elevation_mm} mm</span>
                </div>
              </div>
            )}
          </div>
        )}
      </div>

      {/* Live Deterministic Validation Panel */}
      <div className={`border-b p-3 ${borderCls}`}>
        <div className="mb-2 flex items-center justify-between">
          <h2 className="text-[11px] font-semibold uppercase tracking-wider opacity-60">Geometry Validation</h2>
          <span
            className={`rounded px-1.5 py-0.5 font-mono text-[10px] ${
              validationIssues.length === 0
                ? "bg-emerald-500/15 text-emerald-400"
                : "bg-amber-500/20 text-amber-400"
            }`}
          >
            {validationIssues.length === 0 ? "PASS" : `${validationIssues.length} issue(s)`}
          </span>
        </div>
        {validationIssues.length === 0 ? (
          <p className="text-[11px] opacity-65">No L3/L4 geometry or topology violations detected.</p>
        ) : (
          <div className="max-h-40 space-y-1.5 overflow-y-auto">
            {validationIssues.map((issue, idx) => (
              <button
                key={`${issue.code}-${issue.entity_id}-${idx}`}
                type="button"
                onClick={() => setSelectedIds([issue.entity_id])}
                className={`block w-full rounded border p-2 text-left text-[11px] ${
                  issue.severity === "error"
                    ? "border-red-500/40 bg-red-500/10 text-red-300"
                    : "border-amber-500/40 bg-amber-500/10 text-amber-300"
                }`}
              >
                <div className="font-mono text-[10px] font-semibold">{issue.code}</div>
                <div className="mt-0.5 opacity-90">{issue.message}</div>
              </button>
            ))}
          </div>
        )}
      </div>

      {/* Context-Aware AI Copilot Dock (Phase 5 integration surface) */}
      {showCopilot && (
        <div className="flex flex-1 flex-col p-3">
          <h2 className="mb-1.5 text-[11px] font-semibold uppercase tracking-wider text-blue-400">
            AI Architect Copilot
          </h2>
          <p className="text-[11px] opacity-75">
            Context attached to <span className="font-mono">{activeLevel?.name ?? activeLevelId}</span> ·{" "}
            {selectedIds.length > 0 ? `${selectedIds.length} selected` : "entire level"} · Rev {model.revision}.
          </p>
          <div className="mt-2 rounded border border-blue-500/30 bg-blue-500/10 p-2 text-[11px] leading-relaxed">
            Live multi-agent natural-language CAD execution (`ARCHON_ORCHESTRATOR`) activates in Phase 5 after
            Phase 4 3D synchronization. All tool mutations use this exact deterministic CBM command pipeline.
          </div>
        </div>
      )}
    </aside>
  );
}
