"use client";

import React, { useMemo, useState } from "react";
import {
  Armchair,
  ArrowUpRight,
  Bath,
  Clock,
  DoorOpen,
  Fan,
  Grid2x2,
  Home,
  Lightbulb,
  MousePointer2,
  PanelLeftClose,
  PanelLeftOpen,
  PencilLine,
  Plus,
  Search,
  Sparkles,
  Square,
  Star,
  Trees,
  UtensilsCrossed,
} from "lucide-react";
import type { DesignCommandType } from "@archon/api-client";
import { useStudioStore } from "@/lib/studio-store";
import { formatFriendlyDimensions } from "@/lib/friendly-messages";
import {
  HOME_BUILDER_CATALOG,
  PALETTE_CATEGORIES,
  filterCatalogItems,
  resolveCatalogDrop,
  type HomeBuilderCatalogItem,
  type PaletteCategory,
} from "@/lib/home-builder-catalog";
import { StudioLeftPanel } from "./StudioLeftPanel";

interface HomeBuilderLeftPanelProps {
  onCommand: (type: DesignCommandType, payload: Record<string, unknown>) => void;
}

const CATEGORY_ICONS: Record<PaletteCategory, React.ComponentType<{ className?: string }>> = {
  rooms: Home,
  walls: Square,
  doors: DoorOpen,
  windows: Grid2x2,
  furniture: Armchair,
  kitchen: UtensilsCrossed,
  bathroom: Bath,
  lighting: Lightbulb,
  electrical: Fan,
  decor: Sparkles,
  stairs: ArrowUpRight,
  outdoor: Trees,
};

function ItemThumbnail({ item }: { item: HomeBuilderCatalogItem }): React.ReactElement {
  const Icon = CATEGORY_ICONS[item.category];
  if (item.kind === "room") {
    const ratio = Math.max(0.55, Math.min(1.6, item.widthMm / Math.max(1, item.depthMm)));
    const boxW = ratio >= 1 ? 42 : Math.round(42 * ratio);
    const boxH = ratio >= 1 ? Math.round(32 / ratio) : 32;
    return (
      <div className="flex h-12 w-full items-center justify-center rounded-lg bg-slate-100/80 dark:bg-slate-800/70">
        <div
          className="flex items-center justify-center rounded border-2 shadow-sm"
          style={{
            width: `${boxW}px`,
            height: `${Math.max(20, boxH)}px`,
            borderColor: item.accentColor,
            backgroundColor: `${item.accentColor}20`,
          }}
        >
          <span className="h-1.5 w-3 rounded-full" style={{ backgroundColor: item.accentColor }} />
        </div>
      </div>
    );
  }
  return (
    <div
      className="flex h-12 w-full items-center justify-center rounded-lg"
      style={{ backgroundColor: `${item.accentColor}16` }}
    >
      <Icon className="h-5 w-5" />
    </div>
  );
}

