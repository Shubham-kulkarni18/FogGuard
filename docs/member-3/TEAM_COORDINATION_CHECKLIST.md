# Member 3 team coordination checklist — DRAFT

## Confirmed

Member 1 confirmed the [FG-005A collaboration framework](../TEAM_COLLABORATION.md), merged [FG-006 skeleton and FG-007 setup](../../backend/README.md) and publication scope of five DRAFT documents plus the personal work log. Work on feature/member-3-route-weather and target feature/fogguard-mvp by PR. Member 1 reviews and coordinates integration. NTES is preferred. Member 1 owns repositories and Member 3 must reuse them. PR #4 merged FG-008 and FG-009 at a911c02. See the [verified reader inventory](DATA_AND_CONTRACT_REQUIREMENTS.md).

## Approved in principle

Member 1 agreed that FG-018 selects dated journeys and retrieves ordered stations. FG-019 generates segments and handles replay progression. Detailed acceptance checks remain pending.

## DRAFT

All [five contracts](../TEAM_API_CONTRACTS.md) await sign-off. Member 3 co-owns 2, 4 and 5. Examples in the [design](TECHNICAL_DESIGN.md) are proposals. Six-hour freshness applies only to synthetic tests.

## Awaiting teammate response

For each open item request the owner, decision, versioned schema, types, nullable fields, units, errors and representative success and failure fixtures where applicable. No Member 2 or 4 approval is recorded here.

### Member 1 — backend and datasets

- [ ] **FG-018** Confirm FG-010 listing operations, cache versions, mapping of FG-009 errors and canonical railway fixtures.
- [ ] **FG-018** How should the internal (train_number, start_date) lookup handle multiple variants? Confirm public keys, timetable version, operating days, alias mapping, stop occurrence and segment rules, overnight offsets and outcomes for unknown, ambiguous, cancelled, diverted or incomplete runs. Confirm whether validated distances are available.
- [ ] **FG-019–021** What can replay disclose? Return cursor bounds, seek semantics, event availability evidence, visible arrival and departure fields, progress, errors and demo label. Provide an overnight fixture with repeated stops, missing reports and a late publication.
- [ ] **FG-022–025** How are captures read and advisories returned? Supply snapshot reader versions, cell and hub mappings, unit provenance, completion timestamps, and advisory and partial-failure schemas.

### Member 2 — prediction and evaluation

Member 2 requested alignment while starting FG-012. This is coordination context only. Member 3 proposes one-based commercial sequences, shared uppercase normalization with approved aliases, and current and target identifiers combining journey, station code and sequence. Use timezone-aware prediction_issue_time_utc and retain scheduled and observed times, signed delays and verified availability metadata where present. Please confirm or revise the [proposed mapping](TECHNICAL_DESIGN.md) with Member 1. No acceptance is recorded.

- [ ] **FG-020–021** Which FG-011–017 inputs are permitted? Return the field allowlist, departure issue rule, prior-history cutoff, treatment of late reports, origin nulls and unsupported targets. Provide H1/H3/H6 requests and frozen results including target occurrence, signed delay, model version and fallback reason.
- [ ] **FG-020, FG-023** Who computes expected passage and scores predictions? Supply ETA basis, schedule fallback, missing or elapsed ETA behavior, outcome eligibility, scoring convention, comparison cohort and reference fixture with separate actuals.
- [ ] **FG-026** How will weather isolation be verified? Supply the prediction boundary and expected identical requests and results with weather present, absent or changed.

### Member 4 — frontend

- [ ] **FG-018–021** Which selection, route, replay and evaluation fields are needed? Return a reviewed payload example covering repeated stops, nullable names, coordinates and distances, map coordinate order, progress, seek, errors, fallback and distinct scheduled, observed and predicted times. Confirm **DEMO / HISTORICAL REPLAY MODE** persists on errors and rewind.
- [ ] **FG-023–025** How will the advisory panel render each state? Return examples for available, partial, stale and unavailable data showing station, passage basis, capture and valid times in IST, units, source, limitations and absent category. Confirm missing values never imply safe conditions.

