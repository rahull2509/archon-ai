"use client";

import React, { forwardRef, useEffect, useImperativeHandle, useMemo, useRef, useState } from "react";
import { Arc, Circle, Group, Layer, Line, Rect, Stage, Text } from "react-konva";
import type Konva from "konva";
import type { Point2D, Wall } from "@archon/cbm-ts";
import {
  distanceMm,
  isWallVisible,
  projectPointToSegment,
  resolveDimensionEndpoints,
  selectWallsInBox,
  snapPoint,
  wallQuadPoints,
} from "@archon/cbm-ts";
import type { DesignCommandType } from "@archon/api-client";
import { FURNITURE_CATALOG } from "@archon/engine-3d";
import { useStudioStore } from "@/lib/studio-store";
import { formatFriendlyDimensions, formatFriendlyLength } from "@/lib/friendly-messages";
import {
  HOME_BUILDER_CATALOG,
  resolveCatalogDrop,
  type HomeBuilderCatalogItem,
  type ResolvedDropAction,
} from "@/lib/home-builder-catalog";

export interface CadCanvasHandle {
  exportPngDataUrl: () => string | null;
  zoomToFit: () => void;
  zoomIn: () => void;
  zoomOut: () => void;
  commitNumericLength: (mm: number) => void;
}

interface CadCanvasProps {
  onCommand: (type: DesignCommandType, payload: Record<string, unknown>) => void;
}

interface ContextMenuState {
  screenX: number;
  screenY: number;
  entityId: string;
  entityKind: "wall" | "door" | "window" | "room" | "dimension" | "furniture";
}

