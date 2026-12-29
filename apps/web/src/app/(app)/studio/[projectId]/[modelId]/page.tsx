"use client";

import React, { useCallback, useEffect, useRef } from "react";
import dynamic from "next/dynamic";
import { useParams } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArchonApiError } from "@archon/api-client";
import type { DesignCommandType } from "@archon/api-client";
import { exportLevelToSvg } from "@archon/cbm-ts";
import { AlertBanner, Skeleton } from "@archon/ui";
import { useArchonClient } from "@/lib/api";
import { useOrgStore } from "@/lib/org-store";
import { useStudioStore } from "@/lib/studio-store";
import { resolveStudioShortcut } from "@/lib/studio-shortcuts";
import { translateApiError } from "@/lib/friendly-messages";
import type { CadCanvasHandle } from "@/components/studio/CadCanvas";
import type { Viewport3DHandle } from "@/components/studio/Viewport3D";
import { StudioToolbar } from "@/components/studio/StudioToolbar";
import { HomeBuilderLeftPanel } from "@/components/studio/HomeBuilderLeftPanel";
import { HomeBuilderRightPanel } from "@/components/studio/HomeBuilderRightPanel";
import { StudioBottomBar } from "@/components/studio/StudioBottomBar";

const CadCanvas = dynamic(
  () => import("@/components/studio/CadCanvas").then((mod) => mod.CadCanvas),
  { ssr: false }
);

const Viewport3D = dynamic(
  () => import("@/components/studio/Viewport3D").then((mod) => mod.Viewport3D),
  { ssr: false }
);

