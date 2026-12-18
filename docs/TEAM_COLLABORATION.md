# FogGuard Team Collaboration Guide

**Repository:** `https://github.com/utkarshgupta-05/FogGuard.git`  
**Stable Branch:** `main`  
**Integration Branch:** `feature/fogguard-mvp`  
**Current Project Stage:** Phase 0 (`FG-001`–`FG-005`) and `FG-005A` setup only. MVP implementation (`FG-006+`) has not started yet.

---

## 1. Team Workstreams & Task Ownership

### Member 1 — Backend and Data Foundation (Project Integration Lead)
- **Task Ownership:** `FG-006` to `FG-010`
- **Development Branch:** `feature/member-1-backend`
- **Core Responsibilities:**
  - FastAPI backend structure (`FG-006`)
  - Python virtual environment and backend dependencies (`FG-007`)
  - Backend configuration, FastAPI app setup, and `/health` endpoint (`FG-008`)
  - API routing and Pydantic request/response schemas
  - Railway dataset loading, caching, and data validation (`FG-009`)
  - Train and journey listing APIs (`FG-010`)
  - Backend unit and API validation tests
- **Additional Responsibility — Project Integration Lead:**
  - Coordinate cross-team technical decisions and architecture alignment
  - Review and merge approved Pull Requests into `feature/fogguard-mvp` (and release milestones into `main`)
  - Maintain central project documentation (`docs/IMPLEMENTATION_PLAN.md`, `docs/IMPLEMENTATION_LOG.md`, `docs/GITHUB_WORKFLOW.md`)
  - Coordinate shared integration (`FG-036`–`FG-041`) and release readiness (`FG-042`–`FG-047`)

### Member 2 — AI/ML Prediction Engine
- **Task Ownership:** `FG-011` to `FG-017`
- **Development Branch:** `feature/member-2-ml`
- **Core Responsibilities:**
  - Inspect and reuse the validated Task 4 prediction methodology (`FG-011`), preserving `2_hist_segment_adj_persistence` as the default v1 predictor
  - Implement H1 (`FG-012`), H3 (`FG-013`), and H6 (`FG-014`) prediction horizons
  - Historical fallback handling (`FG-015`) when segment history is sparse or unavailable
  - Feature engineering, historical data validation, and strictly causal feature calculations (`prior.actual_arrival_utc < prediction_issue_time_utc`)
  - Strict prediction-time leakage prevention (`FG-016`)
  - Validation and ML regression tests against Task 4 reference outputs (`FG-017`)
- **Validated Horizon Scope Guardrail:**
  - **H1, H3, and H6** are the validated initial MVP horizons.
  - **H12 remains experimental** and must **not** be treated or marketed as a validated production horizon.
  - Weather features must **not** be fed into the v1 delay regression engine (weather remains advisory context only until peak-winter forecast snapshots prove measurable gain over `2_hist_segment_adj_persistence`).

### Member 3 — Railway Routes, Historical Replay and Weather
- **Task Ownership:** `FG-018` to `FG-026`
- **Development Branch:** `feature/member-3-route-weather`
- **Core Responsibilities:**
  - Railway route resolution, ordered station sequence handling, and segment/route representation (clearly distinguishing station-coordinate/midpoint geometry from physical track polylines)
  - Historical journey selection (`FG-018`) and station-by-station replay (`FG-019`)
  - Historical prediction replay evaluation (`FG-020`) with strict prevention of future actual arrival/departure leakage (`FG-021`)
  - Immutable weather forecast snapshot loading (`FG-022`), route-location/passage-time matching (`FG-023`), explicit forecast `issue_time` and `valid_time` surfacing (`FG-024`), and graceful handling of missing/unavailable weather (`FG-025`)
  - Verification that weather remains advisory-only and is not used by the v1 delay prediction engine (`FG-026`)
  - Route, replay, and weather validation tests

### Member 4 — Frontend and User Experience
- **Task Ownership:** `FG-027` to `FG-035`
- **Development Branch:** `feature/member-4-frontend`
- **Core Responsibilities:**
  - Next.js frontend setup (`FG-027`)
  - FogGuard landing/home page (`FG-028`)
  - Train search and selection interface (`FG-029`)
  - Train overview (`FG-030`) and ordered route timeline/map visualization (`FG-031`)
  - Multi-horizon prediction dashboard (`FG-032`) clearly showing station-wise predictions and historical replay (`DEMO / HISTORICAL REPLAY MODE`)
  - Weather advisory panel (`FG-033`) clearly labeled as advisory context (never claiming live train tracking or weather-driven v1 delay ML)
  - Connection buffer calculator (`FG-034`)
  - Connecting all frontend views cleanly to approved backend APIs (`FG-035`)
  - Responsive UI verification and frontend tests

