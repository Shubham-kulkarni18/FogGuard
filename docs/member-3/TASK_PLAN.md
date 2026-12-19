# Member 3 task plan — DRAFT

## Official scope

Verbatim from the [implementation plan](../IMPLEMENTATION_PLAN.md), phases 3 and 4. The checklist is the only published acceptance language here. No separate criteria appear in this revision. All work remains open.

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

## DRAFT sequence and review checks

At a911c02 the [upstream log](../IMPLEMENTATION_LOG.md) records FG-005A collaboration setup, the FG-006 [backend skeleton](../../backend/README.md) and FG-007 Python environment and base requirements. The virtual environment stays local. [PR #4](https://github.com/utkarshgupta-05/FogGuard/pull/4) merged FG-008 application and health endpoint and FG-009 cached railway repositories. Member 1 still owns pending FG-010 train and journey listings.

Member 1 approved the FG-018/019 separation in principle. FG-018 selects the dated journey and retrieves ordered stations. FG-019 generates segments and advances replay. Detailed acceptance criteria and [shared contracts](../TEAM_API_CONTRACTS.md) remain pending. Module names under backend/app/services/ are provisional. Plan tests under backend/tests/.

| Step | Depends on | Proposed module | Evidence for review |
|---|---|---|---|
| FG-018 | FG-009 readers available, FG-010 pending, authorized data and contracts | routes/resolution, replay/selection | Select a dated run or explain ambiguity and retrieve ordered stations |
| FG-019 | FG-018, approved event clock | routes/segments, replay/timeline | Generate adjacent segments and verify duration, step, rewind, report visibility and demo label |
| FG-020 | FG-019, Member 2 FG-011–017 | replay/evaluation | Compare frozen predictions with subsequently reported outcomes by horizon and count exclusions |
| FG-021 | FG-018–020, Member 2 feature allowlist | replay/projection | Changing future records leaves earlier requests and outputs invariant |
| FG-022 | Member 1 snapshot access and versions | weather/snapshots | Read both sample formats or flag incompatible records with provenance |
| FG-023 | FG-022, route coordinates and passage contract | weather/alignment | Reproduce eligible grid and hour selection without future captures |
| FG-024 | FG-023, Member 4 display agreement | weather/advisory | Provide distinct labelled capture and validity instants for UI review |
| FG-025 | FG-022–024, approved freshness policy | weather/availability | Surface partial and unavailable states while replay continues |
| FG-026 | FG-020–025, Member 2 interface | future backend integration tests | Identical predictor inputs and results with weather changed or absent |

Build cutoff protection into the first replay projection and verify again at FG-021 before integration. Apply the same approach to missing data from FG-022 onward. Member 4 owns rendering. Follow the future backend test layout and runtime once established.

## Gates

**FG-018 is blocked.** Member 1 authorized publication of the five DRAFT documents and the Member 3 work log. Implementation requires separate authorization, backend contracts, approved input data or fixtures and agreement on [open selection decisions](TEAM_COORDINATION_CHECKLIST.md). See the [inventory](DATA_AND_CONTRACT_REQUIREMENTS.md), [design](TECHNICAL_DESIGN.md) and [planned tests](TEST_PLAN.md).

Follow the [team setup](../TEAM_MEMBER_SETUP.md) and [workflow](../GITHUB_WORKFLOW.md). Synchronize feature/member-3-route-weather before a PR targeting feature/fogguard-mvp. Use the [PR template](../../.github/PULL_REQUEST_TEMPLATE.md) and record actual checks and blockers in the [personal log](../team-logs/member-3-log.md) after each step. Member 1 approved its inclusion in this documentation PR. Member 1 reviews and coordinates integration and maintains the central plan and log. No direct pushes to integration or main.
