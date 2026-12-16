# ARCHON AI — UI/UX Specification

> Status: **Design** (Phase 0). Implementation: design system Phase 1, editor Phase 3–4.

## 1. Surfaces
| Surface | Theme | Rendering | Purpose |
|---|---|---|---|
| Marketing site `(marketing)` | Light, clean | Static/ISR | Acquisition, pricing, docs |
| Dashboard `(app)` | Light default, dark optional | RSC + client islands | Orgs, projects, activity, billing |
| Studio `/studio/[projectId]/[modelId]` | **Dark default**, light optional | Client (Canvas/WebGL) | Professional design editor |

## 2. Studio layout

```text
┌──────────────────────────────────────────────────────────────────────────────┐
│ TOP BAR: ◧ Project ▸ Option ▾ │ ↶ ↷ │ ● Saved │  2D │ 3D │ Split │ Export ▾ Share │ Copilot ✦ │
├──────────┬──────────────────────────────────────────────────────┬────────────┤
│ LEFT     │                                                      │ RIGHT      │
│ Tools    │                  CANVAS (2D / 3D / split)            │ Properties │
│ Levels   │                                                      │ Dimensions │
│ Layers   │                                                      │ Materials  │
│ Objects  │                                                      │ Validation │
├──────────┴──────────────────────────────────────────────────────┴────────────┤
│ BOTTOM: Revision timeline · command line / coordinate readout · status       │
└──────────────────────────────────────────────────────────────────────────────┘
          AI Copilot: dockable right drawer / floating, context = selection
```

* All panels resizable and collapsible (`react-resizable-panels`), layout persisted per user.
* Contextual toolbar floats near selection (wall: split, flip, thickness; room: rename, function).
* Status bar shows cursor coordinates (mm/m), snap mode, selection count, validation count.

## 3. Interaction model
* **Tools as state machines** (idle → placing → dragging → committing). Esc cancels, Enter commits, Tab cycles numeric input fields (length/angle), typed values override pointer.
* **Snapping** priority: joint > wall endpoint > wall midpoint > intersection > perpendicular/extension > angle (15°) > grid (configurable 10/50/100/500 mm). Visual snap glyphs.
* **Selection**: click, shift-add, box (left→right = contained, right→left = crossing), select-similar.
* **Dimensions**: live temporary dimensions while drawing; persistent `Dimension` entities; click dimension text to edit → emits move command.
* **Undo/redo** reflect server-side revisions; optimistic updates roll back visibly on rejection with toast + issue link.
* **Validation**: issues listed in right panel, highlighted on canvas, click → zoom to entity.

### Keyboard (defaults, remappable)
`V` select · `W` wall · `R` room · `D` door · `N` window · `M` measure · `T` text/dimension · `Space`+drag pan · wheel zoom · `F` zoom to fit · `1/2/3` 2D/3D/split · `Ctrl+Z / Ctrl+Shift+Z` undo/redo · `Ctrl+S` named version · `Del` delete · `Ctrl+K` command palette · `/` focus copilot.

## 4. Copilot UX
* Context chip shows what the AI "sees": project › level › selection.
* Responses that change the design show a **proposal card**: summary, metric deltas, validation status, "Preview" (ghost overlay in canvas), "Apply", "Discard".
* Long runs show step progress from the job stream; failures show cause + retry.
* Advisory banner on any compliance/structure/cost answer.

## 5. Design system (`packages/ui`)
* **Tokens** (CSS variables, Tailwind theme): color (neutral 0–1000, accent, semantic success/warn/error/info, canvas-specific: grid, wall-fill, selection, snap), typography (Inter for UI, JetBrains Mono for numbers/coordinates; tabular numerals), spacing 4-pt scale, radii, elevation, motion (120/200 ms, reduced-motion respected).
* **Components**: shadcn/ui primitives (Radix) + domain components: `PanelSection`, `PropertyField` (unit-aware numeric input with mm/m parsing), `LevelList`, `LayerToggle`, `IssueList`, `RevisionTimeline`, `ProposalCard`, `JobProgress`.
* Accessibility: all non-canvas UI WCAG 2.2 AA; canvas actions available via command palette and properties panel (keyboard-only editing path).

## 6. Rendering performance budgets
* 2D: ≤ 8 ms per frame for 2,000 entities; static layers cached as bitmaps; only selection/preview layer redraws during drag.
* 3D: incremental mesh rebuild of touched entities only; instancing for furniture; target 60 fps mid-range GPU, 30 fps floor.