---

## 2. Shared Responsibilities

### Phase 6 — Integration and Testing (`FG-036` to `FG-041`)
All four members collaborate under Integration Lead coordination:
- Complete historical replay workflow integration (`FG-036`)
- End-to-end verification across H1, H3, and H6 prediction horizons (`FG-037`)
- Missing-data, edge-case, and API error-handling verification (`FG-038`)
- Frontend responsiveness across viewports (`FG-039`)
- End-to-end future-data leakage verification (`FG-040`)
- Local demonstration preparation and bug fixing (`FG-041`)

### Phase 7 — Documentation, Deployment Preparation and Release (`FG-042` to `FG-047`)
All four members contribute to their respective domains under Integration Lead coordination:
- Application architecture documentation (`FG-042`), prediction engine documentation (`FG-043`), demo instructions (`FG-044`), main README (`FG-045`)
- Full integrated test suite execution (`FG-046`)
- Deployment preparation, AWS deployment planning/execution, monitoring, and first MVP release (`FG-047`)

> **Deployment Gate:** AWS deployment and production infrastructure work **must begin ONLY after** local backend/frontend integration and all Phase 6 tests (`FG-036`–`FG-041`) are complete and verified.

---

## 3. Team Collaboration Rules

1. **Code & Log Ownership:** Each member owns their assigned modules/tasks and their personal work log under `docs/team-logs/`.
2. **Branch Isolation:** Every member works strictly on their own assigned development branch (`feature/member-1-backend`, `feature/member-2-ml`, `feature/member-3-route-weather`, `feature/member-4-frontend`).
3. **No Direct Pushes to `main`:** No member pushes directly to `main`.
4. **No Direct Pushes to `feature/fogguard-mvp`:** No member pushes directly to the integration branch `feature/fogguard-mvp`.
5. **Pull Request Target:** All feature Pull Requests must target `feature/fogguard-mvp` (using `.github/PULL_REQUEST_TEMPLATE.md`).
6. **Integration Lead Gate:** The Integration Lead (Member 1) reviews and merges approved Pull Requests after confirming tests, leakage rules, and file-safety checks pass.
7. **Branch Synchronization:** Members must regularly synchronize their development branch with the latest `origin/feature/fogguard-mvp` before opening PRs and after upstream merges.
8. **Shared Interface Governance:** Shared API contracts, schema changes, or cross-module architecture changes require team discussion and contract approval before implementation.
9. **File Ownership Coordination:** No member may overwrite or refactor another member's files without prior coordination and documentation.
10. **Decision & Blocker Traceability:** All significant technical decisions, assumption changes, missing data limits, and blockers must be documented in personal logs and escalated for central logging.

---

## 4. Documentation Ownership Matrix

| Document | Primary Owner | Update Policy |
| :--- | :--- | :--- |
| `docs/team-logs/member-1-log.md` .. `member-4-log.md` | Each respective member | Updated after every step worked by that member; honest tests & blockers recorded immediately. |
| `docs/IMPLEMENTATION_LOG.md` | Integration Lead (Member 1) | Central chronological record consolidated from verified steps and merged PRs; historical entries never rewritten. |
| `docs/IMPLEMENTATION_PLAN.md` | Integration Lead (Member 1) | Updated only when roadmap steps are verified complete or scope changes are formally agreed. |
| `docs/GITHUB_WORKFLOW.md` | Integration Lead (Member 1) | Updated when repository branching, PR, or data-safety rules change. |
| `docs/TEAM_COLLABORATION.md` | Integration Lead (Member 1) | Changes **only** when team responsibilities, task ownership, or collaboration rules change. |
| `docs/TEAM_API_CONTRACTS.md` | Shared (`Integration Lead` stewards) | Changes when shared API interfaces are proposed, revised, or formally approved by consuming & producing members. |
| `docs/DATA_SETUP.md` | Integration Lead + Member 3 | Changes when data sources, validation procedures, snapshot schedules, or local setup paths change. |
