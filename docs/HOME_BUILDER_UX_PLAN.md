# ARCHON AI — Home Builder UX Audit & 7-Milestone Transformation Plan

> Date: 2026-12-29
> Scope: Transform ARCHON AI's engineering-oriented CAD studio into an intuitive, beginner-friendly, AI-powered drag-and-drop Home Builder & Interior Design platform while preserving 100% of the deterministic CBM, geometry kernel, 3D engine, and multi-tenant backend foundations.

---

## 1. Repository & UX Audit

### Existing Architecture Strengths (Reused, Not Rewritten)
| Layer | Reusable Assets | Why Preserved |
|---|---|---|
| **Canonical Building Model** | `packages/cbm` (`archon-cbm` v1), `packages/cbm-ts` | Single source of truth in integer millimeters; `FurnitureItem` already supports `catalog_key`, `elevation_offset_mm`, `rotation_deg`, `size`, `material_id`, and extensible `metadata` (allowing lighting, electrical, kitchen, bath, and decor fixtures with zero breaking migrations). |
| **Deterministic Geometry Kernel** | `packages/geometry` (`archon-geometry`) | Authoritative wall joining, mitred solids, half-edge room extraction, STRtree spatial index, and L4 validation. |
| **Transactional Design Engine** | `apps/api/src/archon_api/modules/design/` | 30+ typed CBM commands, atomic ChangeSets, exact-hash undo/redo, optimistic concurrency (`409`), PostGIS projections, and PostgreSQL FORCE RLS. |
| **3D Visualization Engine** | `packages/engine-3d`, `Viewport3D.tsx` | Incremental mesh cache, PBR materials, solar arc lighting, Orbit & Walkthrough cameras synchronized directly to the CBM. |
| **AI Multi-Agent System** | `packages/ai`, `modules/ai/` | `ARCHON_ORCHESTRATOR`, 10 agents, 19 audited tools, OR-Tools CP-SAT deterministic floor-plan solver, human-approval proposals. |

### 10 UX Friction Points Identified in the Existing CAD Studio
1. **Overloaded Top Toolbar (`StudioToolbar.tsx`)**: 18+ technical controls (`OSnap`, `Ortho`, `Grid 500mm`, `Rev 0`, `Intel`, `BOQ`, `Docs`, `Hist`) shown simultaneously with no beginner/pro separation.
2. **Cryptic Left Tool Palette (`StudioLeftPanel.tsx`)**: Engineering tool abbreviations (`Room Tag [R]`, `Split Wall [S]`, `Rectangle [B]`, `Measure [M]`) instead of visual drag-and-drop libraries of Rooms, Doors, Windows, Furniture, Kitchen, Bath, Lighting, and Electrical objects.
3. **No Drag-and-Drop Creation (`CadCanvas.tsx`)**: Users must manually draft 4 walls click-by-click, switch to a separate `Room Tag` tool, click inside, and pick from a 10-item `<select>` dropdown for furniture.
4. **No Live Ghost Drop Previews**: Zero visual preview showing room dimensions, wall snapping, or door/window alignment before committing a placement.
5. **Technical Right Inspector (`StudioInspector.tsx`)**: Exposes raw entity IDs (`wal_01...`), millimeter coordinates, `Load-bearing` flags, and `Wall Assembly ID`s by default rather than contextual size/color/style controls.
6. **AutoCAD-Style Bottom Status Bar (`StudioBottomBar.tsx`)**: Displays `X/Y` coordinates, `Snap: grid`, and a raw `Len(mm)` CLI input instead of a Floor Switcher, Zoom controls, and plain-language Design Status.
7. **Raw Technical Validation Messages**: Exposes engineering error codes (`OPENING_OUT_OF_BOUNDS`, `WALL_TOO_SHORT`, `UNCLOSED_ROOM`) without plain-English explanation or suggested fix.
8. **Tiny 10-Item Furniture Catalog (`furnitureBuilder.ts`)**: Missing bedroom/living/kitchen/bath variety, decorative objects, lighting fixtures (ceiling/pendant/recessed/lamps), and electrical fixtures (ceiling fans, switchboards, outlets, AC points).
9. **No Room-Level Contextual AI Suggestions**: AI Copilot only runs whole-prompt runs; selecting a living room, bedroom, kitchen, or bathroom does not surface tailored layout, lighting, fan, or electrical recommendations with one-click Apply.
10. **No Guided Home-Builder Onboarding or Floor Plan Templates**: New users drop into an empty plot rectangle with no ready-made home templates or "Design My Entire Home" guided wizard.

---

## 2. Two-Mode Architecture (Backward Compatible)
* **Simple Mode (`uiMode = "simple"`, DEFAULT)**:
  * Clean visual drag-and-drop Home Builder workspace.
  * Feet/Meters friendly dimensions, visual thumbnails, color/material swatches, plain-English tips, collapsible panels, contextual inspector, and one-click AI design actions.
* **Professional Mode (`uiMode = "pro"`, 1-click toggle)**:
  * Restores the complete precision CAD toolbar, layer toggles, raw millimeter coordinates, `Len(mm)` CLI input, structural properties, and engineering drawers (`Intel`, `BOQ`, `Docs`, `Hist`).