### Integration lead — decisions and access

- [ ] Confirm detailed acceptance criteria and implementation authorization separately from documentation publication.
- [ ] Which inputs may we use? Supply access instructions, versions, checksums, rights, attribution, approved fixtures and evidence for event and capture availability. Decide whether labelled event-time simulation is allowed when publication times are absent.
- [ ] What weather policy applies? Return offline scope, provider authorization, authentication method without secrets, quotas, cadence, timeout and retry limits, archive owner and retention. Decide legacy capture eligibility, spatial sampling, lead and freshness rules, matching tolerance and ties, quality checks and evidence for any categories, thresholds or messages. Confirm archive gaps remain unavailable.

## Dataset handoff

Paths relative to FogGuard-Data-Audit/data_cache/. Member 1 should confirm types, nullability, keys and any mapping differences. These are audit expectations. See the [inventory](DATA_AND_CONTRACT_REQUIREMENTS.md) for sources and optional research data.

| Input | Expected source fields |
|---|---|
| indian_railway_data/trains.json | trainNumber, trainName, runningDays, completeOrderedRoute entries with stationCode, arrivalTime, departureTime |
| indian_railway_data/stations.json | code, name, coordinates.latitude, coordinates.longitude |
| hf_delays/ntes_up_bihar_candidates.parquet | train_number, source_file, start_date, seq, station_code, status, run_quality, scheduled_arrival, scheduled_departure, actual_arrival, actual_departure, arrival_reported, departure_reported, arrival_delay_min, departure_delay_min |
| forecast_snapshots/forecast_snapshot_20261218T043402Z.parquet and forecast_snapshot_20261218T044447Z.parquet in the same directory | forecast_issue_time_utc, forecast_valid_time_utc, forecast_valid_time_ist, lead_hours, grid_lat, grid_lon, weather_source, weather_model, temperature_c, dew_point_c, relative_humidity_pct, wind_speed_ms, visibility_m, weather_code_wmo. Check v1 point_id and v2 is_future_forecast |
| ../task4_forecast_collection_health.csv | forecast_issue_time_utc, snapshot_file, units_json, failed_grid_cells, duplicate_rows_detected. Verify coverage per capture |
| Optional rstgcn/IRN_edges.csv | from, to, distance. Require compatible route edition and reuse permission |

The three railway inputs are absent locally. The tracked December 18 samples cannot cover the benchmark through December 12. Request separate availability evidence and a synthetic weather fixture for positive matches.

## NOT VERIFIED

The audited NTES extract has no publication column. Actual report availability and per-batch forecast receipt remain unverified. Capture start does not prove receipt. Ask Member 1 for evidence or a decision on legacy data. Any railway event-time simulation requires explicit approval and labelling.

## Blocking implementation

- [ ] **FG-018 is not authorized.** Obtain implementation approval, backend contracts, public journey key, canonical station schema, repeated-stop and incomplete-route rules, and approved data or fixtures.
- [ ] **Before dependent work** Confirm replay clock before FG-019, prediction boundary before FG-020, snapshot provenance before FG-022 and passage, display and weather policies before FG-023–025. Verify isolation at FG-026.

## Specific decisions for review

- Members 1 and 4 should reconcile replay_sequence with the proposed replay_at timestamp and decide how post-hoc evaluation is presented. Confirm progression and prediction eligibility when departure reports are missing.
- Members 2 and 3 should select one expected passage producer and define prediction fallback and beyond-terminus responses.
- Confirm commercial sequence mapping against repeated NTES occurrences and aliases. Contract 2 proposes station_code. Contract 1 uses code inside endpoint station objects.
- Agree on forecast completion evidence, operational freshness and advisory thresholds before using those policies.
