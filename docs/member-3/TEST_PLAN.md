# Member 3 test plan — DRAFT

All cases are planned and unexecuted. Expected behavior follows the [draft design](TECHNICAL_DESIGN.md). Plan for pytest under backend/tests/ per FG-007 and use offline doubles. No network or production data required for unit cases.

## Fixture requirements

- R extends the synthetic overnight example to eight ordered stops, with a repeated code, distinct occurrence keys and a second dated variant. Prepare missing, cancelled and conflicting versions.
- P uses synthetic event and report availability times on 2026-12-01 UTC. Origin departure occurs and is available at 18:30Z. Target arrival scheduled at 19:00Z occurs at 19:12Z and is available at 19:14Z. Target departure occurs at 19:15Z and is available at 19:17Z. Both event and availability must be at or before the applicable cutoff. Stub H1 predicts +10 minutes. Include another run still in progress.
- W uses the example grid, capture 16:00Z available 16:01Z, hourly valid times 18–21Z, passage 19:10Z and six-hour freshness solely as a synthetic fixture (operational policy pending). Include v1/v2 samples for schema checks and mocked HTTP responses for future collection.
- FG-009 supplies [temporary fixture builders](../../backend/tests/test_repositories.py). Because it retains estimates separately and distinguishes missing files from lookup misses, the existing report and compatibility cases below now check those boundaries. For integration obtain approved dated fixtures, Member 2 reference requests/results and Member 4 payload expectations. Keep outcome records in a separate evaluation fixture.

## Route and replay units

| Task | Purpose | Input | Expected result |
|---|---|---|---|
| FG-018 | Resolve dated train | R, 00123 and origin date | Correct run and leading zeros retained |
| FG-018 | Reject invalid IDs | Empty, letters, unknown digits | Validation for first two, unknown for last |
| FG-018 | Validate journey | Impossible date, absent run, two variants | Invalid, missing or require explicit run respectively |
| FG-018 | Order stations | Shuffled R with repeated code | Numeric sequence, both occurrences retained |
| FG-018 | Handle missing metadata | Null name, unknown code, zero coordinates | Code fallback, warning, no invented location |
| FG-018 | Separate passing points | Equal intermediate clocks in master | Exclude from commercial view, preserve dated sequence |
| FG-019 | Build segments overnight | Eight stops, first leg 23:50–00:30 IST next day | Seven directed pairs, first duration 40 minutes |
| FG-019 | Detect incomplete route | Gap, duplicate seq, negative edge distance | Flag ambiguity, no bridge or invalid distance |
| FG-019 | Validate replay clock | Naive, malformed or outside session | Reject with replay label |
| FG-019 | Progress and rewind | P at 19:12Z, 19:15Z, 19:17Z then 18:29Z | At target reveal neither event, arrival only, then both. Rewind hides all confirmed events |
| FG-019 | Missing report | False report with numeric delay | Only estimated_unreported fields hold the estimate. Actual arrival and delay remain null |
| FG-019 | Identify demo | Success and missing run | mode_label = DEMO / HISTORICAL REPLAY MODE and is_live_tracking = false, including proposed error extension |
| FG-020 | Evaluate prediction | P at 19:12Z and 19:14Z | Pending until 19:14Z, then −2 signed error and 2 absolute minutes |
| FG-020 | Exclude missing targets | Only unreported outcomes | Zero scored, exclusions counted, null MAE |
| FG-020 | Bound horizons | Origin and penultimate departure | H1/H3/H6 at origin with null origin arrival. At penultimate stop H1 available, H3/H6 available=false with limitations per draft Contract 3 |
| FG-021 | Enforce availability | P variant with 18:30Z departure available at 18:32Z | Withhold prediction at 18:30Z. At 18:32Z show departure without backdating knowledge or moving the issue |
| FG-021 | Protect historical cutoff | Prior run arrives at or after issue | Neither observation eligible |
| FG-021 | Detect leakage | Mutate intermediate and target actuals, flags and final quality | Frozen earlier requests and predictions unchanged |

## Weather units

