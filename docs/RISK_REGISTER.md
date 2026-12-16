# ARCHON AI — Technical Risk Register

Scale: Likelihood (L) / Impact (I) 1–5. Score = L × I. Reviewed at every phase gate.

| ID | Risk | L | I | Score | Mitigation | Owner | Phase |
|---|---|---|---|---|---|---|---|
| R-01 | Geometry robustness (degenerate junctions, near-coincident points, face extraction failures) undermines editor trust | 4 | 5 | 20 | Integer authored geometry; planar-graph invariants; Hypothesis property tests; fuzzed edit sequences; kernel as sole authority | Geometry | 2 |
| R-02 | AI layouts look plausible but are invalid or poor | 4 | 5 | 20 | CP-SAT generates geometry; validation + repair loop; eval suites with thresholds; human approval | AI | 5 |
| R-03 | Liability from implied compliance/structural claims | 3 | 5 | 15 | Advisory labelling everywhere; output filters; safety evals; legal review of copy | Product/AI | 5–6 |
| R-04 | Cross-tenant data leak | 2 | 5 | 10 | RLS FORCE + composite FKs + isolation suite + org-scoped caches + pentest | Platform | 1 |
| R-05 | 2D/3D performance on large models | 3 | 4 | 12 | Layer caching, spatial index, incremental meshes, instancing, perf budgets in CI | Frontend | 3–4 |
| R-06 | Python/TS geometry divergence (display vs authority) | 3 | 3 | 9 | TS limited to display; shared golden fixtures; parity tests in CI | Geometry/Frontend | 1–4 |
| R-07 | CBM schema churn forcing frequent migrations | 3 | 3 | 9 | Versioning policy; additive minors; migration functions + fixtures per version | Geometry | all |
| R-08 | Collaborative editing conflicts | 3 | 3 | 9 | Linear history + per-model lock + entity-level conflict detection; CRDT only if justified | Backend | 8 |
| R-09 | LLM cost/latency/provider outages | 4 | 3 | 12 | Router with fallbacks, budgets, caching, small models for classification, circuit breakers | AI | 5 |
| R-10 | Regional price data quality/staleness | 4 | 3 | 12 | Versioned price books with source & date; ranges not point estimates; admin tooling | Construction | 7 |
| R-11 | IFC/DXF interoperability fidelity | 3 | 3 | 9 | IfcOpenShell; round-trip fixtures; scoped export subset first | Docs/Export | 8 |
| R-12 | Scope breadth (47 modules) dilutes quality | 5 | 4 | 20 | Strict phase gates; MVP = Phases 1–5; modules beyond MVP prioritised by pilot feedback | Product | all |
| R-13 | Local dev friction on locked-down Windows (WDAC) | 3 | 2 | 6 | `python -m` invocations, pure-Python mypy, Docker/WSL dev containers documented | DevEx | 0–1 |
| R-14 | Prompt injection via uploaded documents | 3 | 4 | 12 | Data/instruction separation, schema-validated extraction, no tool execution from document content | AI/Security | 6 |
