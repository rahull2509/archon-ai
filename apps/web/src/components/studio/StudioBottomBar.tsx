"use client";

import React from "react";
import { CheckCircle2, Grid3x3, Layers, Maximize2, Minus, Plus, AlertTriangle } from "lucide-react";
import type { RevisionRecordDTO } from "@archon/api-client";
import { useStudioStore } from "@/lib/studio-store";
import { formatFriendlyLength } from "@/lib/friendly-messages";

interface StudioBottomBarProps {
  revisions: RevisionRecordDTO[];
  onCommitNumericLength: (mm: number) => void;
  onZoomToFit: () => void;
  onZoomIn?: () => void;
  onZoomOut?: () => void;
  onAddFloor?: (name: string) => void;
}

export function StudioBottomBar({
  revisions,
  onCommitNumericLength,
  onZoomToFit,
  onZoomIn,
  onZoomOut,
  onAddFloor,
}: StudioBottomBarProps): React.ReactElement {
  const model = useStudioStore((s) => s.model);
  const uiMode = useStudioStore((s) => s.uiMode);
  const activeLevelId = useStudioStore((s) => s.activeLevelId);
  const setActiveLevelId = useStudioStore((s) => s.setActiveLevelId);
  const cursorWorld = useStudioStore((s) => s.cursorWorld);
  const activeSnap = useStudioStore((s) => s.activeSnap);
  const snapSettings = useStudioStore((s) => s.snapSettings);
  const updateSnapSettings = useStudioStore((s) => s.updateSnapSettings);
  const viewport = useStudioStore((s) => s.viewport);
  const displayUnit = useStudioStore((s) => s.displayUnit);
  const setDisplayUnit = useStudioStore((s) => s.setDisplayUnit);
  const selectedIds = useStudioStore((s) => s.selectedIds);
  const validationIssues = useStudioStore((s) => s.validationIssues);
  const numericInput = useStudioStore((s) => s.numericInput);
  const setNumericInput = useStudioStore((s) => s.setNumericInput);
  const showHistory = useStudioStore((s) => s.showHistory);
  const toggleHistory = useStudioStore((s) => s.toggleHistory);
  const editorTheme = useStudioStore((s) => s.editorTheme);

  const dark = editorTheme === "dark";
  const barCls = dark
    ? "border-slate-800 bg-slate-900 text-slate-300"
    : "border-slate-200 bg-white text-slate-700";

  const sortedLevels = model
    ? Object.values(model.levels).sort((a, b) => a.index - b.index)
    : [];

  // =========================================================================
  // SIMPLE MODE BOTTOM BAR: Floor Switcher, Zoom, Grid/Units & Friendly Status
  // =========================================================================
  if (uiMode === "simple") {
    return (
      <footer className={`flex h-10 shrink-0 items-center justify-between gap-3 border-t px-3 text-xs ${barCls}`}>
        {/* Floor Selector */}
        <div className="flex items-center gap-1.5 overflow-x-auto">
          <span className="inline-flex items-center gap-1 text-[11px] font-medium opacity-65">
            <Layers className="h-3.5 w-3.5" />
            <span className="hidden sm:inline">Floors:</span>
          </span>
          {sortedLevels.map((lv) => {
            const active = lv.id === activeLevelId;
            return (
              <button
                key={lv.id}
                type="button"
                onClick={() => setActiveLevelId(lv.id)}
                className={`rounded-md px-2.5 py-1 text-xs font-medium transition-colors ${
                  active
                    ? "bg-blue-600 text-white shadow-sm"
                    : dark
                      ? "bg-slate-800 text-slate-300 hover:bg-slate-700"
                      : "bg-slate-100 text-slate-700 hover:bg-slate-200"
                }`}
              >
                {lv.name}
              </button>
            );
          })}
          {onAddFloor && (
            <button
              type="button"
              onClick={() => onAddFloor(`Floor ${sortedLevels.length + 1}`)}
              className="inline-flex items-center gap-0.5 rounded-md border border-dashed border-blue-500/50 px-2 py-1 text-[11px] font-medium text-blue-600 hover:bg-blue-600/10 dark:text-blue-400"
              title="Add an upper floor to your home"
            >
              <Plus className="h-3 w-3" />
              Floor
            </button>
          )}
        </div>

        {/* Center: Zoom & Snap Controls */}
        <div className="flex items-center gap-1.5">
          <div
            className={`flex items-center rounded-lg border ${
              dark ? "border-slate-700 bg-slate-950" : "border-slate-200 bg-slate-50"
            }`}
          >
            <button
              type="button"
              onClick={onZoomOut}
              className="px-2 py-1 hover:text-blue-600"
              title="Zoom out"
              aria-label="Zoom out"
            >
              <Minus className="h-3.5 w-3.5" />
            </button>
            <button
              type="button"
              onClick={onZoomToFit}
              className="border-x border-slate-200 px-2.5 py-1 text-[11px] font-medium hover:text-blue-600 dark:border-slate-700"
              title="Fit home to screen (F)"
            >
              {Math.round(viewport.scale * 2500)}%
            </button>
            <button
              type="button"
              onClick={onZoomIn}
              className="px-2 py-1 hover:text-blue-600"
              title="Zoom in"
              aria-label="Zoom in"
            >
              <Plus className="h-3.5 w-3.5" />
            </button>
          </div>

          <button
            type="button"
            onClick={onZoomToFit}
            className={`rounded-lg p-1.5 ${dark ? "hover:bg-slate-800" : "hover:bg-slate-100"}`}
            title="Fit home to view"
            aria-label="Fit home to view"
          >
            <Maximize2 className="h-3.5 w-3.5" />
          </button>

          <button
            type="button"
            onClick={() => updateSnapSettings({ snapToGrid: !snapSettings.snapToGrid })}
            className={`inline-flex items-center gap-1 rounded-lg px-2 py-1 text-[11px] font-medium ${
              snapSettings.snapToGrid
                ? "bg-blue-600/15 text-blue-600 dark:text-blue-400"
                : "opacity-60 hover:opacity-100"
            }`}
            title="Toggle magnetic grid snapping"
          >
            <Grid3x3 className="h-3.5 w-3.5" />
            <span className="hidden md:inline">Snap</span>
          </button>

          <button
            type="button"
            onClick={() => setDisplayUnit(displayUnit === "ft" ? "m" : "ft")}
            className={`rounded-lg px-2 py-1 text-[11px] font-semibold ${
              dark ? "bg-slate-800 hover:bg-slate-700" : "bg-slate-100 hover:bg-slate-200"
            }`}
            title="Switch between Feet & Meters"
          >
            {displayUnit === "ft" ? "ft / in" : "Meters"}
          </button>
        </div>

        {/* Right: Friendly Design Status */}
        <div className="hidden items-center gap-2 sm:flex">
          {validationIssues.length === 0 ? (
            <span className="inline-flex items-center gap-1 text-[11px] font-medium text-emerald-600 dark:text-emerald-400">
              <CheckCircle2 className="h-3.5 w-3.5" />
              Design looks great
            </span>
          ) : (
            <span className="inline-flex items-center gap-1 text-[11px] font-medium text-amber-600 dark:text-amber-400">
              <AlertTriangle className="h-3.5 w-3.5" />
              {validationIssues.length} tip{validationIssues.length > 1 ? "s" : ""} to review
            </span>
          )}
        </div>
      </footer>
    );
  }

  // =========================================================================
  // PROFESSIONAL MODE BOTTOM BAR (Full Precision CAD Status + Revision History)
  // =========================================================================
  return (
    <div className={`shrink-0 border-t ${barCls}`}>
      {showHistory && (
        <div
          className={`max-h-44 overflow-y-auto border-b px-3 py-2 text-xs ${
            dark ? "border-slate-800 bg-slate-950/90" : "border-slate-200 bg-slate-50"
          }`}
        >
          <div className="mb-1.5 flex items-center justify-between">
            <span className="text-[11px] font-semibold uppercase tracking-wider opacity-70">
              Revision History ({revisions.length})
            </span>
            <button
              type="button"
              onClick={toggleHistory}
              className="text-[11px] opacity-60 hover:opacity-100"
            >
              Close
            </button>
          </div>
          {revisions.length === 0 ? (
            <p className="text-[11px] opacity-60">No committed revisions yet.</p>
          ) : (
            <div className="space-y-1 font-mono text-[11px]">
              {revisions.map((rev) => (
                <div
                  key={rev.id}
                  className={`flex items-center justify-between rounded px-2 py-1 ${
                    dark ? "bg-slate-900" : "bg-white"
                  }`}
                >
                  <div className="flex items-center gap-2 overflow-hidden">
                    <span className="font-semibold text-blue-400">r{rev.number}</span>
                    <span className="rounded bg-slate-800/60 px-1.5 py-0.5 text-[10px]">
                      {rev.command_type}
                    </span>
                    <span className="truncate font-sans">{rev.summary}</span>
                  </div>
                  <span className="shrink-0 text-[10px] opacity-60">{rev.content_hash.slice(0, 10)}</span>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      <footer className="flex h-8 items-center justify-between gap-4 px-3 font-mono text-[11px]">
        <div className="flex items-center gap-4">
          <span>
            X: {formatFriendlyLength(cursorWorld.x, displayUnit)} · Y:{" "}
            {formatFriendlyLength(cursorWorld.y, displayUnit)}
          </span>
          <span className="rounded bg-slate-800/60 px-1.5 py-0.5 text-[10px] uppercase">
            Snap: {activeSnap?.kind ?? "none"}
          </span>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              const parsed = Number(numericInput);
              if (Number.isFinite(parsed) && parsed > 0) {
                onCommitNumericLength(Math.round(parsed));
              }
            }}
            className="flex items-center gap-1"
          >
            <label htmlFor="cad-length-input" className="opacity-65">
              Len(mm):
            </label>
            <input
              id="cad-length-input"
              value={numericInput}
              onChange={(e) => setNumericInput(e.target.value)}
              placeholder="e.g. 4000"
              className={`w-20 rounded border px-1.5 py-0.5 text-[11px] ${
                dark ? "border-slate-700 bg-slate-950 text-slate-100" : "border-slate-300 bg-white text-slate-900"
              }`}
            />
          </form>
        </div>

        <div className="flex items-center gap-3">
          <span>Selected: {selectedIds.length}</span>
          <span className={validationIssues.length > 0 ? "text-amber-400" : "text-emerald-400"}>
            Issues: {validationIssues.length}
          </span>
          <button type="button" onClick={onZoomToFit} className="hover:underline" title="Reset zoom to fit">
            Zoom: {Math.round(viewport.scale * 2500)}%
          </button>
        </div>
      </footer>
    </div>
  );
}