function downloadBlob(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

export default function StudioEditorPage(): React.ReactElement {
  const params = useParams<{ projectId: string; modelId: string }>();
  const projectId = params.projectId;
  const modelId = params.modelId;
  const client = useArchonClient();
  const queryClient = useQueryClient();
  const activeOrgId = useOrgStore((s) => s.activeOrgId);
  const canvasRef = useRef<CadCanvasHandle>(null);
  const viewport3DRef = useRef<Viewport3DHandle>(null);

  const model = useStudioStore((s) => s.model);
  const derived = useStudioStore((s) => s.derived);
  const activeLevelId = useStudioStore((s) => s.activeLevelId);
  const selectedIds = useStudioStore((s) => s.selectedIds);
  const viewMode = useStudioStore((s) => s.viewMode);
  const setViewMode = useStudioStore((s) => s.setViewMode);
  const hydrateFromServer = useStudioStore((s) => s.hydrateFromServer);
  const setSaveStatus = useStudioStore((s) => s.setSaveStatus);
  const setActiveTool = useStudioStore((s) => s.setActiveTool);
  const setSelectedIds = useStudioStore((s) => s.setSelectedIds);
  const updateSnapSettings = useStudioStore((s) => s.updateSnapSettings);
  const snapSettings = useStudioStore((s) => s.snapSettings);

  const modelQuery = useQuery({
    queryKey: ["design-model", activeOrgId, projectId, modelId],
    queryFn: () => client.getDesignModel(activeOrgId!, projectId, modelId),
    enabled: Boolean(activeOrgId && projectId && modelId),
  });

  const revisionsQuery = useQuery({
    queryKey: ["design-revisions", activeOrgId, projectId, modelId],
    queryFn: () => client.listDesignRevisions(activeOrgId!, projectId, modelId),
    enabled: Boolean(activeOrgId && projectId && modelId),
  });

  const initialFitDone = useRef(false);
  useEffect(() => {
    if (modelQuery.data) {
      hydrateFromServer({
        model: modelQuery.data.document,
        derived: modelQuery.data.derived,
        validationIssues: modelQuery.data.validation_issues,
        canUndo: modelQuery.data.can_undo,
        canRedo: modelQuery.data.can_redo,
      });
      if (!initialFitDone.current) {
        initialFitDone.current = true;
        setTimeout(() => canvasRef.current?.zoomToFit(), 80);
      }
    }
  }, [modelQuery.data, hydrateFromServer]);

  const handleMutationError = useCallback(
    (err: unknown) => {
      const mode = useStudioStore.getState().uiMode;
      if (err instanceof ArchonApiError) {
        if (err.status === 409) {
          setSaveStatus("conflict", "Your home was updated elsewhere. Click Reload to sync.");
        } else {
          setSaveStatus("error", mode === "simple" ? translateApiError(err.message) : err.message);
        }
      } else {
        setSaveStatus("error", "Could not apply that change. Please try again.");
      }
    },
    [setSaveStatus]
  );

  const commandMutation = useMutation({
    mutationFn: async (vars: { type: DesignCommandType; payload: Record<string, unknown> }) => {
      if (!activeOrgId || !model) {
        throw new Error("Design model not loaded.");
      }
      setSaveStatus("saving");
      const commandId =
        typeof crypto !== "undefined" && "randomUUID" in crypto
          ? crypto.randomUUID()
          : `cmd-${Date.now()}-${Math.random().toString(16).slice(2)}`;
      return client.executeDesignCommand(activeOrgId, projectId, modelId, {
        command_id: commandId,
        type: vars.type,
        base_revision: model.revision,
        payload: vars.payload,
      });
    },
    onSuccess: (res) => {
      hydrateFromServer({
        model: res.document,
        derived: res.derived,
        validationIssues: res.validation_issues,
        canUndo: res.can_undo,
        canRedo: res.can_redo,
      });
      void queryClient.invalidateQueries({
        queryKey: ["design-revisions", activeOrgId, projectId, modelId],
      });
    },
    onError: handleMutationError,
  });

  const undoMutation = useMutation({
    mutationFn: () => {
      setSaveStatus("saving");
      return client.undoDesignRevision(activeOrgId!, projectId, modelId);
    },
    onSuccess: (res) => {
      hydrateFromServer({
        model: res.document,
        derived: res.derived,
        validationIssues: res.validation_issues,
        canUndo: res.can_undo,
        canRedo: res.can_redo,
      });
      setSelectedIds([]);
      void queryClient.invalidateQueries({
        queryKey: ["design-revisions", activeOrgId, projectId, modelId],
      });
    },
    onError: handleMutationError,
  });

  const redoMutation = useMutation({
    mutationFn: () => {
      setSaveStatus("saving");
      return client.redoDesignRevision(activeOrgId!, projectId, modelId);
    },
    onSuccess: (res) => {
      hydrateFromServer({
        model: res.document,
        derived: res.derived,
        validationIssues: res.validation_issues,
        canUndo: res.can_undo,
        canRedo: res.can_redo,
      });
      setSelectedIds([]);
      void queryClient.invalidateQueries({
        queryKey: ["design-revisions", activeOrgId, projectId, modelId],
      });
    },
    onError: handleMutationError,
  });

  const namedVersionMutation = useMutation({
    mutationFn: (label: string) => client.createNamedVersion(activeOrgId!, projectId, modelId, label),
    onSuccess: () => {
      setSaveStatus("saved", "Milestone saved");
    },
    onError: handleMutationError,
  });

  const dispatchCommand = useCallback(
    (type: DesignCommandType, payload: Record<string, unknown>) => {
      commandMutation.mutate({ type, payload });
    },
    [commandMutation]
  );

  const deleteSelection = useCallback(() => {
    if (!model || selectedIds.length === 0) return;
    const id = selectedIds[0]!;
    if (model.walls[id]) dispatchCommand("delete_wall", { wall_id: id, cascade_openings: true });
    else if (model.doors[id]) dispatchCommand("delete_door", { door_id: id });
    else if (model.windows[id]) dispatchCommand("delete_window", { window_id: id });
    else if (model.rooms[id]) dispatchCommand("delete_room", { room_id: id });
    else if (model.dimensions[id]) dispatchCommand("delete_dimension", { dimension_id: id });
    else if (model.furniture[id]) dispatchCommand("delete_furniture", { furniture_id: id });
    else if (model.roofs[id]) dispatchCommand("delete_roof", { roof_id: id });
    else if (model.slabs[id]) dispatchCommand("delete_slab", { slab_id: id });
    else if (model.staircases[id]) dispatchCommand("delete_staircase", { staircase_id: id });
    setSelectedIds([]);
  }, [model, selectedIds, dispatchCommand, setSelectedIds]);

  // Global CAD keyboard shortcuts
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null;
      const isEditable =
        target instanceof HTMLInputElement ||
        target instanceof HTMLTextAreaElement ||
        target instanceof HTMLSelectElement ||
        Boolean(target?.isContentEditable);

      const action = resolveStudioShortcut({
        key: e.key,
        ctrlKey: e.ctrlKey,
        metaKey: e.metaKey,
        shiftKey: e.shiftKey,
        isEditableTarget: isEditable,
      });
      if (!action) return;

      e.preventDefault();
      if (action.type === "tool") setActiveTool(action.tool);
      else if (action.type === "view_mode") setViewMode(action.mode);
      else if (action.type === "undo") undoMutation.mutate();
      else if (action.type === "redo") redoMutation.mutate();
      else if (action.type === "fit") {
        canvasRef.current?.zoomToFit();
        viewport3DRef.current?.zoomToFit();
      } else if (action.type === "toggle_ortho") {
        updateSnapSettings({ orthoLock: !snapSettings.orthoLock });
      } else if (action.type === "delete_selected") deleteSelection();
      else if (action.type === "escape") {
        setActiveTool("select");
        setSelectedIds([]);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [
    setActiveTool,
    setViewMode,
    setSelectedIds,
    undoMutation,
    redoMutation,
    deleteSelection,
    updateSnapSettings,
    snapSettings.orthoLock,
  ]);

  const handleExportPng = () => {
    const dataUrl =
      viewMode === "3d"
        ? viewport3DRef.current?.exportPngDataUrl()
        : canvasRef.current?.exportPngDataUrl();
    if (!dataUrl || !model) return;
    const a = document.createElement("a");
    a.href = dataUrl;
    a.download = `${model.metadata.name.replace(/\s+/g, "_")}_${viewMode}_rev${model.revision}.png`;
    a.click();
  };

  const handleExportSvg = () => {
    if (!model || !activeLevelId) return;
    const svg = exportLevelToSvg(model, activeLevelId, derived?.rooms ?? {});
    downloadBlob(
      new Blob([svg], { type: "image/svg+xml;charset=utf-8" }),
      `${model.metadata.name.replace(/\s+/g, "_")}_rev${model.revision}.svg`
    );
  };

  const handleExportPdf = () => {
    if (!model || !activeLevelId) return;
    const svg = exportLevelToSvg(model, activeLevelId, derived?.rooms ?? {});
    const levelName = model.levels[activeLevelId]?.name ?? "Floor Plan";
    const roomRows = Object.values(model.rooms)
      .filter((r) => r.level_id === activeLevelId)
      .map((r) => {
        const d = derived?.rooms[r.id];
        return `<tr><td>${r.name}</td><td>${r.function}</td><td>${d ? d.area_m2.toFixed(2) : "—"} m²</td></tr>`;
      })
      .join("");

    const printWin = window.open("", "_blank", "width=1100,height=800");
    if (!printWin) return;
    printWin.document.write(`<!doctype html>
<html>
<head>
  <title>${model.metadata.name} — ${levelName} (Rev ${model.revision})</title>
  <style>
    @page { size: landscape; margin: 12mm; }
    body { font-family: system-ui, sans-serif; color: #0f172a; margin: 0; }
    .sheet { border: 2px solid #0f172a; padding: 12px; }
    .plan svg { width: 100%; height: auto; max-height: 68vh; display: block; }
    .meta { display: flex; justify-content: space-between; border-top: 1px solid #0f172a; margin-top: 10px; padding-top: 8px; font-size: 12px; }
    table { border-collapse: collapse; margin-top: 8px; font-size: 11px; width: 100%; }
    th, td { border: 1px solid #cbd5e1; padding: 4px 8px; text-align: left; }
  </style>
</head>
<body>
  <div class="sheet">
    <div class="plan">${svg}</div>
    ${roomRows ? `<table><thead><tr><th>Room</th><th>Function</th><th>Net Area</th></tr></thead><tbody>${roomRows}</tbody></table>` : ""}
    <div class="meta">
      <div><strong>ARCHON AI</strong> · ${model.metadata.name} · ${levelName}</div>
      <div>Revision ${model.revision} · Canonical Units: mm · Scale: Fit to Sheet</div>
    </div>
  </div>
  <script>window.onload = () => { window.print(); };</script>
</body>
</html>`);
    printWin.document.close();
  };

  if (!activeOrgId || modelQuery.isLoading) {
    return (
      <div className="flex h-screen flex-col gap-4 bg-slate-950 p-6">
        <Skeleton className="h-10 w-full" />
        <Skeleton className="flex-1 w-full" />
      </div>
    );
  }

  if (modelQuery.isError) {
    return (
      <div className="mx-auto max-w-xl p-8">
        <AlertBanner
          tone="error"
          title="Could not open 2D Studio"
          message={
            modelQuery.error instanceof ArchonApiError
              ? modelQuery.error.message
              : "Failed to load canonical building model."
          }
        />
      </div>
    );
  }

  const isBusy =
    commandMutation.isPending || undoMutation.isPending || redoMutation.isPending;

  return (
    <div className="flex h-screen w-screen flex-col overflow-hidden bg-slate-950">
      <StudioToolbar
        projectId={projectId}
        onUndo={() => undoMutation.mutate()}
        onRedo={() => redoMutation.mutate()}
        onReload={() => {
          void modelQuery.refetch();
          void revisionsQuery.refetch();
        }}
        onSaveNamedVersion={(label) => namedVersionMutation.mutate(label)}
        onZoomToFit={() => {
          canvasRef.current?.zoomToFit();
          viewport3DRef.current?.zoomToFit();
        }}
        onExportPng={handleExportPng}
        onExportSvg={handleExportSvg}
        onExportPdf={handleExportPdf}
        isBusy={isBusy}
      />

      <div className="flex min-h-0 flex-1 overflow-hidden">
        <HomeBuilderLeftPanel onCommand={dispatchCommand} />
        <main className="relative flex min-w-0 flex-1 overflow-hidden">
          {(viewMode === "2d" || viewMode === "split") && (
            <div className={viewMode === "split" ? "h-full w-1/2 border-r border-slate-300 dark:border-slate-800" : "h-full w-full"}>
              <CadCanvas ref={canvasRef} onCommand={dispatchCommand} />
            </div>
          )}
          {(viewMode === "3d" || viewMode === "split") && (
            <div className={viewMode === "split" ? "h-full w-1/2" : "h-full w-full"}>
              <Viewport3D ref={viewport3DRef} />
            </div>
          )}
        </main>
        <HomeBuilderRightPanel
          projectId={projectId}
          modelId={modelId}
          onCommand={dispatchCommand}
          onProposalApplied={(res) => {
            hydrateFromServer({
              model: res.document,
              derived: res.derived,
              validationIssues: res.validation_issues,
              canUndo: res.can_undo,
              canRedo: res.can_redo,
            });
            setSelectedIds([]);
            void queryClient.invalidateQueries({
              queryKey: ["design-revisions", activeOrgId, projectId, modelId],
            });
          }}
        />
      </div>

      <StudioBottomBar
        revisions={revisionsQuery.data ?? []}
        onCommitNumericLength={(mm) => canvasRef.current?.commitNumericLength(mm)}
        onZoomToFit={() => {
          canvasRef.current?.zoomToFit();
          viewport3DRef.current?.zoomToFit();
        }}
        onZoomIn={() => canvasRef.current?.zoomIn()}
        onZoomOut={() => canvasRef.current?.zoomOut()}
        onAddFloor={(name) =>
          dispatchCommand("create_level", {
            name,
            height_mm: 3200,
            default_wall_height_mm: 3000,
          })
        }
      />
    </div>
  );
}