export function HomeBuilderLeftPanel({
  onCommand,
}: HomeBuilderLeftPanelProps): React.ReactElement {
  const uiMode = useStudioStore((s) => s.uiMode);
  const model = useStudioStore((s) => s.model);
  const activeLevelId = useStudioStore((s) => s.activeLevelId);
  const activeTool = useStudioStore((s) => s.activeTool);
  const setActiveTool = useStudioStore((s) => s.setActiveTool);
  const setDefaultWallKind = useStudioStore((s) => s.setDefaultWallKind);
  const setDefaultWallThicknessMm = useStudioStore((s) => s.setDefaultWallThicknessMm);
  const activeCategory = useStudioStore((s) => s.activePaletteCategory);
  const setActiveCategory = useStudioStore((s) => s.setActivePaletteCategory);
  const setActiveDragItem = useStudioStore((s) => s.setActiveDragItem);
  const leftPanelOpen = useStudioStore((s) => s.leftPanelOpen);
  const toggleLeftPanel = useStudioStore((s) => s.toggleLeftPanel);
  const displayUnit = useStudioStore((s) => s.displayUnit);
  const editorTheme = useStudioStore((s) => s.editorTheme);
  const favoriteItemIds = useStudioStore((s) => s.favoriteItemIds);
  const recentItemIds = useStudioStore((s) => s.recentItemIds);
  const toggleFavoriteItem = useStudioStore((s) => s.toggleFavoriteItem);
  const recordRecentItem = useStudioStore((s) => s.recordRecentItem);
  const setSaveStatus = useStudioStore((s) => s.setSaveStatus);

  const [search, setSearch] = useState("");
  const [filterMode, setFilterMode] = useState<"all" | "favorites" | "recent">("all");

  const favoriteSet = useMemo(() => new Set(favoriteItemIds), [favoriteItemIds]);

  const items = useMemo(() => {
    if (filterMode === "recent") {
      const byId = new Map(HOME_BUILDER_CATALOG.map((i) => [i.id, i]));
      return recentItemIds
        .map((id) => byId.get(id))
        .filter((i): i is HomeBuilderCatalogItem => Boolean(i));
    }
    return filterCatalogItems({
      category: activeCategory,
      search,
      favorites: favoriteSet,
      onlyFavorites: filterMode === "favorites",
    });
  }, [activeCategory, search, filterMode, favoriteSet, recentItemIds]);

  if (uiMode === "pro") {
    return <StudioLeftPanel onCommand={onCommand} />;
  }

  const dark = editorTheme === "dark";
  const panelCls = dark
    ? "border-slate-800 bg-slate-900 text-slate-100"
    : "border-slate-200 bg-white text-slate-900";
  const railCls = dark ? "border-slate-800 bg-slate-950" : "border-slate-200 bg-slate-50";
  const subtleCls = dark ? "text-slate-400" : "text-slate-500";
  const cardCls = dark
    ? "border-slate-800 bg-slate-950/70 hover:border-blue-500/60 hover:bg-slate-800/70"
    : "border-slate-200 bg-white hover:border-blue-400 hover:shadow-sm";

  if (!leftPanelOpen) {
    return (
      <div className={`flex w-11 shrink-0 flex-col items-center border-r py-2 ${railCls}`}>
        <button
          type="button"
          onClick={toggleLeftPanel}
          className="rounded-lg p-2 text-slate-500 hover:bg-blue-500/10 hover:text-blue-600"
          title="Open Home Builder Library"
          aria-label="Open Home Builder Library"
        >
          <PanelLeftOpen className="h-4 w-4" />
        </button>
      </div>
    );
  }

  const activeCategoryMeta = PALETTE_CATEGORIES.find((c) => c.id === activeCategory);

  const handleQuickAdd = (item: HomeBuilderCatalogItem) => {
    if (!model || !activeLevelId) return;
    if (item.kind === "wall") {
      setDefaultWallKind(item.wallKind === "exterior" ? "exterior" : "interior");
      setDefaultWallThicknessMm(item.wallThicknessMm ?? 150);
      setActiveTool("wall");
      recordRecentItem(item.id);
      return;
    }
    const pts = model.site.plot.boundary.outer;
    const cx = Math.round(pts.reduce((sum, p) => sum + p.x, 0) / Math.max(1, pts.length));
    const cy = Math.round(pts.reduce((sum, p) => sum + p.y, 0) / Math.max(1, pts.length));
    // Offset slightly if rooms already exist so quick-added rooms don't stack on top of each other
    const existingRooms = Object.values(model.rooms).filter((r) => r.level_id === activeLevelId).length;
    const offset = item.kind === "room" ? existingRooms * 1000 : 0;
    const resolved = resolveCatalogDrop(
      model,
      activeLevelId,
      item,
      { x: cx + offset, y: cy },
      250
    );
    if (!resolved.valid) {
      setSaveStatus("error", resolved.reason ?? "Drag this item onto a wall on the canvas.");
      return;
    }
    if (resolved.command) {
      onCommand(resolved.command.type, resolved.command.payload);
      recordRecentItem(item.id);
      setActiveTool("select");
    }
  };

  return (
    <aside className={`flex w-80 shrink-0 border-r ${panelCls}`}>
      {/* Left Icon Rail */}
      <nav
        aria-label="Home builder categories"
        className={`flex w-16 shrink-0 flex-col items-center gap-1 overflow-y-auto border-r py-2 ${railCls}`}
      >
        <button
          type="button"
          onClick={() => setActiveTool("select")}
          className={`flex w-12 flex-col items-center gap-0.5 rounded-lg py-1.5 text-[10px] font-medium transition-colors ${
            activeTool === "select"
              ? "bg-blue-600 text-white shadow-sm"
              : dark
                ? "text-slate-400 hover:bg-slate-800 hover:text-slate-100"
                : "text-slate-600 hover:bg-slate-200/70 hover:text-slate-900"
          }`}
          title="Select & Move (V)"
        >
          <MousePointer2 className="h-4 w-4" />
          <span>Select</span>
        </button>

        <button
          type="button"
          onClick={() => setActiveTool("wall")}
          className={`flex w-12 flex-col items-center gap-0.5 rounded-lg py-1.5 text-[10px] font-medium transition-colors ${
            activeTool === "wall"
              ? "bg-blue-600 text-white shadow-sm"
              : dark
                ? "text-slate-400 hover:bg-slate-800 hover:text-slate-100"
                : "text-slate-600 hover:bg-slate-200/70 hover:text-slate-900"
          }`}
          title="Draw Wall (W)"
        >
          <PencilLine className="h-4 w-4" />
          <span>Draw</span>
        </button>

        <div className="my-1 h-px w-9 bg-slate-300/60 dark:bg-slate-800" />

        {PALETTE_CATEGORIES.map((cat) => {
          const Icon = CATEGORY_ICONS[cat.id];
          const selected = filterMode === "all" && activeCategory === cat.id;
          return (
            <button
              key={cat.id}
              type="button"
              onClick={() => {
                setFilterMode("all");
                setActiveCategory(cat.id);
              }}
              className={`flex w-12 flex-col items-center gap-0.5 rounded-lg py-1.5 text-[10px] font-medium transition-colors ${
                selected
                  ? "bg-blue-600/15 text-blue-600 ring-1 ring-blue-500/40 dark:text-blue-400"
                  : dark
                    ? "text-slate-400 hover:bg-slate-800 hover:text-slate-100"
                    : "text-slate-600 hover:bg-slate-200/70 hover:text-slate-900"
              }`}
              title={cat.label}
            >
              <Icon className="h-4 w-4" />
              <span className="truncate">{cat.shortLabel}</span>
            </button>
          );
        })}
      </nav>

      {/* Catalog Drawer */}
      <div className="flex min-w-0 flex-1 flex-col overflow-hidden">
        <div className="border-b border-slate-200 px-3 py-2.5 dark:border-slate-800">
          <div className="flex items-center justify-between gap-2">
            <h2 className="text-sm font-semibold tracking-tight">
              {filterMode === "favorites"
                ? "Favorites"
                : filterMode === "recent"
                  ? "Recently Used"
                  : activeCategoryMeta?.label ?? "Library"}
            </h2>
            <button
              type="button"
              onClick={toggleLeftPanel}
              className={`rounded p-1 hover:bg-slate-200/60 dark:hover:bg-slate-800 ${subtleCls}`}
              title="Collapse library"
              aria-label="Collapse library"
            >
              <PanelLeftClose className="h-4 w-4" />
            </button>
          </div>
          {filterMode === "all" && activeCategoryMeta && (
            <p className={`mt-0.5 text-[11px] ${subtleCls}`}>{activeCategoryMeta.description}</p>
          )}

          {/* Search */}
          <div className="relative mt-2.5">
            <Search className={`pointer-events-none absolute left-2.5 top-2 h-3.5 w-3.5 ${subtleCls}`} />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search rooms, sofa, lights..."
              aria-label="Search home builder library"
              className={`w-full rounded-lg border py-1.5 pl-8 pr-2.5 text-xs focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500 ${
                dark
                  ? "border-slate-700 bg-slate-950 text-slate-100 placeholder:text-slate-500"
                  : "border-slate-200 bg-slate-50 text-slate-900 placeholder:text-slate-400"
              }`}
            />
          </div>

          {/* Quick Filter Tabs */}
          <div className="mt-2 flex items-center gap-1">
            {(
              [
                { id: "all", label: "Browse", icon: null },
                { id: "favorites", label: "Saved", icon: Star },
                { id: "recent", label: "Recent", icon: Clock },
              ] as const
            ).map((tab) => {
              const active = filterMode === tab.id;
              return (
                <button
                  key={tab.id}
                  type="button"
                  onClick={() => setFilterMode(tab.id)}
                  className={`flex items-center gap-1 rounded-md px-2 py-1 text-[11px] font-medium ${
                    active
                      ? "bg-blue-600 text-white"
                      : dark
                        ? "bg-slate-800/80 text-slate-300 hover:bg-slate-800"
                        : "bg-slate-100 text-slate-600 hover:bg-slate-200"
                  }`}
                >
                  {tab.icon && <tab.icon className="h-3 w-3" />}
                  {tab.label}
                </button>
              );
            })}
          </div>
        </div>

        {/* Draggable Object Grid */}
        <div className="flex-1 overflow-y-auto p-2.5">
          {items.length === 0 ? (
            <div className={`rounded-xl border border-dashed p-5 text-center text-xs ${subtleCls}`}>
              {filterMode === "recent"
                ? "Items you drag onto your plan will appear here for quick reuse."
                : "No matching items found. Try searching for 'bedroom', 'sofa', or 'fan'."}
            </div>
          ) : (
            <div className="grid grid-cols-2 gap-2">
              {items.map((item) => {
                const isFav = favoriteSet.has(item.id);
                const isWall = item.kind === "wall";
                return (
                  <div
                    key={item.id}
                    draggable={!isWall}
                    onDragStart={(e) => {
                      if (isWall) return;
                      setActiveDragItem(item);
                      e.dataTransfer.setData("application/x-archon-item", item.id);
                      e.dataTransfer.effectAllowed = "copy";
                    }}
                    onDragEnd={() => setActiveDragItem(null)}
                    onClick={() => {
                      if (isWall) handleQuickAdd(item);
                    }}
                    className={`group relative flex flex-col rounded-xl border p-2 transition-all ${
                      isWall ? "cursor-pointer" : "cursor-grab active:cursor-grabbing"
                    } ${cardCls}`}
                    title={
                      isWall
                        ? `Click to draw ${item.label}`
                        : `Drag "${item.label}" onto your floor plan`
                    }
                  >
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        toggleFavoriteItem(item.id);
                      }}
                      className={`absolute right-1.5 top-1.5 rounded p-0.5 transition-opacity ${
                        isFav
                          ? "text-amber-500 opacity-100"
                          : "text-slate-400 opacity-0 hover:text-amber-500 group-hover:opacity-100"
                      }`}
                      aria-label={isFav ? `Remove ${item.label} from saved` : `Save ${item.label}`}
                    >
                      <Star className={`h-3 w-3 ${isFav ? "fill-current" : ""}`} />
                    </button>

                    <ItemThumbnail item={item} />

                    <p className="mt-1.5 truncate text-xs font-semibold">{item.label}</p>
                    <p className={`truncate text-[10px] ${subtleCls}`}>
                      {isWall
                        ? item.subtitle
                        : formatFriendlyDimensions(item.widthMm, item.depthMm, displayUnit)}
                    </p>

                    <div className="mt-1.5 flex items-center justify-between">
                      <span
                        className={`rounded px-1.5 py-0.5 text-[9px] font-medium ${
                          dark ? "bg-slate-800 text-slate-300" : "bg-slate-100 text-slate-600"
                        }`}
                      >
                        {isWall ? "Draw" : item.mount === "ceiling" ? "Ceiling" : item.mount === "wall" ? "On Wall" : "Drag"}
                      </span>
                      {!isWall && (item.kind === "room" || item.mount !== "wall") && (
                        <button
                          type="button"
                          onClick={(e) => {
                            e.stopPropagation();
                            handleQuickAdd(item);
                          }}
                          className="inline-flex items-center gap-0.5 rounded-md bg-blue-600/10 px-1.5 py-0.5 text-[10px] font-semibold text-blue-600 hover:bg-blue-600 hover:text-white dark:text-blue-400"
                          title={`Quickly add ${item.label} to plan`}
                        >
                          <Plus className="h-2.5 w-2.5" />
                          Add
                        </button>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>

        {/* Helpful Drag Tip Footer */}
        <div
          className={`border-t px-3 py-2 text-[11px] ${
            dark ? "border-slate-800 bg-slate-950/80 text-slate-400" : "border-slate-200 bg-slate-50 text-slate-500"
          }`}
        >
          Tip: <span className="font-medium text-blue-600 dark:text-blue-400">Drag &amp; drop</span> any
          card onto the canvas, or click <span className="font-medium">+ Add</span>.
        </div>
      </div>
    </aside>
  );
}
