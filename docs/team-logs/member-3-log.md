# Member 3 Work Log

- **Member Number:** Member 3
- **Role:** Railway Routes, Historical Replay and Weather
- **Assigned Task IDs:** `FG-018` to `FG-026`
- **Assigned Branch:** `feature/member-3-route-weather`
- **Last Updated:** 2026-12-19

---

## Tasks Completed
- None yet.

## Tasks in Progress
- Not started (awaiting `FG-006`–`FG-017` foundation and `feature/member-3-route-weather` branch setup).

## Files Created or Modified
- None yet.

## Tests Executed and Actual Results
- None executed yet.

## Git Commits and Pull Request Links
- None yet.

## Technical Decisions
- None recorded yet. Will keep route geometry explicitly documented as station-coordinate/segment-midpoint approximations and keep historical replay labeled `DEMO / HISTORICAL REPLAY MODE` with advisory-only weather snapshots (`lead_hours > 0`).

## Proposed Decisions Awaiting Approval
- Review and confirm `Contract 2 — Route and Station Information`, `Contract 4 — Weather Advisory`, and `Contract 5 — Historical Replay` in `docs/TEAM_API_CONTRACTS.md`.

## Blockers
- None reported yet (note local dataset regeneration requirements documented in `docs/DATA_SETUP.md`).

## Dependencies on Other Members
- **Member 1:** Dataset loader/cache (`FG-009`) and backend API routers (`FG-006`–`FG-010`).
- **Member 2:** Multi-horizon causal prediction function (`FG-011`–`FG-017`) invoked during station-by-station replay.

## Next Steps
1. Clone repository, track `origin/feature/fogguard-mvp`, and create branch `feature/member-3-route-weather` using `docs/TEAM_MEMBER_SETUP.md`.
2. Regenerate or verify local `data_cache/` files per `docs/DATA_SETUP.md`.
3. Review draft contracts `2`, `4`, and `5` in `docs/TEAM_API_CONTRACTS.md`.
