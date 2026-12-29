"use client";

import React, { useState } from "react";
import Link from "next/link";
import {
  ArrowLeft,
  Box,
  Columns2,
  Download,
  Moon,
  Redo2,
  Sparkles,
  Square,
  Sun,
  Undo2,
} from "lucide-react";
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
  const uiMode = useStudioStore((s) => s.uiMode);
  const setUIMode = useStudioStore((s) => s.setUIMode);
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
  const isPro = uiMode === "pro";

  const barCls = dark
    ? "border-slate-800 bg-slate-900 text-slate-100"
    : "border-slate-200 bg-white text-slate-900";
  const btnCls = dark
    ? "inline-flex items-center gap-1 rounded-lg px-2.5 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-800 disabled:opacity-40"
    : "inline-flex items-center gap-1 rounded-lg px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100 disabled:opacity-40";
  const activeBtnCls = dark
    ? "inline-flex items-center gap-1 rounded-lg bg-blue-600/25 px-2.5 py-1.5 text-xs font-medium text-blue-300 ring-1 ring-blue-500/40"
    : "inline-flex items-center gap-1 rounded-lg bg-blue-50 px-2.5 py-1.5 text-xs font-medium text-blue-700 ring-1 ring-blue-300";

  const statusBadge = () => {
    if (saveStatus === "saving") {
      return (
        <span className="rounded-full bg-amber-500/15 px-2.5 py-0.5 text-[11px] font-medium text-amber-600 dark:text-amber-400">
          Saving…
        </span>
      );
    }
    if (saveStatus === "conflict") {
      return (
        <button
          type="button"
          onClick={onReload}
          className="rounded-full bg-red-500/15 px-2.5 py-0.5 text-[11px] font-medium text-red-600 hover:bg-red-500/25 dark:text-red-400"
        >
          Updated elsewhere · Reload
        </button>
      );
    }
    if (saveStatus === "error") {
      return (
        <span
          title={statusMessage ?? "Action could not be completed"}
          className="max-w-xs truncate rounded-full bg-red-500/15 px-2.5 py-0.5 text-[11px] font-medium text-red-600 dark:text-red-400"
        >
          {statusMessage ?? "Adjustment needed"}
        </span>
      );
    }
    return (
      <span className="rounded-full bg-emerald-500/15 px-2.5 py-0.5 text-[11px] font-medium text-emerald-700 dark:text-emerald-400">
        {isPro ? `Rev ${model?.revision ?? 0} · Saved` : "All changes saved"}
      </span>
    );
  };

  return (
    <header className={`flex h-13 shrink-0 items-center justify-between gap-2 border-b px-3 py-1.5 ${barCls}`}>
      {/* Left: Back, Home Title & Autosave */}
      <div className="flex min-w-0 items-center gap-2.5">
        <Link
          href={`/projects/${projectId}`}
          className={`inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-semibold ${
            dark
              ? "bg-slate-800 text-slate-100 hover:bg-slate-700"
              : "bg-slate-100 text-slate-800 hover:bg-slate-200"
          }`}
          title="Back to project"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          <span className="hidden sm:inline">Projects</span>
        </Link>

        <div className="flex min-w-0 items-center gap-2">
          <span className="truncate text-sm font-semibold tracking-tight">
            {model?.metadata.name ?? "Loading home…"}
          </span>
          {statusBadge()}
        </div>
      </div>

      {/* Center: Undo/Redo + (Pro-only precision controls) + View Mode Switch */}
      <div className="flex items-center gap-1.5">
        <button
          type="button"
          className={btnCls}
          disabled={!canUndo || isBusy}
          onClick={onUndo}
          title="Undo (Ctrl+Z)"
          aria-label="Undo"
        >
          <Undo2 className="h-3.5 w-3.5" />
          <span className="hidden md:inline">Undo</span>
        </button>
        <button
          type="button"
          className={btnCls}
          disabled={!canRedo || isBusy}
          onClick={onRedo}
          title="Redo (Ctrl+Shift+Z)"
          aria-label="Redo"
        >
          <Redo2 className="h-3.5 w-3.5" />
          <span className="hidden md:inline">Redo</span>
        </button>

        <span className="mx-0.5 h-5 w-px bg-slate-300/60 dark:bg-slate-700" />

        {/* 2D / 3D / Split Switch */}
        <div
          className={`flex items-center rounded-lg p-0.5 ${dark ? "bg-slate-800" : "bg-slate-100"}`}
          role="group"
          aria-label="Viewport mode"
        >
          {(
            [
              { id: "2d", label: "2D Plan", short: "2D", icon: Square, hint: "1" },
              { id: "3d", label: "3D Home", short: "3D", icon: Box, hint: "2" },
              { id: "split", label: "Split", short: "Split", icon: Columns2, hint: "3" },
            ] as Array<{
              id: ViewMode;
              label: string;
              short: string;
              icon: React.ComponentType<{ className?: string }>;
              hint: string;
            }>
          ).map((vm) => (
            <button
              key={vm.id}
              type="button"
              onClick={() => setViewMode(vm.id)}
              title={`${vm.label} (${vm.hint})`}
              className={`inline-flex items-center gap-1 rounded-md px-2.5 py-1 text-xs font-medium transition-colors ${
                viewMode === vm.id
                  ? "bg-blue-600 text-white shadow-sm"
                  : dark
                    ? "text-slate-300 hover:text-white"
                    : "text-slate-600 hover:text-slate-900"
              }`}
            >
              <vm.icon className="h-3.5 w-3.5" />
              <span>{isPro ? vm.short : vm.label}</span>
            </button>
          ))}
        </div>

        {/* Pro-only Precision CAD Controls */}
        {isPro && (
          <>
            <span className="mx-0.5 h-5 w-px bg-slate-300/60 dark:bg-slate-700" />
            <div className="relative">
              <button
                type="button"
                className={btnCls}
                onClick={() => setVersionOpen((v) => !v)}
                title="Create named milestone version"
              >
                Save Ver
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
                  className={`absolute left-0 top-9 z-40 w-64 rounded-lg border p-3 shadow-xl ${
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
              title="Toggle 90° orthogonal constraint"
            >
              Ortho
            </button>
            <button
              type="button"
              className={btnCls}
              onClick={() =>
                setDisplayUnit(displayUnit === "ft" ? "m" : displayUnit === "m" ? "mm" : "ft")
              }
              title="Cycle display units (ft / m / mm)"
            >
              {displayUnit}
            </button>
            <button type="button" className={btnCls} onClick={onZoomToFit} title="Zoom to fit (F)">
              Fit
            </button>
          </>
        )}
      </div>

      {/* Right: Simple/Pro Mode Toggle, AI Assistant, Pro Drawers, Theme & Export */}
      <div className="flex items-center gap-1.5">
        {/* Simple vs Pro Mode Switcher */}
        <div
          className={`flex items-center rounded-lg p-0.5 ${dark ? "bg-slate-800" : "bg-slate-100"}`}
          role="group"
          aria-label="Interface complexity mode"
        >
          <button
            type="button"
            onClick={() => setUIMode("simple")}
            className={`rounded-md px-2 py-1 text-[11px] font-semibold transition-colors ${
              uiMode === "simple"
                ? "bg-white text-slate-900 shadow-sm dark:bg-slate-700 dark:text-white"
                : dark
                  ? "text-slate-400 hover:text-slate-200"
                  : "text-slate-500 hover:text-slate-900"
            }`}
            title="Beginner-friendly visual drag-and-drop Home Builder"
          >
            Simple
          </button>
          <button
            type="button"
            onClick={() => setUIMode("pro")}
            className={`rounded-md px-2 py-1 text-[11px] font-semibold transition-colors ${
              uiMode === "pro"
                ? "bg-white text-slate-900 shadow-sm dark:bg-slate-700 dark:text-white"
                : dark
                  ? "text-slate-400 hover:text-slate-200"
                  : "text-slate-500 hover:text-slate-900"
            }`}
            title="Full architectural CAD tools, layers, BOQ & engineering analysis"
          >
            Pro
          </button>
        </div>

        {/* AI Assistant CTA */}
        <button
          type="button"
          onClick={toggleCopilot}
          className={
            showCopilot
              ? "inline-flex items-center gap-1.5 rounded-lg bg-violet-600 px-3 py-1.5 text-xs font-semibold text-white shadow-sm"
              : "inline-flex items-center gap-1.5 rounded-lg bg-violet-600/15 px-3 py-1.5 text-xs font-semibold text-violet-700 hover:bg-violet-600/25 dark:text-violet-300"
          }
          title="Open AI Home Designer"
        >
          <Sparkles className="h-3.5 w-3.5" />
          <span>AI Assistant</span>
        </button>

        {isPro && (
          <>
            <button type="button" className={showHistory ? activeBtnCls : btnCls} onClick={toggleHistory}>
              History
            </button>
            <button type="button" className={showIntelligence ? activeBtnCls : btnCls} onClick={toggleIntelligence}>
              Intel
            </button>
            <button type="button" className={showConstruction ? activeBtnCls : btnCls} onClick={toggleConstruction}>
              Cost
            </button>
            <button type="button" className={showWorkflows ? activeBtnCls : btnCls} onClick={toggleWorkflows}>
              Team
            </button>
          </>
        )}

        <button
          type="button"
          className={btnCls}
          onClick={toggleTheme}
          title={dark ? "Switch to light theme" : "Switch to dark theme"}
          aria-label="Toggle theme"
        >
          {dark ? <Sun className="h-3.5 w-3.5" /> : <Moon className="h-3.5 w-3.5" />}
        </button>

        <div className="relative">
          <button
            type="button"
            onClick={() => setExportOpen((v) => !v)}
            className="inline-flex items-center gap-1 rounded-lg bg-blue-600 px-3 py-1.5 text-xs font-semibold text-white shadow-sm hover:bg-blue-500"
          >
            <Download className="h-3.5 w-3.5" />
            <span>Export</span>
          </button>
          {exportOpen && (
            <div
              className={`absolute right-0 top-10 z-40 w-52 rounded-xl border py-1.5 text-xs shadow-xl ${
                dark ? "border-slate-700 bg-slate-900 text-slate-100" : "border-slate-200 bg-white text-slate-900"
              }`}
            >
              <button
                type="button"
                className="block w-full px-3.5 py-2 text-left hover:bg-blue-600/10"
                onClick={() => {
                  setExportOpen(false);
                  onExportPng();
                }}
              >
                Save Image (PNG)
              </button>
              <button
                type="button"
                className="block w-full px-3.5 py-2 text-left hover:bg-blue-600/10"
                onClick={() => {
                  setExportOpen(false);
                  onExportSvg();
                }}
              >
                Download Floor Plan (SVG)
              </button>
              <button
                type="button"
                className="block w-full px-3.5 py-2 text-left hover:bg-blue-600/10"
                onClick={() => {
                  setExportOpen(false);
                  onExportPdf();
                }}
              >
                Print / Export PDF Sheet
              </button>
            </div>
          )}
        </div>
      </div>
    </header>
  );
}
