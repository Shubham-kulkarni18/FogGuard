# FogGuard Implementation Plan

**Repository:** `https://github.com/utkarshgupta-05/FogGuard.git`  
**Stable Branch:** `main`  
**Active Development Branch:** `feature/fogguard-mvp`  
**Modeling Baseline Preserved:** Default predictor = `2_hist_segment_adj_persistence`; initial active horizons = `H1`, `H3`, `H6` (`H12` experimental); weather displayed as advisory context only (no retrospective ERA5 in live prediction).

---

## Phase 0 — Repository and project preparation

- [x] **FG-001:** Inspect existing project and Git status.
- [x] **FG-002:** Verify GitHub remote and authentication.
- [x] **FG-003:** Create implementation documentation and logs (`docs/IMPLEMENTATION_LOG.md`, `docs/IMPLEMENTATION_PLAN.md`, `docs/GITHUB_WORKFLOW.md`).
- [ ] **FG-004:** Create and verify `.gitignore`.
- [ ] **FG-005:** Create a safe initial Git commit and push.

## Phase 1 — Backend foundation

- [ ] **FG-006:** Create the Python backend structure.
- [ ] **FG-007:** Set up Python virtual environment and dependencies.
- [ ] **FG-008:** Implement FastAPI application and health endpoint.
- [ ] **FG-009:** Implement dataset loading and caching.
- [ ] **FG-010:** Implement train and journey listing APIs.

## Phase 2 — Prediction engine

- [ ] **FG-011:** Inspect and reuse the validated Task 4 prediction implementation.
- [ ] **FG-012:** Implement the H1 predictor.
- [ ] **FG-013:** Implement the H3 predictor.
- [ ] **FG-014:** Implement the H6 predictor.
- [ ] **FG-015:** Implement historical fallback handling.
- [ ] **FG-016:** Add strict prediction-time leakage checks.
- [ ] **FG-017:** Test predictions against Task 4 reference outputs.

## Phase 3 — Historical replay

- [ ] **FG-018:** Implement historical journey selection.
- [ ] **FG-019:** Implement station-by-station replay.
- [ ] **FG-020:** Implement historical prediction evaluation.
- [ ] **FG-021:** Prevent future actual information from leaking into predictions.

## Phase 4 — Weather advisory

- [ ] **FG-022:** Load saved forecast snapshots.
- [ ] **FG-023:** Match weather data to route locations and relevant times.
- [ ] **FG-024:** Display weather issue time and valid time.
- [ ] **FG-025:** Handle unavailable weather data.
- [ ] **FG-026:** Verify that weather is not used by the v1 delay prediction engine.

## Phase 5 — Frontend

- [ ] **FG-027:** Set up Next.js.
- [ ] **FG-028:** Build the FogGuard home page.
- [ ] **FG-029:** Build train search and selection.
- [ ] **FG-030:** Build train overview.
- [ ] **FG-031:** Build route timeline and map.
- [ ] **FG-032:** Build prediction dashboard.
- [ ] **FG-033:** Build weather advisory panel.
- [ ] **FG-034:** Build connection buffer calculator.
- [ ] **FG-035:** Connect all frontend components to backend APIs.

## Phase 6 — Integration and testing

- [ ] **FG-036:** Test complete historical replay workflow.
- [ ] **FG-037:** Test all prediction horizons.
- [ ] **FG-038:** Test missing data and error handling.
- [ ] **FG-039:** Test frontend responsiveness.
- [ ] **FG-040:** Test for future-data leakage.
- [ ] **FG-041:** Prepare a complete local demonstration.

## Phase 7 — Documentation and release

- [ ] **FG-042:** Complete application architecture documentation.
- [ ] **FG-043:** Complete prediction engine documentation.
- [ ] **FG-044:** Complete demo instructions.
- [ ] **FG-045:** Update the main README.
- [ ] **FG-046:** Run the complete test suite.
- [ ] **FG-047:** Prepare the first MVP release.
