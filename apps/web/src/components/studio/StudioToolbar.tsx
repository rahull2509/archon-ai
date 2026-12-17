"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useStudioStore, type ViewMode } from "@/lib/studio-store";

interface StudioToolbarProps {
  projectId: string;
  onUndo: () => void;
  onRedo: () => void;
  onReload: () => void;
  onSaveNamedVersion: (label: string) => void;
  onZoomToFit: () => void;
  onExportPng: () => void;
  onExportSvg: () => void;
  onExportPdf: () => void;
  isBusy: boolean;
}

export function StudioToolbar({
  projectId,
  onUndo,
  onRedo,
  onReload,
  onSaveNamedVersion,
  onZoomToFit,
  onExportPng,
  onExportSvg,
  onExportPdf,
  isBusy,
}: StudioToolbarProps): React.ReactElement {
  const model = useStudioStore((s) => s.model);
  const canUndo = useStudioStore((s) => s.canUndo);
  const canRedo = useStudioStore((s) => s.canRedo);
  const saveStatus = useStudioStore((s) => s.saveStatus);
  const statusMessage = useStudioStore((s) => s.statusMessage);
  const snapSettings = useStudioStore((s) => s.snapSettings);
  const updateSnapSettings = useStudioStore((s) => s.updateSnapSettings);
  const displayUnit = useStudioStore((s) => s.displayUnit);
  const setDisplayUnit = useStudioStore((s) => s.setDisplayUnit);
  const editorTheme = useStudioStore((s) => s.editorTheme);
  const toggleTheme = useStudioStore((s) => s.toggleTheme);
  const showHistory = useStudioStore((s) => s.showHistory);
  const toggleHistory = useStudioStore((s) => s.toggleHistory);
  const showCopilot = useStudioStore((s) => s.showCopilot);
  const toggleCopilot = useStudioStore((s) => s.toggleCopilot);
  const showIntelligence = useStudioStore((s) => s.showIntelligence);
  const toggleIntelligence = useStudioStore((s) => s.toggleIntelligence);
  const showConstruction = useStudioStore((s) => s.showConstruction);
  const toggleConstruction = useStudioStore((s) => s.toggleConstruction);
  const showWorkflows = useStudioStore((s) => s.showWorkflows);
  const toggleWorkflows = useStudioStore((s) => s.toggleWorkflows);
  const viewMode = useStudioStore((s) => s.viewMode);
  const setViewMode = useStudioStore((s) => s.setViewMode);

  const [exportOpen, setExportOpen] = useState(false);
  const [versionOpen, setVersionOpen] = useState(false);
  const [versionLabel, setVersionLabel] = useState("");

  const dark = editorTheme === "dark";
  const barCls = dark
    ? "border-slate-800 bg-slate-900 text-slate-100"
    : "border-slate-200 bg-white text-slate-900";
  const btnCls = dark
    ? "rounded px-2.5 py-1 text-xs font-medium text-slate-200 hover:bg-slate-800 disabled:opacity-40"
    : "rounded px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100 disabled:opacity-40";
  const activeBtnCls = dark
    ? "rounded bg-blue-600/25 px-2.5 py-1 text-xs font-medium text-blue-300 ring-1 ring-blue-500/40"
    : "rounded bg-blue-50 px-2.5 py-1 text-xs font-medium text-blue-700 ring-1 ring-blue-300";

  const statusBadge = () => {
    if (saveStatus === "saving") {
      return <span className="rounded bg-amber-500/20 px-2 py-0.5 text-[11px] text-amber-400">Saving…</span>;
    }
    if (saveStatus === "conflict") {
      return (
        <button
          type="button"
          onClick={onReload}
          className="rounded bg-red-500/20 px-2 py-0.5 text-[11px] font-medium text-red-400 hover:bg-red-500/30"
        >
          Conflict · Reload
        </button>
      );
    }
    if (saveStatus === "error") {
      return (
        <span
          title={statusMessage ?? "Command rejected"}
          className="max-w-xs truncate rounded bg-red-500/20 px-2 py-0.5 text-[11px] text-red-400"
        >
          {statusMessage ?? "Error"}
        </span>
      );
    }
    return (
      <span className="rounded bg-emerald-500/15 px-2 py-0.5 font-mono text-[11px] text-emerald-400">
        Rev {model?.revision ?? 0} · Saved
      </span>
    );
  };

  return (
    <header className={`flex h-12 shrink-0 items-center justify-between gap-2 border-b px-3 ${barCls}`}>
      {/* Left: Project navigation, Model Title & Sync */}
      <div className="flex items-center gap-2.5">
        <Link
          href={`/projects/${projectId}`}
          className={`flex items-center gap-1.5 rounded px-2 py-1 text-xs font-semibold ${
            dark ? "bg-slate-800 text-slate-100 hover:bg-slate-700" : "bg-slate-100 text-slate-900 hover:bg-slate-200"
          }`}
          title="Back to project"
        >
          <span className="font-mono text-[11px] text-blue-400">AR</span>
          <span>Projects</span>
        </Link>
        <span className="text-xs font-semibold tracking-tight">{model?.metadata.name ?? "Loading…"}</span>
        {statusBadge()}
      </div>

      {/* Center: Undo/Redo, Named Version, Snapping & Units */}
      <div className="flex items-center gap-1">
        <button
          type="button"
          className={btnCls}
          disabled={!canUndo || isBusy}
          onClick={onUndo}
          title="Undo (Ctrl+Z)"
        >
          Undo
        </button>
        <button
          type="button"
          className={btnCls}
          disabled={!canRedo || isBusy}
          onClick={onRedo}
          title="Redo (Ctrl+Shift+Z)"
        >
          Redo
        </button>

        <span className="mx-1 h-4 w-px bg-slate-700/60" />

        <div className="relative">
          <button
            type="button"
            className={btnCls}
            onClick={() => setVersionOpen((v) => !v)}
            title="Create named milestone version (Ctrl+S)"
          >
            Save Version
          </button>
          {versionOpen && (
            <form
              onSubmit={(e) => {
                e.preventDefault();
                if (!versionLabel.trim()) return;
                onSaveNamedVersion(versionLabel.trim());
                setVersionLabel("");
                setVersionOpen(false);
              }}
              className={`absolute left-0 top-9 z-40 w-64 rounded-md border p-3 shadow-xl ${
                dark ? "border-slate-700 bg-slate-900" : "border-slate-200 bg-white"
              }`}
            >
              <label htmlFor="named-version-label" className="block text-[11px] font-medium opacity-80">
                Milestone label (Rev {model?.revision ?? 0})
              </label>
              <input
                id="named-version-label"
                autoFocus
                value={versionLabel}
                onChange={(e) => setVersionLabel(e.target.value)}
                placeholder="e.g. Schematic Option A"
                className={`mt-1.5 w-full rounded border px-2 py-1 text-xs ${
                  dark ? "border-slate-700 bg-slate-950 text-slate-100" : "border-slate-300 bg-white text-slate-900"
                }`}
              />
              <div className="mt-2 flex justify-end gap-1.5">
                <button type="button" className={btnCls} onClick={() => setVersionOpen(false)}>
                  Cancel
                </button>
                <button
                  type="submit"
                  className="rounded bg-blue-600 px-2.5 py-1 text-xs font-medium text-white hover:bg-blue-500"
                >
                  Save
                </button>
              </div>
            </form>
          )}
        </div>

        <span className="mx-1 h-4 w-px bg-slate-700/60" />

        <button
          type="button"
          className={snapSettings.snapToGrid ? activeBtnCls : btnCls}
          onClick={() => updateSnapSettings({ snapToGrid: !snapSettings.snapToGrid })}
          title="Toggle grid snapping"
        >
          Grid {snapSettings.gridStepMm}mm
        </button>
        <button
          type="button"
          className={snapSettings.snapToEndpoints ? activeBtnCls : btnCls}
          onClick={() =>
            updateSnapSettings({
              snapToEndpoints: !snapSettings.snapToEndpoints,
              snapToIntersections: !snapSettings.snapToEndpoints,
            })
          }
          title="Toggle endpoint & intersection snapping"
        >
          OSnap
        </button>
        <button
          type="button"
          className={snapSettings.orthoLock ? activeBtnCls : btnCls}
          onClick={() => updateSnapSettings({ orthoLock: !snapSettings.orthoLock })}
          title="Toggle 90° orthogonal constraint (or hold Shift)"
        >
          Ortho
        </button>
        <button
          type="button"
          className={btnCls}
          onClick={() => setDisplayUnit(displayUnit === "m" ? "mm" : "m")}
          title="Switch display units between metres and millimetres"
        >
          Unit: {displayUnit}
        </button>
        <button type="button" className={btnCls} onClick={onZoomToFit} title="Zoom to fit plot (F)">
          Fit
        </button>
      </div>

      {/* Right: 2D/3D/Split Switcher, Theme, History, Copilot & Export */}
      <div className="flex items-center gap-1.5">
        <div
          className={`flex items-center rounded p-0.5 ${dark ? "bg-slate-800" : "bg-slate-100"}`}
          role="group"
          aria-label="Viewport mode"
        >
          {(
            [
              { id: "2d", label: "2D", hint: "1" },
              { id: "3d", label: "3D", hint: "2" },
              { id: "split", label: "Split", hint: "3" },
            ] as Array<{ id: ViewMode; label: string; hint: string }>
          ).map((vm) => (
            <button
              key={vm.id}
              type="button"
              onClick={() => setViewMode(vm.id)}
              title={`${vm.label} view (${vm.hint})`}
              className={`rounded px-2 py-0.5 text-xs font-medium ${
                viewMode === vm.id
                  ? "bg-blue-600 text-white"
                  : dark
                    ? "text-slate-300 hover:text-white"
                    : "text-slate-600 hover:text-slate-900"
              }`}
            >
              {vm.label}
            </button>
          ))}
        </div>

        <button type="button" className={btnCls} onClick={toggleTheme} title="Toggle dark/light editor theme">
          {dark ? "Light" : "Dark"}
        </button>
        <button type="button" className={showHistory ? activeBtnCls : btnCls} onClick={toggleHistory}>
          History
        </button>
        <button type="button" className={showCopilot ? activeBtnCls : btnCls} onClick={toggleCopilot}>
          Copilot
        </button>
        <button
          type="button"
          className={showIntelligence ? activeBtnCls : btnCls}
          onClick={toggleIntelligence}
          title="Performance analysis, What-If simulations, Design Memory & Plan Import"
        >
          Intel
        </button>
        <button
          type="button"
          className={showConstruction ? activeBtnCls : btnCls}
          onClick={toggleConstruction}
          title="BOQ, Quantity Takeoff, Regional Cost Estimation, Budget VE & CPM Schedule"
        >
          Cost
        </button>
        <button
          type="button"
          className={showWorkflows ? activeBtnCls : btnCls}
          onClick={toggleWorkflows}
          title="Comments, Approvals, Revision Visual Diff, DXF/IFC4/PDF, Documents & Contractor Portal"
        >
          Team
        </button>

        <div className="relative">
          <button
            type="button"
            onClick={() => setExportOpen((v) => !v)}
            className="rounded bg-blue-600 px-3 py-1 text-xs font-medium text-white hover:bg-blue-500"
          >
            Export ▾
          </button>
          {exportOpen && (
            <div
              className={`absolute right-0 top-9 z-40 w-48 rounded-md border py-1 text-xs shadow-xl ${
                dark ? "border-slate-700 bg-slate-900 text-slate-100" : "border-slate-200 bg-white text-slate-900"
              }`}
            >
              <button
                type="button"
                className="block w-full px-3 py-1.5 text-left hover:bg-blue-600/20"
                onClick={() => {
                  setExportOpen(false);
                  onExportPng();
                }}
              >
                Export PNG (2× Raster)
              </button>
              <button
                type="button"
                className="block w-full px-3 py-1.5 text-left hover:bg-blue-600/20"
                onClick={() => {
                  setExportOpen(false);
                  onExportSvg();
                }}
              >
                Export Scaled SVG
              </button>
              <button
                type="button"
                className="block w-full px-3 py-1.5 text-left hover:bg-blue-600/20"
                onClick={() => {
                  setExportOpen(false);
                  onExportPdf();
                }}
              >
                Export Dimensioned PDF
              </button>
            </div>
          )}
        </div>
      </div>
    </header>
  );
}