| Task | Purpose | Input | Expected result |
|---|---|---|---|
| FG-022 | Load snapshots | Both tracked files and successful mock batch | Recognize versions, preserve capture and unit provenance |
| FG-022 | Detect corruption | Conflicting duplicate keys or unreadable file | Quarantine, report affected coverage |
| FG-023 | Select issue | W plus later 18:31Z capture received 18:32Z at 18:30Z issue | Only 16:00Z eligible |
| FG-023 | Check lead | Zero, negative or contradictory future flag | Reject rows |
| FG-023 | Align passage | W at 19:10Z and 19:30Z | Both select 19:00Z, offsets −10 and −30 min |
| FG-023 | Reject gaps | Missing 19:00Z at 19:10Z or passage 22Z | No eligible hour |
| FG-023 | Verify grid | Two nearby stops rounding to same quarter degree | One requested cell, two station identities |
| FG-024 | Verify timezone | 19:00Z on Dec 1 | 00:30 IST Dec 2, capture separately displayed |
| FG-024 | Reject bad timestamps | Conflicting IST and UTC or missing issue | Flag invalid, no advisory values |
| FG-025 | Handle coordinates | Null, NaN, swapped India pair or (0,0) | Skip affected sampling, preserve route |
| FG-025 | Normalize units | 36 km/h raw, 10 m/s stored, unknown unit | Both valid winds 10 m/s, unknown suppressed |
| FG-025 | Check partial fields | Missing visibility, RH 429%, valid temperature | Only valid fields retained, partial message, null category |
| FG-025 | Handle stale data | W aged seven hours under fixture policy | Unavailable with stale reason |
| FG-025 | Handle service failure | Repeated 503 or permanent 401 | Bounded retries or immediate stop respectively |
| FG-025 | Bound timeout | Three timed-out attempts | Stop, record failed cells, no fabricated data |
| FG-025 | Respect quotas | 429 with Retry-After beyond budget | Defer batch without immediate retry |
| FG-025 | Replay archive gap | Dec 12 replay with Dec 18 samples | Unavailable, no live, NOAA or ERA5 substitution |
| FG-025 | Generate advisory | Complete W with genuine zero visibility | Preserve zero, units, source and times, no unapproved severity or causal claim |

## Integration cases

| Task | Purpose | Input | Expected result |
|---|---|---|---|
| FG-018 | Member 1 compatibility | get_journey with dated fixture, absent date and absent Parquet | Ordered HistoricalJourneyRecord, None and DatasetNotFoundError respectively |
| FG-020 | Member 2 compatibility | Proposed repeated-stop run, UTC issue and fallback case | Verify journey, normalized code and one-based sequence for both stops, causal fields, minutes and fallback markers for active horizons |
| FG-021 | Protect delayed cursor reads | Seek later then revisit H3 issue | Same allowlisted request, no intervening outcomes |
| FG-024 | Member 4 compatibility | Replay with partial advisory | Contract preserves banner, nullable fields, timing basis and both timestamps |
| FG-025 | Isolate missing data | Valid run, missing coordinate and failed provider | Replay and available predictions continue with explicit advisory gaps |
| FG-026 | Verify weather independence | Repeat identical run with changed, absent and failing weather | Deep-equal prediction inputs and outputs, no weather inputs or provider dependency, draft uses_weather_features=false |

## Additional Phase D cases

The original tables contain 42 cases (18 route/replay, 18 weather and 6 integration). All are retained with revisions to fixtures, labels, horizon and weather expectations. Eight additions bring the total to **50 planned cases**. Shared payload checks follow [draft contracts](../TEAM_API_CONTRACTS.md). Open behaviors require owner review.

| Task | Purpose | Input | Expected result |
|---|---|---|---|
| FG-018 | Map commercial occurrences | Verified source seq 4 and 6 separated by a confirmed passing point, same code at both halts | Two distinct commercial positions 1 and 2 with original keys preserved |
| FG-018 | Check Contract 2 shape | R with placeholder coordinates | sequence, station_code, station_name, nullable latitude/longitude, schedule and distance provenance plus geometry disclaimer |
| FG-018 | Check missing delay dataset | Train master available, NTES absent | FG-009 raises DatasetNotFoundError on load. Draft Contract 1 reports usable_replay_runs 0 and replay_date_range null, no invented journey |
| FG-019 | Cross-check cursors | replay_sequence before a stop visible by replay_at | Flag mismatch for review, no disclosure beyond either bound |
| FG-019 | Missing departure report | Reported arrival and unreported departure with estimated delay | No invented departure or issue anchor, progression policy pending |
| FG-021 | Separate post-hoc evaluation | Repeat identical issue with evaluation disabled and enabled | Default hides future outcomes. Any evaluation-only values stay outside observations and predictor inputs. Predictions identical |
| FG-022 | Check version-specific duplicates | Within one capture repeat prototype point_id/hour and v2 requested grid/hour, then vary capture | Flag both within-capture duplicates. Retain distinct capture versions |
| FG-023 | Verify completion cutoff | Only capture starts 18:29Z, completes 18:31Z, prediction at 18:30Z | Reject late data even with positive lead. Report missing forecast |
