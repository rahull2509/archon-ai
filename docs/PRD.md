# ARCHON AI — Product Requirements Document

> Status: v0.1 (Phase 0). Owner: Product. Scope beyond MVP is directional and re-prioritised each phase.

## 1. Problem
Designing a building today spans disconnected tools: sketches, CAD, separate 3D tools, spreadsheets for costing and email for approvals. Homeowners cannot participate meaningfully; professionals redo work across tools; early cost and feasibility feedback arrives late.

## 2. Vision
Describe a building in natural language on a real plot, get multiple valid layouts, refine them with professional tools in synchronized 2D/3D, see engineering indicators and cost early, and carry the design into documentation and construction — on one canonical model.

Journey: **Empty plot → Site analysis → AI design → 2D plan → 3D building → Engineering review → Cost estimate → Documentation → Construction management.**

## 3. Personas & primary jobs

| Persona | Primary jobs | Success signal |
|---|---|---|
| Homeowner | Explore options for my plot within budget; communicate with my architect | Shares a plan with a professional; understands cost range |
| Architect | Produce and iterate layouts fast; present options; produce drawings | Time-to-first-viable-scheme ↓; exports used in practice |
| Structural/Civil engineer | Review structural grid, spans and member layout; mark up | Review cycle completed in-app (advisory tools only) |
| Interior designer | Furnish, finish, visualise | Furnished 3D views delivered |
| Contractor | Quantities, BOQ, schedule, progress | BOQ export used for tendering |
| Developer / Enterprise | Portfolio of projects, approvals, governance | Multi-project use, SSO, audit |

## 4. MVP scope (end of Phase 5 — "Design Pilot")
1. Accounts, organizations, roles, projects (Phase 1).
2. Plot definition by dimensions or polygon, setbacks, north (Phase 2/3).
3. 2D editor: walls, rooms, doors, windows, dimensions, levels, snapping, undo/redo, autosave (Phase 3).
4. 3D view synchronized with 2D, multi-level, materials, orbit/walk camera (Phase 4).
5. AI: brief → 3+ validated candidate layouts with computed metrics; copilot edits via tools; human approval (Phase 5).
6. Geometry validation and room areas with explicit units (Phase 2).
7. Revision history with named versions (Phase 1–3).

Out of MVP: cost estimation (Phase 7), compliance rule packs (Phase 6), DXF/PDF/IFC (Phase 8), billing (Phase 9).

## 5. Functional requirements (by module — see ROADMAP for phasing)
* **FR-CBM**: one canonical, versioned model; every change undoable; full history. (BUILDING_MODEL.md)
* **FR-EDIT**: wall graph editing with joints; snapping to grid/joints/edges/angles; dimension entry by keyboard; multi-select; copy/mirror/rotate.
* **FR-3D**: parametric meshes from CBM, incremental updates < 100 ms for single-entity edits on 2,000-element models.
* **FR-AI**: requirements extraction, layout generation, copilot edits, review & explanations, design memory; all mutations via typed tools and human approval.
* **FR-ENG**: geometry validation; advisory rule checks with citations to rule source and version; daylight/ventilation indicators.
* **FR-CON**: QTO → BOQ → estimate with regional price books and explicit assumptions; schedules; procurement.
* **FR-COLLAB**: members, comments pinned to entities, approvals, version compare.
* **FR-SAAS**: orgs, RBAC, plans, metering, billing, admin, audit, notifications, API.

## 6. Non-functional requirements
| Area | Target (pilot) |
|---|---|
| Availability | 99.5% monthly (pilot) → 99.9% (GA) |
| API latency | p95 < 300 ms for reads, < 500 ms for commands (excl. AI/long jobs) |
| Editor | 60 fps pan/zoom on 2,000-element level on mid-range laptop |
| AI generation | first candidates < 60 s p90 |
| Security | OWASP ASVS L2, tenant isolation tests in CI, SOC 2 readiness by GA |
| Data | RPO ≤ 5 min, RTO ≤ 1 h |
| Accessibility | WCAG 2.2 AA for non-canvas UI; keyboard-operable editor commands |
| Localization | i18n-ready; metric first; imperial display units later (storage stays mm) |

## 7. Explicit non-claims
ARCHON provides design assistance. It does **not** certify structural safety, legal/building-code compliance, or permit readiness. All engineering and compliance outputs are advisory and labelled as such; professional review is required. (See SECURITY.md §Product safety.)

## 8. Success metrics
Activation (plot + first layout within first session), candidate acceptance rate, weekly active editors, time-to-first-scheme, exports per project, professional-tier conversion, AI cost per accepted design.

## 9. Open questions (need product input)
1. Launch market & first compliance region (assumed: India residential, e.g. a specific state/municipal bylaw set) — affects rule packs, price books, currency.
2. Payment provider (Stripe vs Razorpay vs both).
3. Identity provider (self-hosted auth vs Auth0/Clerk/Cognito).
4. LLM providers allowed for initial launch and data-residency constraints.