---

## 3. Exact Files Created & Modified by Milestone

### Milestone 1 — UX Audit, Studio Redesign, Simple Mode & Drag-and-Drop Architecture
* **New**:
  * `docs/HOME_BUILDER_UX_PLAN.md` (this document)
  * `apps/web/src/lib/friendly-messages.ts` (plain-English validation translator + ft/m/mm formatters)
  * `apps/web/src/lib/home-builder-catalog.ts` (12-category structured catalog: 16 rooms, walls, 8 doors, 8 windows, living/bed/dining/office furniture, kitchen, bath, 11 lights, 10 electrical/fans, decor, stairs, outdoor + drop resolver)
  * `apps/web/src/components/studio/HomeBuilderLeftPanel.tsx` (visual category rail, search, favorites/recent, draggable object cards)
  * `apps/web/src/components/studio/HomeBuilderRightPanel.tsx` (contextual Simple Mode inspector + friendly health panel + Pro fallback)
  * `apps/web/src/lib/__tests__/home-builder.test.ts` (unit tests for Simple/Pro mode, catalog, friendly errors, DnD resolution)
* **Modified**:
  * `apps/web/src/lib/studio-store.ts` (add `uiMode`, `displayUnit: "ft" | "m" | "mm"`, palette category, drag/drop preview state, panel collapse toggles, favorites/recent)
  * `apps/web/src/components/studio/StudioToolbar.tsx` (clean Simple Mode top nav + Simple/Pro toggle + Pro Mode preservation)
  * `apps/web/src/components/studio/StudioBottomBar.tsx` (Simple Mode Floor Selector, Zoom controls, Grid toggle, Design Status + Pro Mode preservation)
  * `apps/web/src/components/studio/CadCanvas.tsx` (HTML5 drag-over/drop pipeline, live snapped ghost preview, friendly empty-canvas onboarding overlay, touch/zoom helpers)
  * `apps/web/src/app/(app)/studio/[projectId]/[modelId]/page.tsx` (wire `HomeBuilderLeftPanel`, `HomeBuilderRightPanel`, collapsible panels, DnD command execution)

### Milestone 2 — Smart Room Builder & Automatic Shared-Wall Connectivity
* Backend: `place_room_template` & `resize_room` atomic commands in `command_planner.py` + `packages/geometry` shared-wall deduplication & room-edge dragging (no duplicate adjoining walls!).
* Frontend: Interactive room edge/corner drag handles, 1-click Duplicate & Rotate room, smart wall drawing with live length & alignment guides.

### Milestone 3 — Visual Door & Window Drag-and-Drop Library
* Live wall-hover alignment preview with swing arc & opening validation; dragging existing doors/windows along their host wall; rich style/sill/frame/glass controls in Simple Inspector.

### Milestone 4 — Complete Interior Furniture Library, 3D Meshes & Collision Detection
* Expand `packages/engine-3d/src/furnitureBuilder.ts` with parametric 3D meshes for all Living, Bedroom, Kitchen, Bathroom, Dining, Office, Decor & Outdoor catalog items; 2D furniture silhouettes on Konva canvas; drag-to-move, rotate handle, room-boundary & furniture collision highlights, material/color customization.

### Milestone 5 — Smart Lighting, Ceiling Fans & Electrical Placement + Contextual Suggestions
* 3D ceiling-mounted lights (with Three.js emissive glow & optional point-light preview), animated/parametric ceiling fans, wall-mounted switches/sockets/AC points; deterministic geometry-backed Contextual Suggestions engine (living room lighting/fan count, bedside switches, TV outlet, kitchen task lighting, bathroom exhaust fan — clearly labeled as advisory recommendations).

### Milestone 6 — AI Room Interior Designer & Natural-Language Editing
* Backend + Frontend `"Design This Room"` one-click interior generator supporting 11 design styles (Modern, Minimalist, Contemporary, Luxury, Scandinavian, Industrial, Traditional Indian, Modern Indian, Japandi, Classic, Bohemian) and 3 budget tiers; natural-language interior editing via typed tool registry with visual preview & approval.

### Milestone 7 — One-Click Whole-Home Designer, Templates, Guided Onboarding & Perf
* Guided beginner onboarding wizard (Blank Canvas / Ready-Made Home Template / "Design My Entire Home" AI Wizard generating 3 side-by-side candidates with rooms + doors + windows + furniture + lights), 2D/3D sync verification tests, tablet/mobile touch refinement, and performance benchmarks.

---

## 4. Acceptance Criteria (Milestone 1)
- Simple Mode is the default when opening Studio; Professional Mode restores every existing CAD control with one click.
- Zero non-functional buttons: every category, search filter, favorite toggle, draggable card, zoom button, floor switcher, and contextual inspector action performs a real operation.
- Dragging any Room, Door, Window, Furniture, Kitchen, Bath, Light, Electrical, Decor, or Stair card over the 2D canvas shows a live snapped preview with dimensions and commits a real typed CBM command on drop.
- All automated TypeScript unit tests, `pnpm run typecheck`, and `pnpm --filter @archon/web build` pass with exit code 0.