export const CadCanvas = forwardRef<CadCanvasHandle, CadCanvasProps>(function CadCanvas(
  { onCommand },
  ref
) {
  const containerRef = useRef<HTMLDivElement>(null);
  const stageRef = useRef<Konva.Stage>(null);

  const model = useStudioStore((s) => s.model);
  const derived = useStudioStore((s) => s.derived);
  const validationIssues = useStudioStore((s) => s.validationIssues);
  const activeTool = useStudioStore((s) => s.activeTool);
  const activeLevelId = useStudioStore((s) => s.activeLevelId);
  const selectedIds = useStudioStore((s) => s.selectedIds);
  const layers = useStudioStore((s) => s.layers);
  const snapSettings = useStudioStore((s) => s.snapSettings);
  const displayUnit = useStudioStore((s) => s.displayUnit);
  const defaultWallThicknessMm = useStudioStore((s) => s.defaultWallThicknessMm);
  const defaultWallKind = useStudioStore((s) => s.defaultWallKind);
  const activeFurnitureKey = useStudioStore((s) => s.activeFurnitureKey);
  const editorTheme = useStudioStore((s) => s.editorTheme);
  const viewport = useStudioStore((s) => s.viewport);
  const setViewport = useStudioStore((s) => s.setViewport);
  const setSelectedIds = useStudioStore((s) => s.setSelectedIds);
  const setCursor = useStudioStore((s) => s.setCursor);
  const activeSnap = useStudioStore((s) => s.activeSnap);
  const setNumericInput = useStudioStore((s) => s.setNumericInput);
  const uiMode = useStudioStore((s) => s.uiMode);
  const activeDragItem = useStudioStore((s) => s.activeDragItem);
  const setActiveDragItem = useStudioStore((s) => s.setActiveDragItem);
  const recordRecentItem = useStudioStore((s) => s.recordRecentItem);
  const setSaveStatus = useStudioStore((s) => s.setSaveStatus);
  const setActiveTool = useStudioStore((s) => s.setActiveTool);
  const setDefaultWallKind = useStudioStore((s) => s.setDefaultWallKind);
  const setDefaultWallThicknessMm = useStudioStore((s) => s.setDefaultWallThicknessMm);
  const showEmptyCanvasTip = useStudioStore((s) => s.showEmptyCanvasTip);
  const dismissEmptyCanvasTip = useStudioStore((s) => s.dismissEmptyCanvasTip);
  const toggleCopilot = useStudioStore((s) => s.toggleCopilot);

  const [size, setSize] = useState({ width: 960, height: 640 });
  const [dropPreview, setDropPreview] = useState<{
    item: HomeBuilderCatalogItem;
    resolved: ResolvedDropAction;
  } | null>(null);
  const [draftStart, setDraftStart] = useState<Point2D | null>(null);
  const [draftCurrent, setDraftCurrent] = useState<Point2D | null>(null);
  const [marquee, setMarquee] = useState<{ start: Point2D; end: Point2D } | null>(null);
  const [isPanning, setIsPanning] = useState(false);
  const [panOrigin, setPanOrigin] = useState<{ x: number; y: number; ox: number; oy: number } | null>(
    null
  );
  const [contextMenu, setContextMenu] = useState<ContextMenuState | null>(null);

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;
    const obs = new ResizeObserver((entries) => {
      const rect = entries[0]?.contentRect;
      if (rect && rect.width > 0 && rect.height > 0) {
        setSize({ width: Math.floor(rect.width), height: Math.floor(rect.height) });
      }
    });
    obs.observe(el);
    return () => obs.disconnect();
  }, []);

  // Coordinate conversions: World +Y north points UP on screen
  const w2sX = (x: number) => viewport.offsetX + x * viewport.scale;
  const w2sY = (y: number) => viewport.offsetY - y * viewport.scale;
  const s2w = (sx: number, sy: number): Point2D => ({
    x: Math.round((sx - viewport.offsetX) / viewport.scale),
    y: Math.round((viewport.offsetY - sy) / viewport.scale),
  });

  const zoomToFit = () => {
    if (!model) return;
    const pts = model.site.plot.boundary.outer;
    if (pts.length === 0) return;
    const xs = pts.map((p) => p.x);
    const ys = pts.map((p) => p.y);
    const minX = Math.min(...xs);
    const maxX = Math.max(...xs);
    const minY = Math.min(...ys);
    const maxY = Math.max(...ys);
    const pad = 64;
    const scaleX = (size.width - pad * 2) / Math.max(1000, maxX - minX);
    const scaleY = (size.height - pad * 2) / Math.max(1000, maxY - minY);
    const scale = Math.max(0.005, Math.min(scaleX, scaleY, 0.25));
    const cx = (minX + maxX) / 2;
    const cy = (minY + maxY) / 2;
    setViewport({
      scale,
      offsetX: size.width / 2 - cx * scale,
      offsetY: size.height / 2 + cy * scale,
    });
  };

  const zoomBy = (factor: number) => {
    const newScale = Math.max(0.005, Math.min(0.4, viewport.scale * factor));
    const cx = size.width / 2;
    const cy = size.height / 2;
    const worldCenter = s2w(cx, cy);
    setViewport({
      scale: newScale,
      offsetX: cx - worldCenter.x * newScale,
      offsetY: cy + worldCenter.y * newScale,
    });
  };

  useImperativeHandle(ref, () => ({
    exportPngDataUrl: () => stageRef.current?.toDataURL({ pixelRatio: 2 }) ?? null,
    zoomToFit,
    zoomIn: () => zoomBy(1.22),
    zoomOut: () => zoomBy(0.82),
    commitNumericLength: (mm: number) => {
      if (!draftStart || !draftCurrent || !activeLevelId || mm <= 0) return;
      const dx = draftCurrent.x - draftStart.x;
      const dy = draftCurrent.y - draftStart.y;
      const len = Math.hypot(dx, dy);
      const ux = len > 0 ? dx / len : 1;
      const uy = len > 0 ? dy / len : 0;
      const end: Point2D = {
        x: Math.round(draftStart.x + ux * mm),
        y: Math.round(draftStart.y + uy * mm),
      };
      if (activeTool === "wall") {
        onCommand("create_wall", {
          level_id: activeLevelId,
          start: draftStart,
          end,
          kind: defaultWallKind,
          thickness_mm: defaultWallThicknessMm,
        });
        setDraftStart(end);
        setDraftCurrent(end);
      } else if (activeTool === "dimension") {
        onCommand("add_dimension", { level_id: activeLevelId, start: draftStart, end, offset_mm: 600 });
        setDraftStart(null);
        setDraftCurrent(null);
      }
      setNumericInput("");
    },
  }));

  // Reset in-progress draft when tool changes
  useEffect(() => {
    setDraftStart(null);
    setDraftCurrent(null);
    setMarquee(null);
    setContextMenu(null);
  }, [activeTool, activeLevelId]);

  const palette = useMemo(
    () =>
      editorTheme === "dark"
        ? {
            bg: "#0b0f17",
            gridMinor: "#161f30",
            gridMajor: "#22304a",
            plotFill: "#101725",
            plotStroke: "#64748b",
            setbackFill: "rgba(37, 99, 235, 0.06)",
            wallExt: "#cbd5e1",
            wallInt: "#94a3b8",
            wallStroke: "#0f172a",
            wallSelected: "#3b82f6",
            roomFill: "rgba(59, 130, 246, 0.12)",
            roomText: "#e2e8f0",
            dimColor: "#60a5fa",
            snapColor: "#f59e0b",
          }
        : {
            bg: "#f8fafc",
            gridMinor: "#e2e8f0",
            gridMajor: "#cbd5e1",
            plotFill: "#ffffff",
            plotStroke: "#475569",
            setbackFill: "rgba(37, 99, 235, 0.05)",
            wallExt: "#1e293b",
            wallInt: "#475569",
            wallStroke: "#0f172a",
            wallSelected: "#2563eb",
            roomFill: "rgba(37, 99, 235, 0.09)",
            roomText: "#0f172a",
            dimColor: "#1d4ed8",
            snapColor: "#d97706",
          },
    [editorTheme]
  );

  // Visible world bounding box for viewport culling (keeps 2,000-entity plans at 60 FPS)
  const visibleWorld = useMemo(() => {
    const tl = s2w(0, 0);
    const br = s2w(size.width, size.height);
    return {
      minX: Math.min(tl.x, br.x),
      maxX: Math.max(tl.x, br.x),
      minY: Math.min(tl.y, br.y),
      maxY: Math.max(tl.y, br.y),
    };
  }, [viewport, size]);

  const gridLines = useMemo(() => {
    if (!layers.grid) return { minor: [] as number[][], major: [] as number[][] };
    const step = Math.max(100, snapSettings.gridStepMm);
    const screenStep = step * viewport.scale;
    const effectiveStep = screenStep < 12 ? step * Math.ceil(12 / Math.max(screenStep, 0.1)) : step;
    const majorStep = effectiveStep * 4;

    const minor: number[][] = [];
    const major: number[][] = [];
    const startX = Math.floor(visibleWorld.minX / effectiveStep) * effectiveStep;
    const startY = Math.floor(visibleWorld.minY / effectiveStep) * effectiveStep;

    for (let x = startX; x <= visibleWorld.maxX; x += effectiveStep) {
      const sx = w2sX(x);
      (x % majorStep === 0 ? major : minor).push([sx, 0, sx, size.height]);
    }
    for (let y = startY; y <= visibleWorld.maxY; y += effectiveStep) {
      const sy = w2sY(y);
      (y % majorStep === 0 ? major : minor).push([0, sy, size.width, sy]);
    }
    return { minor, major };
  }, [layers.grid, snapSettings.gridStepMm, viewport, visibleWorld, size]);

  const levelWalls = useMemo(() => {
    if (!model || !activeLevelId) return [] as Wall[];
    return Object.values(model.walls).filter((w) => {
      if (w.level_id !== activeLevelId) return false;
      const ja = model.wall_joints[w.start_joint_id];
      const jb = model.wall_joints[w.end_joint_id];
      return ja && jb && isWallVisible(ja.position, jb.position, w.thickness_mm, visibleWorld);
    });
  }, [model, activeLevelId, visibleWorld]);

  const invalidEntityIds = useMemo(
    () => new Set(validationIssues.filter((i) => i.severity === "error").map((i) => i.entity_id)),
    [validationIssues]
  );

  const findNearestWall = (pt: Point2D, maxDistMm = 400): { wall: Wall; offsetMm: number; point: Point2D } | null => {
    if (!model || !activeLevelId) return null;
    let best: { wall: Wall; offsetMm: number; point: Point2D; dist: number } | null = null;
    for (const wall of Object.values(model.walls)) {
      if (wall.level_id !== activeLevelId) continue;
      const ja = model.wall_joints[wall.start_joint_id];
      const jb = model.wall_joints[wall.end_joint_id];
      if (!ja || !jb) continue;
      const proj = projectPointToSegment(pt, ja.position, jb.position);
      if (proj.dist <= maxDistMm && (!best || proj.dist < best.dist)) {
        const len = distanceMm(ja.position, jb.position);
        best = { wall, offsetMm: Math.round(proj.t * len), point: proj.point, dist: proj.dist };
      }
    }
    return best ? { wall: best.wall, offsetMm: best.offsetMm, point: best.point } : null;
  };

  const handleWheel = (e: Konva.KonvaEventObject<WheelEvent>) => {
    e.evt.preventDefault();
    const stage = stageRef.current;
    if (!stage) return;
    const pointer = stage.getPointerPosition();
    if (!pointer) return;
    const factor = e.evt.deltaY < 0 ? 1.12 : 1 / 1.12;
    const nextScale = Math.max(0.004, Math.min(0.6, viewport.scale * factor));
    const worldBefore = s2w(pointer.x, pointer.y);
    setViewport({
      scale: nextScale,
      offsetX: pointer.x - worldBefore.x * nextScale,
      offsetY: pointer.y + worldBefore.y * nextScale,
    });
  };

  const handleMouseDown = (e: Konva.KonvaEventObject<MouseEvent>) => {
    setContextMenu(null);
    const stage = stageRef.current;
    if (!stage || !model || !activeLevelId) return;
    const pointer = stage.getPointerPosition();
    if (!pointer) return;

    // Right click ignored here (handled by context menu)
    if (e.evt.button === 2) return;

    // Middle-click or Pan tool -> pan
    if (e.evt.button === 1 || activeTool === "pan") {
      setIsPanning(true);
      setPanOrigin({ x: pointer.x, y: pointer.y, ox: viewport.offsetX, oy: viewport.offsetY });
      return;
    }

    const raw = s2w(pointer.x, pointer.y);
    const snap = snapPoint(
      model,
      activeLevelId,
      raw,
      { ...snapSettings, orthoLock: snapSettings.orthoLock || e.evt.shiftKey },
      draftStart
    );
    const pt = snap.point;

    if (activeTool === "select") {
      if (e.target === stage) {
        setMarquee({ start: raw, end: raw });
        if (!e.evt.shiftKey) setSelectedIds([]);
      }
      return;
    }

    if (activeTool === "wall") {
      if (!draftStart) {
        setDraftStart(pt);
        setDraftCurrent(pt);
      } else if (pt.x !== draftStart.x || pt.y !== draftStart.y) {
        onCommand("create_wall", {
          level_id: activeLevelId,
          start: draftStart,
          end: pt,
          kind: defaultWallKind,
          thickness_mm: defaultWallThicknessMm,
        });
        // Chain walls continuously like AutoCAD/Revit
        setDraftStart(pt);
        setDraftCurrent(pt);
      }
      return;
    }

    if (activeTool === "rect") {
      if (!draftStart) {
        setDraftStart(pt);
        setDraftCurrent(pt);
      } else if (pt.x !== draftStart.x && pt.y !== draftStart.y) {
        onCommand("create_wall_rectangle", {
          level_id: activeLevelId,
          start: draftStart,
          end: pt,
          kind: defaultWallKind,
          thickness_mm: defaultWallThicknessMm,
        });
        setDraftStart(null);
        setDraftCurrent(null);
      }
      return;
    }

    if (activeTool === "dimension" || activeTool === "measure") {
      if (!draftStart) {
        setDraftStart(pt);
        setDraftCurrent(pt);
      } else {
        if (activeTool === "dimension" && (pt.x !== draftStart.x || pt.y !== draftStart.y)) {
          onCommand("add_dimension", {
            level_id: activeLevelId,
            start: draftStart,
            end: pt,
            offset_mm: 600,
          });
        }
        setDraftStart(null);
        setDraftCurrent(null);
      }
      return;
    }

    if (activeTool === "room") {
      onCommand("create_room", {
        level_id: activeLevelId,
        name: `Room ${Object.keys(model.rooms).length + 1}`,
        function: "living",
        boundary_mode: "walls",
        anchor: raw,
      });
      return;
    }

    if (activeTool === "door" || activeTool === "window") {
      const hit = findNearestWall(raw);
      if (hit) {
        onCommand(activeTool === "door" ? "add_door" : "add_window", {
          wall_id: hit.wall.id,
          center_offset_mm: hit.offsetMm,
          width_mm: activeTool === "door" ? 900 : 1200,
        });
      }
      return;
    }

    if (activeTool === "furniture") {
      const entry = FURNITURE_CATALOG.find((c) => c.key === activeFurnitureKey) ?? FURNITURE_CATALOG[0]!;
      onCommand("add_furniture", {
        level_id: activeLevelId,
        catalog_key: entry.key,
        position: pt,
        rotation_deg: 0,
        size: entry.defaultSize,
      });
      return;
    }

    if (activeTool === "split") {
      const hit = findNearestWall(raw);
      if (hit) {
        onCommand("split_wall", { wall_id: hit.wall.id, at: hit.point });
      }
    }
  };

  const handleMouseMove = (e: Konva.KonvaEventObject<MouseEvent>) => {
    const stage = stageRef.current;
    if (!stage || !model || !activeLevelId) return;
    const pointer = stage.getPointerPosition();
    if (!pointer) return;

    if (isPanning && panOrigin) {
      setViewport({
        scale: viewport.scale,
        offsetX: panOrigin.ox + (pointer.x - panOrigin.x),
        offsetY: panOrigin.oy + (pointer.y - panOrigin.y),
      });
      return;
    }

    const raw = s2w(pointer.x, pointer.y);
    const snap = snapPoint(
      model,
      activeLevelId,
      raw,
      { ...snapSettings, orthoLock: snapSettings.orthoLock || e.evt.shiftKey },
      draftStart
    );
    setCursor(snap.point, snap);

    if (draftStart) {
      setDraftCurrent(snap.point);
    }
    if (marquee) {
      setMarquee({ start: marquee.start, end: raw });
    }
  };

  const handleMouseUp = () => {
    if (isPanning) {
      setIsPanning(false);
      setPanOrigin(null);
    }
    if (marquee && model && activeLevelId) {
      if (distanceMm(marquee.start, marquee.end) > 50) {
        const ids = selectWallsInBox(model, activeLevelId, marquee.start, marquee.end);
        setSelectedIds(ids);
      }
      setMarquee(null);
    }
  };

  const openEntityContextMenu = (
    e: Konva.KonvaEventObject<PointerEvent>,
    entityId: string,
    entityKind: ContextMenuState["entityKind"]
  ) => {
    e.evt.preventDefault();
    setSelectedIds([entityId]);
    setContextMenu({
      screenX: e.evt.offsetX,
      screenY: e.evt.offsetY,
      entityId,
      entityKind,
    });
  };

  if (!model || !activeLevelId) {
    return <div ref={containerRef} className="h-full w-full bg-slate-950" />;
  }

  const plotPts = model.site.plot.boundary.outer.flatMap((p) => [w2sX(p.x), w2sY(p.y)]);
  const buildablePts = (derived?.plot.buildable_outer_ring ?? []).flatMap((p) => [
    w2sX(p[0] ?? 0),
    w2sY(p[1] ?? 0),
  ]);

  // Selected walls' endpoint joints become draggable handles
  const selectedJointIds = new Set<string>();
  for (const id of selectedIds) {
    const w = model.walls[id];
    if (w) {
      selectedJointIds.add(w.start_joint_id);
      selectedJointIds.add(w.end_joint_id);
    }
  }

  const resolveDragItem = (e: React.DragEvent<HTMLDivElement>): HomeBuilderCatalogItem | null => {
    if (activeDragItem) return activeDragItem;
    const itemId = e.dataTransfer.getData("application/x-archon-item");
    if (!itemId) return null;
    return HOME_BUILDER_CATALOG.find((i) => i.id === itemId) ?? null;
  };

  const handleDragOver = (e: React.DragEvent<HTMLDivElement>) => {
    if (!model || !activeLevelId) return;
    const item = resolveDragItem(e);
    if (!item) return;
    e.preventDefault();
    e.dataTransfer.dropEffect = "copy";
    const rect = containerRef.current?.getBoundingClientRect();
    if (!rect) return;
    const worldPt = s2w(e.clientX - rect.left, e.clientY - rect.top);
    const resolved = resolveCatalogDrop(
      model,
      activeLevelId,
      item,
      worldPt,
      Math.max(100, snapSettings.gridStepMm)
    );
    setDropPreview({ item, resolved });
  };

  const handleDragLeave = (e: React.DragEvent<HTMLDivElement>) => {
    if (e.currentTarget.contains(e.relatedTarget as Node | null)) return;
    setDropPreview(null);
  };

  const handleDrop = (e: React.DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    if (!model || !activeLevelId) {
      setDropPreview(null);
      return;
    }
    const item = resolveDragItem(e);
    if (!item) {
      setDropPreview(null);
      return;
    }
    const rect = containerRef.current?.getBoundingClientRect();
    if (!rect) {
      setDropPreview(null);
      return;
    }
    const worldPt = s2w(e.clientX - rect.left, e.clientY - rect.top);
    const resolved = resolveCatalogDrop(
      model,
      activeLevelId,
      item,
      worldPt,
      Math.max(100, snapSettings.gridStepMm)
    );
    setDropPreview(null);
    setActiveDragItem(null);

    if (!resolved.valid) {
      setSaveStatus("error", resolved.reason ?? "Could not place item here.");
      return;
    }
    if (resolved.activateWallTool) {
      setDefaultWallKind(
        resolved.activateWallTool.kind === "exterior" ? "exterior" : "interior"
      );
      setDefaultWallThicknessMm(resolved.activateWallTool.thicknessMm);
      setActiveTool("wall");
      recordRecentItem(item.id);
      return;
    }
    if (resolved.command) {
      onCommand(resolved.command.type, resolved.command.payload);
      recordRecentItem(item.id);
      setActiveTool("select");
    }
  };

  return (
    <div
      ref={containerRef}
      className="relative h-full w-full overflow-hidden select-none"
      style={{ backgroundColor: palette.bg }}
      onContextMenu={(e) => e.preventDefault()}
      onDragOver={handleDragOver}
      onDragLeave={handleDragLeave}
      onDrop={handleDrop}
    >
      <Stage
        ref={stageRef}
        width={size.width}
        height={size.height}
        onWheel={handleWheel}
        onMouseDown={handleMouseDown}
        onMouseMove={handleMouseMove}
        onMouseUp={handleMouseUp}
        onDblClick={() => {
          setDraftStart(null);
          setDraftCurrent(null);
        }}
      >
        {/* Layer 1: Grid */}
        <Layer listening={false}>
          {gridLines.minor.map((pts, i) => (
            <Line key={`gm-${i}`} points={pts} stroke={palette.gridMinor} strokeWidth={1} />
          ))}
          {gridLines.major.map((pts, i) => (
            <Line key={`gM-${i}`} points={pts} stroke={palette.gridMajor} strokeWidth={1} />
          ))}
        </Layer>

        {/* Layer 2: Plot & Buildable Setback Envelope */}
        {layers.plot && (
          <Layer listening={false}>
            <Line
              points={plotPts}
              closed
              fill={palette.plotFill}
              stroke={palette.plotStroke}
              strokeWidth={1.5}
              dash={[8, 5]}
            />
            {buildablePts.length >= 6 && (
              <Line
                points={buildablePts}
                closed
                fill={palette.setbackFill}
                stroke="#3b82f6"
                strokeWidth={1}
                dash={[4, 4]}
                opacity={0.7}
              />
            )}
          </Layer>
        )}

        {/* Layer 3: Rooms & Derived Areas */}
        {layers.rooms && (
          <Layer>
            {Object.values(model.rooms)
              .filter((r) => r.level_id === activeLevelId)
              .map((room) => {
                const dRoom = derived?.rooms[room.id];
                const ring = dRoom?.net_outer_ring ?? [];
                if (ring.length < 3) return null;
                const flat = ring.flatMap((p) => [w2sX(p[0] ?? 0), w2sY(p[1] ?? 0)]);
                const cx = ring.reduce((acc, p) => acc + (p[0] ?? 0), 0) / ring.length;
                const cy = ring.reduce((acc, p) => acc + (p[1] ?? 0), 0) / ring.length;
                const isSelected = selectedIds.includes(room.id);
                return (
                  <Group
                    key={room.id}
                    onClick={() => {
                      if (activeTool === "erase") {
                        onCommand("delete_room", { room_id: room.id });
                      } else if (activeTool === "select") {
                        setSelectedIds([room.id]);
                      }
                    }}
                    onContextMenu={(e) => openEntityContextMenu(e, room.id, "room")}
                  >
                    <Line
                      points={flat}
                      closed
                      fill={palette.roomFill}
                      stroke={isSelected ? palette.wallSelected : "transparent"}
                      strokeWidth={2}
                    />
                    <Text
                      x={w2sX(cx) - 60}
                      y={w2sY(cy) - 16}
                      width={120}
                      align="center"
                      text={room.name}
                      fontSize={12}
                      fontStyle="bold"
                      fill={palette.roomText}
                    />
                    <Text
                      x={w2sX(cx) - 60}
                      y={w2sY(cy) + 2}
                      width={120}
                      align="center"
                      text={`${dRoom?.area_m2.toFixed(2) ?? "—"} m²`}
                      fontSize={11}
                      fontFamily="JetBrains Mono, monospace"
                      fill={palette.dimColor}
                    />
                  </Group>
                );
              })}
          </Layer>
        )}

        {/* Layer 4: Walls & Openings */}
        {layers.walls && (
          <Layer>
            {levelWalls.map((wall) => {
              const ja = model.wall_joints[wall.start_joint_id];
              const jb = model.wall_joints[wall.end_joint_id];
              if (!ja || !jb) return null;
              const quad = wallQuadPoints(ja.position, jb.position, wall.thickness_mm);
              const pts = quad.flatMap((p) => [w2sX(p.x), w2sY(p.y)]);
              const isSelected = selectedIds.includes(wall.id);
              const isInvalid = layers.validation && invalidEntityIds.has(wall.id);
              return (
                <Line
                  key={wall.id}
                  points={pts}
                  closed
                  fill={
                    isInvalid
                      ? "#ef4444"
                      : isSelected
                        ? palette.wallSelected
                        : wall.kind === "exterior"
                          ? palette.wallExt
                          : palette.wallInt
                  }
                  stroke={isSelected ? "#93c5fd" : palette.wallStroke}
                  strokeWidth={isSelected ? 2 : 1}
                  onClick={(e) => {
                    if (activeTool === "erase") {
                      onCommand("delete_wall", { wall_id: wall.id, cascade_openings: true });
                    } else if (activeTool === "select") {
                      setSelectedIds(
                        e.evt.shiftKey ? Array.from(new Set([...selectedIds, wall.id])) : [wall.id]
                      );
                    }
                  }}
                  onContextMenu={(e) => openEntityContextMenu(e, wall.id, "wall")}
                />
              );
            })}

            {/* Openings (Doors & Windows) */}
            {layers.openings &&
              Object.values(model.doors).map((door) => {
                const wall = model.walls[door.wall_id];
                if (!wall || wall.level_id !== activeLevelId) return null;
                const ja = model.wall_joints[wall.start_joint_id];
                const jb = model.wall_joints[wall.end_joint_id];
                if (!ja || !jb) return null;
                const len = distanceMm(ja.position, jb.position) || 1;
                const ux = (jb.position.x - ja.position.x) / len;
                const uy = (jb.position.y - ja.position.y) / len;
                const sOff = door.center_offset_mm - door.width_mm / 2;
                const eOff = door.center_offset_mm + door.width_mm / 2;
                const p1 = { x: ja.position.x + ux * sOff, y: ja.position.y + uy * sOff };
                const p2 = { x: ja.position.x + ux * eOff, y: ja.position.y + uy * eOff };
                const quad = wallQuadPoints(p1, p2, wall.thickness_mm + 20);
                const angleDeg = (Math.atan2(-uy, ux) * 180) / Math.PI;
                const isSelected = selectedIds.includes(door.id);
                return (
                  <Group
                    key={door.id}
                    onClick={() => {
                      if (activeTool === "erase") {
                        onCommand("delete_door", { door_id: door.id });
                      } else if (activeTool === "select") {
                        setSelectedIds([door.id]);
                      }
                    }}
                    onContextMenu={(e) => openEntityContextMenu(e, door.id, "door")}
                  >
                    <Line
                      points={quad.flatMap((p) => [w2sX(p.x), w2sY(p.y)])}
                      closed
                      fill={palette.bg}
                      stroke={isSelected ? "#3b82f6" : "#f59e0b"}
                      strokeWidth={1.5}
                    />
                    <Arc
                      x={w2sX(p1.x)}
                      y={w2sY(p1.y)}
                      innerRadius={0}
                      outerRadius={door.width_mm * viewport.scale}
                      angle={90}
                      rotation={angleDeg - 90}
                      stroke={isSelected ? "#60a5fa" : "#f59e0b"}
                      strokeWidth={1}
                      dash={[4, 3]}
                    />
                  </Group>
                );
              })}

            {layers.openings &&
              Object.values(model.windows).map((win) => {
                const wall = model.walls[win.wall_id];
                if (!wall || wall.level_id !== activeLevelId) return null;
                const ja = model.wall_joints[wall.start_joint_id];
                const jb = model.wall_joints[wall.end_joint_id];
                if (!ja || !jb) return null;
                const len = distanceMm(ja.position, jb.position) || 1;
                const ux = (jb.position.x - ja.position.x) / len;
                const uy = (jb.position.y - ja.position.y) / len;
                const sOff = win.center_offset_mm - win.width_mm / 2;
                const eOff = win.center_offset_mm + win.width_mm / 2;
                const p1 = { x: ja.position.x + ux * sOff, y: ja.position.y + uy * sOff };
                const p2 = { x: ja.position.x + ux * eOff, y: ja.position.y + uy * eOff };
                const quad = wallQuadPoints(p1, p2, wall.thickness_mm + 16);
                const isSelected = selectedIds.includes(win.id);
                return (
                  <Group
                    key={win.id}
                    onClick={() => {
                      if (activeTool === "erase") {
                        onCommand("delete_window", { window_id: win.id });
                      } else if (activeTool === "select") {
                        setSelectedIds([win.id]);
                      }
                    }}
                    onContextMenu={(e) => openEntityContextMenu(e, win.id, "window")}
                  >
                    <Line
                      points={quad.flatMap((p) => [w2sX(p.x), w2sY(p.y)])}
                      closed
                      fill="#0ea5e9"
                      opacity={0.35}
                      stroke={isSelected ? "#3b82f6" : "#38bdf8"}
                      strokeWidth={2}
                    />
                    <Line
                      points={[w2sX(p1.x), w2sY(p1.y), w2sX(p2.x), w2sY(p2.y)]}
                      stroke="#38bdf8"
                      strokeWidth={2}
                    />
                  </Group>
                );
              })}
            {/* Furniture 2D footprints synced with 3D */}
            {Object.values(model.furniture)
              .filter((f) => f.level_id === activeLevelId)
              .map((item) => {
                const isSelected = selectedIds.includes(item.id);
                const wPx = item.size.width_mm * viewport.scale;
                const dPx = item.size.depth_mm * viewport.scale;
                return (
                  <Group
                    key={item.id}
                    x={w2sX(item.position.x)}
                    y={w2sY(item.position.y)}
                    rotation={-item.rotation_deg}
                    onClick={() => {
                      if (activeTool === "erase") {
                        onCommand("delete_furniture", { furniture_id: item.id });
                      } else if (activeTool === "select") {
                        setSelectedIds([item.id]);
                      }
                    }}
                    onContextMenu={(e) => openEntityContextMenu(e, item.id, "furniture")}
                  >
                    <Rect
                      x={-wPx / 2}
                      y={-dPx / 2}
                      width={wPx}
                      height={dPx}
                      fill={isSelected ? "rgba(59,130,246,0.35)" : "rgba(148,163,184,0.22)"}
                      stroke={isSelected ? "#3b82f6" : "#94a3b8"}
                      strokeWidth={isSelected ? 2 : 1}
                      cornerRadius={2}
                    />
                    <Text
                      x={-wPx / 2}
                      y={-6}
                      width={wPx}
                      align="center"
                      text={item.catalog_key.replace(/_/g, " ")}
                      fontSize={9}
                      fill={palette.roomText}
                    />
                  </Group>
                );
              })}
          </Layer>
        )}

        {/* Layer 5: Persistent Dimensions */}
        {layers.dimensions && (
          <Layer>
            {Object.values(model.dimensions)
              .filter((d) => d.level_id === activeLevelId)
              .map((dim) => {
                const ep = resolveDimensionEndpoints(model, dim);
                if (!ep) return null;
                const len = distanceMm(ep.start, ep.end);
                const mx = (ep.start.x + ep.end.x) / 2;
                const my = (ep.start.y + ep.end.y) / 2;
                const isSelected = selectedIds.includes(dim.id);
                return (
                  <Group
                    key={dim.id}
                    onClick={() => {
                      if (activeTool === "erase") {
                        onCommand("delete_dimension", { dimension_id: dim.id });
                      } else if (activeTool === "select") {
                        setSelectedIds([dim.id]);
                      }
                    }}
                  >
                    <Line
                      points={[w2sX(ep.start.x), w2sY(ep.start.y), w2sX(ep.end.x), w2sY(ep.end.y)]}
                      stroke={isSelected ? "#f59e0b" : palette.dimColor}
                      strokeWidth={1.5}
                    />
                    <Text
                      x={w2sX(mx) - 45}
                      y={w2sY(my) - 18}
                      width={90}
                      align="center"
                      text={formatFriendlyLength(len, displayUnit)}
                      fontSize={11}
                      fontFamily="JetBrains Mono, monospace"
                      fill={palette.dimColor}
                    />
                  </Group>
                );
              })}
          </Layer>
        )}

        {/* Layer 6: Interactive Tool Preview, Snap Indicator, Marquee & Draggable Joint Handles */}
        <Layer>
          {draftStart && draftCurrent && (
            <>
              {activeTool === "rect" ? (
                <Rect
                  x={Math.min(w2sX(draftStart.x), w2sX(draftCurrent.x))}
                  y={Math.min(w2sY(draftStart.y), w2sY(draftCurrent.y))}
                  width={Math.abs(w2sX(draftCurrent.x) - w2sX(draftStart.x))}
                  height={Math.abs(w2sY(draftCurrent.y) - w2sY(draftStart.y))}
                  stroke="#3b82f6"
                  strokeWidth={2}
                  fill="rgba(59,130,246,0.12)"
                  dash={[6, 4]}
                />
              ) : (
                <Line
                  points={[
                    w2sX(draftStart.x),
                    w2sY(draftStart.y),
                    w2sX(draftCurrent.x),
                    w2sY(draftCurrent.y),
                  ]}
                  stroke={activeTool === "measure" ? "#10b981" : "#3b82f6"}
                  strokeWidth={2}
                  dash={[6, 4]}
                />
              )}
              <Text
                x={(w2sX(draftStart.x) + w2sX(draftCurrent.x)) / 2 - 55}
                y={(w2sY(draftStart.y) + w2sY(draftCurrent.y)) / 2 - 22}
                width={110}
                align="center"
                text={
                  activeTool === "rect"
                    ? `${formatFriendlyLength(Math.abs(draftCurrent.x - draftStart.x), displayUnit)} × ${formatFriendlyLength(Math.abs(draftCurrent.y - draftStart.y), displayUnit)}`
                    : formatFriendlyLength(distanceMm(draftStart, draftCurrent), displayUnit)
                }
                fontSize={12}
                fontStyle="bold"
                fontFamily="JetBrains Mono, monospace"
                fill="#f8fafc"
              />
            </>
          )}

          {marquee && (
            <Rect
              x={Math.min(w2sX(marquee.start.x), w2sX(marquee.end.x))}
              y={Math.min(w2sY(marquee.start.y), w2sY(marquee.end.y))}
              width={Math.abs(w2sX(marquee.end.x) - w2sX(marquee.start.x))}
              height={Math.abs(w2sY(marquee.end.y) - w2sY(marquee.start.y))}
              fill={marquee.end.x < marquee.start.x ? "rgba(16,185,129,0.12)" : "rgba(59,130,246,0.12)"}
              stroke={marquee.end.x < marquee.start.x ? "#10b981" : "#3b82f6"}
              strokeWidth={1}
              dash={marquee.end.x < marquee.start.x ? [4, 4] : undefined}
            />
          )}

          {/* Live Drag-and-Drop Ghost Preview */}
          {dropPreview && (
            <Group listening={false}>
              {dropPreview.resolved.previewBox ? (
                <>
                  <Rect
                    x={w2sX(dropPreview.resolved.previewBox.x)}
                    y={w2sY(
                      dropPreview.resolved.previewBox.y +
                        dropPreview.resolved.previewBox.depthMm
                    )}
                    width={dropPreview.resolved.previewBox.widthMm * viewport.scale}
                    height={dropPreview.resolved.previewBox.depthMm * viewport.scale}
                    fill={
                      dropPreview.resolved.valid
                        ? `${dropPreview.item.accentColor}30`
                        : "rgba(239,68,68,0.18)"
                    }
                    stroke={
                      dropPreview.resolved.valid ? dropPreview.item.accentColor : "#ef4444"
                    }
                    strokeWidth={2.5}
                    dash={[8, 4]}
                    cornerRadius={4}
                  />
                  <Text
                    x={w2sX(dropPreview.resolved.previewBox.x)}
                    y={
                      w2sY(
                        dropPreview.resolved.previewBox.y +
                          dropPreview.resolved.previewBox.depthMm / 2
                      ) - 14
                    }
                    width={Math.max(110, dropPreview.resolved.previewBox.widthMm * viewport.scale)}
                    align="center"
                    text={`${dropPreview.item.label}\n${formatFriendlyDimensions(
                      dropPreview.resolved.previewBox.widthMm,
                      dropPreview.resolved.previewBox.depthMm,
                      displayUnit
                    )}`}
                    fontSize={12}
                    fontStyle="bold"
                    fill={dropPreview.resolved.valid ? palette.roomText : "#ef4444"}
                  />
                </>
              ) : (
                <Circle
                  x={w2sX(dropPreview.resolved.snappedPoint.x)}
                  y={w2sY(dropPreview.resolved.snappedPoint.y)}
                  radius={14}
                  fill={
                    dropPreview.resolved.valid
                      ? "rgba(16,185,129,0.28)"
                      : "rgba(239,68,68,0.25)"
                  }
                  stroke={dropPreview.resolved.valid ? "#10b981" : "#ef4444"}
                  strokeWidth={2.5}
                />
              )}
            </Group>
          )}

          {/* Snap glyph */}
          {activeSnap && activeSnap.kind !== "none" && (
            <Circle
              x={w2sX(activeSnap.point.x)}
              y={w2sY(activeSnap.point.y)}
              radius={activeSnap.kind === "joint" ? 6 : 4}
              stroke={palette.snapColor}
              strokeWidth={2}
              listening={false}
            />
          )}

          {/* Draggable joint handles for selected walls */}
          {Array.from(selectedJointIds).map((jid) => {
            const j = model.wall_joints[jid];
            if (!j) return null;
            return (
              <Circle
                key={jid}
                x={w2sX(j.position.x)}
                y={w2sY(j.position.y)}
                radius={6}
                fill="#ffffff"
                stroke="#2563eb"
                strokeWidth={2}
                draggable={activeTool === "select"}
                onDragEnd={(e) => {
                  const raw = s2w(e.target.x(), e.target.y());
                  const snapped = snapPoint(model, activeLevelId, raw, {
                    ...snapSettings,
                    snapToEndpoints: false,
                    snapToWalls: false,
                  });
                  onCommand("move_joint", { joint_id: jid, to: snapped.point });
                }}
              />
            );
          })}
        </Layer>
      </Stage>

      {/* Live Drag Validation Hint Banner */}
      {dropPreview && !dropPreview.resolved.valid && dropPreview.resolved.reason && (
        <div className="pointer-events-none absolute left-1/2 top-4 z-20 -translate-x-1/2 rounded-full border border-amber-400/50 bg-amber-950/90 px-4 py-1.5 text-xs font-medium text-amber-200 shadow-lg">
          {dropPreview.resolved.reason}
        </div>
      )}

      {/* Welcoming Empty-Canvas Onboarding Hint (Simple Mode) */}
      {uiMode === "simple" && showEmptyCanvasTip && levelWalls.length === 0 && !dropPreview && (
        <div className="pointer-events-auto absolute bottom-5 left-1/2 z-20 flex w-full max-w-lg -translate-x-1/2 items-center justify-between gap-3 rounded-2xl border border-blue-500/30 bg-white/95 px-4 py-3 text-xs text-slate-800 shadow-xl backdrop-blur dark:bg-slate-900/95 dark:text-slate-100">
          <div>
            <p className="font-semibold text-blue-600 dark:text-blue-400">
              Start building your dream home
            </p>
            <p className="mt-0.5 text-[11px] opacity-80">
              Drag any room (Living Room, Bedroom, Kitchen) from the left panel onto your plot — or
              let AI design your entire floor plan.
            </p>
          </div>
          <div className="flex shrink-0 items-center gap-1.5">
            <button
              type="button"
              onClick={toggleCopilot}
              className="rounded-lg bg-violet-600 px-3 py-1.5 text-[11px] font-semibold text-white hover:bg-violet-500"
            >
              AI Design
            </button>
            <button
              type="button"
              onClick={dismissEmptyCanvasTip}
              className="rounded-lg px-2 py-1.5 text-[11px] opacity-60 hover:opacity-100"
              aria-label="Dismiss tip"
            >
              ✕
            </button>
          </div>
        </div>
      )}

      {/* Right-click context menu */}
      {contextMenu && (
        <div
          style={{ left: contextMenu.screenX, top: contextMenu.screenY }}
          className="absolute z-30 w-44 rounded-md border border-slate-700 bg-slate-900 py-1 text-xs text-slate-100 shadow-xl"
        >
          {contextMenu.entityKind === "wall" && (
            <>
              <button
                type="button"
                className="block w-full px-3 py-1.5 text-left hover:bg-slate-800"
                onClick={() => {
                  const w = model.walls[contextMenu.entityId];
                  if (w) {
                    const ja = model.wall_joints[w.start_joint_id];
                    const jb = model.wall_joints[w.end_joint_id];
                    if (ja && jb) {
                      onCommand("split_wall", {
                        wall_id: w.id,
                        at: {
                          x: Math.round((ja.position.x + jb.position.x) / 2),
                          y: Math.round((ja.position.y + jb.position.y) / 2),
                        },
                      });
                    }
                  }
                  setContextMenu(null);
                }}
              >
                Split wall at midpoint
              </button>
              <button
                type="button"
                className="block w-full px-3 py-1.5 text-left hover:bg-slate-800"
                onClick={() => {
                  const w = model.walls[contextMenu.entityId];
                  if (w) {
                    const ja = model.wall_joints[w.start_joint_id];
                    const jb = model.wall_joints[w.end_joint_id];
                    if (ja && jb) {
                      onCommand("add_door", {
                        wall_id: w.id,
                        center_offset_mm: Math.round(distanceMm(ja.position, jb.position) / 2),
                        width_mm: 900,
                      });
                    }
                  }
                  setContextMenu(null);
                }}
              >
                Insert door at center
              </button>
            </>
          )}
          <button
            type="button"
            className="block w-full px-3 py-1.5 text-left text-red-400 hover:bg-slate-800"
            onClick={() => {
              const map: Record<ContextMenuState["entityKind"], [DesignCommandType, string]> = {
                wall: ["delete_wall", "wall_id"],
                door: ["delete_door", "door_id"],
                window: ["delete_window", "window_id"],
                room: ["delete_room", "room_id"],
                dimension: ["delete_dimension", "dimension_id"],
                furniture: ["delete_furniture", "furniture_id"],
              };
              const [cmd, key] = map[contextMenu.entityKind];
              onCommand(cmd, { [key]: contextMenu.entityId });
              setSelectedIds([]);
              setContextMenu(null);
            }}
          >
            Delete {contextMenu.entityKind}
          </button>
        </div>
      )}
    </div>
  );
});
