# ARCHON AI — Decision Log

Format: ID · date · status · context → options → decision → consequences. Superseded decisions are kept and marked.

---

### D-001 · 2026-12-09 · Accepted — Modular monolith first
**Context:** Greenfield, small team, strongly coupled domain (model, geometry, revisions).
**Options:** (a) microservices from day one; (b) modular monolith + workers; (c) serverless functions.
**Decision:** (b). One FastAPI app with enforced module boundaries, Celery workers for heavy jobs.
**Consequences:** Simple transactions across design/revision/audit/outbox; extraction later along module seams (geometry/optimization workers first) when scaling data justifies it.

### D-002 · 2026-12-09 · Accepted — Monorepo with uv (Python) + pnpm (TypeScript)
**Options:** Nx/Turborepo-only; Bazel/Pants; uv workspace + pnpm workspace.
**Decision:** uv workspace (root `pyproject.toml`) and pnpm workspace (added in Phase 1) side by side; Turborepo may be added for JS task caching if build times warrant.
**Consequences:** Native tooling per ecosystem, single lockfile per ecosystem (`uv.lock` committed). Cross-language contract via generated JSON Schema.

### D-003 · 2026-12-09 · Accepted — CBM authority lives in Python (Pydantic); TS types are generated
**Context:** Backend validates every mutation; frontend needs types and interactive geometry.
**Options:** (a) TS as source of truth; (b) hand-written JSON Schema; (c) Pydantic → JSON Schema → TS/Zod.
**Decision:** (c). `archon_cbm` defines the contract; `schema_export` emits JSON Schema (CI drift check); Phase 1 generates `packages/cbm-ts`.
**Consequences:** One authoritative definition; frontend validation is a convenience, backend is authoritative. Display geometry in TS must pass parity fixtures.

### D-004 · 2026-12-09 · Accepted — Integer millimetres for authored geometry
**Options:** float metres; float mm; integer mm; integer 0.1 mm.
**Decision:** strict integer mm for authored coordinates/lengths; derived geometry float with 0.5 mm tolerance and 0.01 mm rounding at kernel boundary.
**Consequences:** Exact equality, orientation and hashing; safe in JS (< 2⁵³). Arcs/rotations produce derived floats only. Sub-mm authoring not supported (not needed architecturally).

### D-005 · 2026-12-09 · Accepted — Normalized per-entity tables + immutable changesets/snapshots
**Options:** (a) one JSONB document per model; (b) generic `entities(type, jsonb)` table; (c) typed table per entity type + JSONB for bounded extras + append-only changesets + periodic snapshots.
**Decision:** (c).
**Consequences:** DB-enforced FKs, spatial indexes and analytics on design data; every CBM schema change needs a migration (accepted cost, enforced by versioning policy). Snapshots give fast historical reads and immutability.

### D-006 · 2026-12-09 · Accepted — Wall graph with explicit joints (planar graph per level)
**Options:** free-floating wall segments with implicit joins; room-polygon-first model; explicit joint graph.
**Decision:** explicit `WallJoint` nodes; walls are edges; T-junctions represented by splitting the host wall.
**Consequences:** Robust junction editing (move joint moves all walls), deterministic room face extraction; command planners must maintain the "one joint per location" and "no crossings" invariants.

### D-007 · 2026-12-09 · Accepted — Single project coordinate frame in CBM v1
Per-building transforms deferred to v1.x; multi-building sites still supported in one frame. Avoids transform bugs in the first editor.

### D-008 · 2026-12-09 · Accepted — ChangeSets carry full before/after entity states
**Options:** JSON Patch; command log only (re-execute for undo); whole-entity before/after ops.
**Decision:** whole-entity before/after ops.
**Consequences:** exact inversion (undo) without re-running commands; entity-level optimistic concurrency; larger changesets (acceptable; entities are small). Undo creates new revisions (append-only history).

### D-009 · 2026-12-09 · Accepted — Derived data never stored in the CBM
Room boundaries (walls mode), areas, wall solids, meshes and quantities are computed by the kernel and cached by content hash. Prevents divergence between stored and actual geometry.

### D-010 · 2026-12-16 · Accepted — Identity provider (Clerk behind OIDC abstraction)
**Context:** Phase 1 requires production authentication without storing user passwords in ARCHON while preserving enterprise migration flexibility (SSO/SAML, data residency).
**Options:** Auth0 / Clerk / AWS Cognito / self-hosted Keycloak / first-party auth.
**Decision:** Use **Clerk** for initial development and pilot, integrated behind a provider-agnostic OIDC/JWKS authentication abstraction (`AuthProvider` protocol in `apps/api/src/archon_api/core/auth.py`).
**Consequences:** Fast developer velocity with MFA/sessions out of the box; backend verifies standard OIDC JWTs via JWKS and maps external `(provider, subject)` pairs in `identity.user_identities`, allowing zero-schema-break migration to any OIDC provider later.

