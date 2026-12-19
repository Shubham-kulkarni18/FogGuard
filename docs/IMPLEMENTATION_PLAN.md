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
- [x] **FG-004:** Create and verify `.gitignore`.
- [x] **FG-005:** Create a safe initial Git commit and push.
- [x] **FG-005A:** Complete four-member team collaboration setup (`TEAM_COLLABORATION.md`, `TEAM_MEMBER_SETUP.md`, `TEAM_API_CONTRACTS.md`, `DATA_SETUP.md`, `docs/team-logs/*`, `.github/PULL_REQUEST_TEMPLATE.md`) — *Owner: Member 1 (Integration Lead) on `feature/member-1-backend`*.

## Phase 1 — Backend foundation *(Owner: Member 1 — `feature/member-1-backend`)*

- [x] **FG-006:** Create the Python backend structure. *(Member 1)*
- [x] **FG-007:** Set up Python virtual environment and dependencies. *(Member 1)*
- [x] **FG-008:** Implement FastAPI application and health endpoint. *(Member 1)*
- [x] **FG-009:** Implement dataset loading and caching. *(Member 1)*
- [ ] **FG-010:** Implement train and journey listing APIs. *(Member 1)*

## Phase 2 — Prediction engine *(Owner: Member 2 — `feature/member-2-ml`)*

- [ ] **FG-011:** Inspect and reuse the validated Task 4 prediction implementation. *(Member 2)*
- [ ] **FG-012:** Implement the H1 predictor. *(Member 2)*
- [ ] **FG-013:** Implement the H3 predictor. *(Member 2)*
- [ ] **FG-014:** Implement the H6 predictor. *(Member 2)*
- [ ] **FG-015:** Implement historical fallback handling. *(Member 2)*
- [ ] **FG-016:** Add strict prediction-time leakage checks. *(Member 2)*
- [ ] **FG-017:** Test predictions against Task 4 reference outputs. *(Member 2)*

## Phase 3 — Historical replay *(Owner: Member 3 — `feature/member-3-route-weather`)*

- [ ] **FG-018:** Implement historical journey selection. *(Member 3)*
- [ ] **FG-019:** Implement station-by-station replay. *(Member 3)*
- [ ] **FG-020:** Implement historical prediction evaluation. *(Member 3)*
- [ ] **FG-021:** Prevent future actual information from leaking into predictions. *(Member 3)*

## Phase 4 — Weather advisory *(Owner: Member 3 — `feature/member-3-route-weather`)*

- [ ] **FG-022:** Load saved forecast snapshots. *(Member 3)*
- [ ] **FG-023:** Match weather data to route locations and relevant times. *(Member 3)*
- [ ] **FG-024:** Display weather issue time and valid time. *(Member 3)*
- [ ] **FG-025:** Handle unavailable weather data. *(Member 3)*
- [ ] **FG-026:** Verify that weather is not used by the v1 delay prediction engine. *(Member 3)*

## Phase 5 — Frontend *(Owner: Member 4 — `feature/member-4-frontend`)*

- [ ] **FG-027:** Set up Next.js. *(Member 4)*
- [ ] **FG-028:** Build the FogGuard home page. *(Member 4)*
- [ ] **FG-029:** Build train search and selection. *(Member 4)*
- [ ] **FG-030:** Build train overview. *(Member 4)*
- [ ] **FG-031:** Build route timeline and map. *(Member 4)*
- [ ] **FG-032:** Build prediction dashboard. *(Member 4)*
- [ ] **FG-033:** Build weather advisory panel. *(Member 4)*
- [ ] **FG-034:** Build connection buffer calculator. *(Member 4)*
- [ ] **FG-035:** Connect all frontend components to backend APIs. *(Member 4)*

## Phase 6 — Integration and testing *(Owner: Shared — Coordinated by Integration Lead)*

- [ ] **FG-036:** Test complete historical replay workflow. *(Shared)*
- [ ] **FG-037:** Test all prediction horizons. *(Shared)*
- [ ] **FG-038:** Test missing data and error handling. *(Shared)*
- [ ] **FG-039:** Test frontend responsiveness. *(Shared)*
- [ ] **FG-040:** Test for future-data leakage. *(Shared)*
- [ ] **FG-041:** Prepare a complete local demonstration. *(Shared)*

## Phase 7 — Documentation and release *(Owner: Shared — Coordinated by Integration Lead; AWS only after Phase 6)*

- [ ] **FG-042:** Complete application architecture documentation. *(Shared)*
- [ ] **FG-043:** Complete prediction engine documentation. *(Shared)*
- [ ] **FG-044:** Complete demo instructions. *(Shared)*
- [ ] **FG-045:** Update the main README. *(Shared)*
- [ ] **FG-046:** Run the complete test suite. *(Shared)*
- [ ] **FG-047:** Prepare the first MVP release. *(Shared)*
