"use client";

import React from "react";
import type { RevisionRecordDTO } from "@archon/api-client";
import { formatLength } from "@archon/cbm-ts";
import { useStudioStore } from "@/lib/studio-store";

interface StudioBottomBarProps {
  revisions: RevisionRecordDTO[];
  onCommitNumericLength: (mm: number) => void;
  onZoomToFit: () => void;
}

export function StudioBottomBar({
  revisions,
  onCommitNumericLength,
  onZoomToFit,
}: StudioBottomBarProps): React.ReactElement {
  const cursorWorld = useStudioStore((s) => s.cursorWorld);
  const activeSnap = useStudioStore((s) => s.activeSnap);
  const viewport = useStudioStore((s) => s.viewport);
  const displayUnit = useStudioStore((s) => s.displayUnit);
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

  return (
    <div className={`shrink-0 border-t ${barCls}`}>
      {/* Expandable Revision History Drawer */}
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

      {/* Compact CAD Status Bar */}
      <footer className="flex h-8 items-center justify-between gap-4 px-3 font-mono text-[11px]">
        <div className="flex items-center gap-4">
          <span>
            X: {formatLength(cursorWorld.x, displayUnit)} · Y: {formatLength(cursorWorld.y, displayUnit)}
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