### D-011 · 2026-12-09 · **Open** — Payment provider (Stripe / Razorpay / both). Needed before Phase 9.

### D-012 · 2026-12-09 · **Open** — Launch jurisdiction for advisory rule packs and price books. Needed before Phase 6/7.

### D-013 · 2026-12-09 · Accepted — 2D renderer: Konva (react-konva)
**Options:** Konva; PixiJS (WebGL); custom Canvas2D; SVG.
**Decision:** Konva for v1 (hit detection, layers, transformers, React bindings). Re-evaluate PixiJS/custom WebGL if benchmark plans exceed the 8 ms/frame budget at 2,000 entities.

### D-014 · 2026-12-09 · Accepted — Layout generation by CP-SAT, not by LLM coordinates
LLM produces the program/constraints; OR-Tools CP-SAT produces geometry on a 100 mm grid; kernel validates. Ensures determinism, reproducibility and validity.

### D-015 · 2026-12-09 · Accepted — Local workaround for Windows Application Control
On the audit machine WDAC blocks mypyc-compiled mypy and `.exe` shims. Local checks use `python -m …` and a pure-Python mypy build; CI uses standard tooling. No policy changes attempted.

### D-016 · 2026-12-16 · Accepted — Fail-closed user-scoped discovery RLS policies
**Context:** `tenancy.organizations`, `tenancy.memberships`, and `tenancy.invitations` enforce `FORCE ROW LEVEL SECURITY` on `app.org_id`, yet authenticated users need `GET /v1/orgs` and `POST /v1/invitations/accept` before an `org_id` is selected.
**Options:** (a) disable RLS on `tenancy.*`; (b) use a `BYPASSRLS` role for discovery; (c) add narrow `FOR SELECT` RLS policies gated on `platform.current_org_id() IS NULL` + verified `platform.current_user_id()` / `app.invitation_token_hash`.
**Decision:** (c) in migration `20261216_0002`.
**Consequences:** Zero `BYPASSRLS` roles; org-scoped transactions (`app.org_id` set) remain strictly isolated to that single tenant; unscoped requests with no `app.user_id` still fail closed (0 rows); write policies continue to require `org_id = platform.current_org_id()`.

### D-017 · 2026-12-17 · Accepted — Headless parametric 3D mesh package (`@archon/engine-3d`) + right-handed mm→m transform
**Context:** Phase 4 requires Three.js / React Three Fiber 3D building visualization synchronized with the 2D Konva editor from the single Canonical Building Model (CBM).
**Options:** (a) construct meshes directly inside R3F components; (b) generate 3D meshes server-side and stream glTF on every click; (c) pure headless TypeScript package `@archon/engine-3d` (depending only on `three` and `@archon/cbm-ts`) with content-addressed incremental `BufferGeometry` caching (`updateScene3DCache`) rendered by a thin R3F `Viewport3D` layer.
**Decision:** (c), using the right-handed coordinate map `(x_mm, y_mm, z_mm) -> (x_mm / 1000, z_mm / 1000, -y_mm / 1000)` (`det = +1`, preserving east/+X, up/+Y, north/-Z) and deterministic multi-part parametric furniture presets rather than fragile external CDN glTF URLs.
**Consequences:** Full Vitest headless verification of wall opening cutouts, slab elevations, all 4 roof kinds (`flat`/`shed`/`gable`/`hip`), staircases, furniture, and incremental mesh reuse (< 100 ms gate); zero GPU memory leaks via explicit disposal; instantaneous 2D/3D/Split selection and edit synchronization.

### D-018 · 2026-12-17 · Accepted — Lazy OR-Tools CP-SAT primary solver with deterministic BSP fallback
**Context:** Google OR-Tools CP-SAT (`ortools>=9.11`) is the primary deterministic layout solver (D-014) on Linux/Docker/CI, but WDAC on restricted Windows workstations blocks unsigned native `ortools` DLLs (`WinError 4551`) at import time.
**Options:** (a) eager module-level `import ortools` (breaks all local imports/tests on WDAC Windows); (b) drop OR-Tools completely; (c) lazy-import `ortools.sat.python.cp_model` inside `solve_layout_boxes` with a pure-Python deterministic 100 mm-grid recursive BSP dissection fallback triggered only on `(ImportError, OSError)`.
**Decision:** (c).
**Consequences:** Linux containers & GitHub Actions execute native OR-Tools CP-SAT; WDAC-restricted Windows workstations run the entire FastAPI server, tool registry, orchestrator, and E1–E5 evaluation suite cleanly with 100% deterministic, zero-overlap, planar-valid CBM floor plans.
