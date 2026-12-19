# Member 3 technical design — DRAFT

The [plan](../IMPLEMENTATION_PLAN.md) fixes v1 weather as advisory only. All [shared contracts](../TEAM_API_CONTRACTS.md) remain DRAFT — NOT YET APPROVED. Examples illustrate proposals, not deployed APIs. See [data dependencies](DATA_AND_CONTRACT_REQUIREMENTS.md).

## A. Resolve a dated route

FG-018 covers selection and ordered retrieval under the split approved in principle. Reuse Member 1’s [merged FG-009 repositories](DATA_AND_CONTRACT_REQUIREMENTS.md) and pending FG-010 listings without duplicating loaders. Contract 1 proposes a five-digit train_number string preserving leading zeros. Contract 2 proposes train-only route lookup. Contract 5 proposes train_number and journey_date for dated replay. Use the origin calendar date in Asia/Kolkata as a proposal. The public historical journey identifier and variant selector remain unresolved. Reject ambiguous matches. Distinguish invalid input, unknown train, missing date and unavailable cache.

Use TrainRepository.get_by_number and HistoricalJourneyRepository.get_journey with a trimmed train number and start_date (date). The latter groups all matches and returns observations in numeric seq order. Repeated codes survive. Validate that one run is represented before replay. Verify unique occurrence keys, endpoints and continuity against the selected schedule. Propose retaining repeated codes at distinct positions. Require a schedule version known at the cutoff for changed routes. Never merge variants or infer diversions from later actuals. Restrict initial evaluation to completed runs as in script 14, keeping final status and full-run quality out of replay features. Retrospective selection of completed journeys does not establish that final status was known at prediction time. Flag cancelled, partial, diverted or conflicting records separately for selection review.

For timetable-only browsing check runningDays and applicability with Member 1. The [rail audit §§2–4](../../FogGuard-Data-Audit/data_audit_report.md) found passing points in completeOrderedRoute. Use TrainRecord.stops in file order. FG-009 flags the first and last parsed stops and intermediate stops with two different non-null clocks as commercial. Missing sequence falls back to source index plus one. Repeats are flagged, malformed stops can be skipped, and nonmonotonic order can warn without is_incomplete_route. Check route_warnings, endpoint agreement and continuity separately. RouteStopRecord.distance_km has no verified segment semantics. Never use that heuristic to renumber dated NTES stops. Return incomplete routes with warnings and suppress predictions across uncertain gaps. A single stop has no segment.

## B. Route structure

Master trainNumber and NTES train_number_clean (or train_number if the clean column is absent) map to proposed train_number. Master station code, route stationCode and NTES station_code map to station_code after trimming and uppercasing. Preserve returned codes when applying any agreed aliases. StationRepository.get_by_code normalizes case without resolving aliases. Preserve NTES seq internally. Map verified commercial occurrences to Contract 2 sequence (1…N), retaining the source mapping. A gap or ambiguous repeat needs review before numbering. Canonical identifiers and incomplete-route handling await approval. Illustrative synthetic Contract 2 response follows.

```json
{
  "train_number":"00123","train_name":"Example",
  "geometry_precision":"station_coordinates_and_straight_segment_midpoints",
  "geometry_disclaimer":"Straight segments between station coordinates approximate the route. They do not trace railway tracks.",
  "stops":[
    {"sequence":1,"station_code":"AAA","station_name":"Example West","latitude":26.0,"longitude":80.0,"scheduled_arrival_time":null,"scheduled_departure_time":"2026-12-01T23:50:00+05:30","distance_from_prev_km":null,"distance_source":"unavailable"},
    {"sequence":2,"station_code":"BBB","station_name":"Example East","latitude":26.25,"longitude":80.25,"scheduled_arrival_time":"2026-12-02T00:30:00+05:30","scheduled_departure_time":null,"distance_from_prev_km":null,"distance_source":"unavailable"}
  ]
}
```

FG-019 covers segment generation and replay progression under the split approved in principle. Segment pairs and durations are proposed internal derivations. Derive one directed segment per verified adjacent pair (N−1 on complete routes), with destination arrival minus upstream departure in minutes. Missing bounds yield null duration. Preserve gaps without connecting across them. Only expose positive, validated, version-compatible undirected RSTGCN edge distances with source. Five audited edges were nonpositive. Exact track geometry is unresolved. Contract 2 permits a geographic estimate labelled haversine_approx in distance_source. Never use that estimate as track_km. Midpoints approximate location only.

Ownership of expected_passage_time_utc remains unresolved between Members 2 and 3. For each future target the proposed calculation derives passage from scheduled arrival plus Member 2's signed predicted arrival delay at that issue, otherwise label schedule-only timing explicitly. Use departure at origin. If timing is missing or already elapsed without confirmation, flag unresolved and skip forward matching. Never align on downstream actuals.

## C. Replay and evaluation

**FG-012 coordination proposal (DRAFT).** Identify current and target occurrences by station_code and one-based commercial sequence within a uniquely identified journey. Use shared uppercase normalization and only approved aliases. Retain scheduled and observed arrival and departure timestamps, report flags, signed delays and verified availability metadata where present in historical records. Project only eligible fields at an explicit timezone-aware prediction_issue_time_utc. Never pass the full historical record or weather to the predictor. Member 2 requested alignment. The mapping and journey key await agreement.

Contract 5 proposes replay_sequence. The earlier replay_at timestamp cursor is a local extension. Whether to support both, derive one from the other or reject inconsistent pairs remains unresolved. Pending agreement, never expose an event beyond either supplied limit. Sequence alone cannot establish publication or distinguish arrival from departure. For time-based simulation propose a window starting one hour before scheduled departure with a fixed end agreed with Member 1. Recompute on seek. Contract 5 proposes mode_label = **DEMO / HISTORICAL REPLAY MODE** and is_live_tracking = false. Extend these to errors for review. Keep replay_position, observed_stations_up_to_replay and predictions separate. Never infer a live position.

1. Independently reveal arrival and departure only if reported true, event time ≤ cursor and available by cursor. Hide associated delays and future report flags until then. Use signed minutes relative to the corresponding schedule, validate source delays and retain nulls including origin arrival. Missing reports remain unknown. Advance from confirmed events, never merely from elapsed schedule. Missing departure progression remains pending. Never invent an issue anchor.
2. The audited NTES extract lacks report publication times. Never infer them from source_file. Exclude estimated_unreported and missing arrivals from observed history and evaluation. Validate each actual and its report_published_at independently. Require availability metadata or an explicitly approved, labelled simulation assuming reported event time equals availability. Exclude uncertain events otherwise. Suppress inconsistent event order. Before departure show timetable only. The [Task 3 audit §§1–4](../../FogGuard-Data-Audit/task3_prediction_time_audit.md) uses origin scheduled departure minus 60 minutes for predeparture research.
3. The research issue time stays anchored to actual departure. Report availability is when the departure becomes knowable. A report cannot enter prediction inputs before verified availability. If it arrives after departure, withhold that departure-anchored prediction even on later seeks. Do not shift the issue to receipt time. Event-time simulation remains provisional pending explicit approval. Pass only approved train, occurrence, timetable, horizon and current operational fields. No intervening or target actuals, future flags, final aggregates or weather. Member 2 owns fallback and historical-adjusted persistence (current departure delay plus causal median delta). Prior outcomes must be available and strictly earlier than issue, excluding this run. Date shifts alone leaked 31.58% in Task 3.
4. Target 1, 3 or 6 stops ahead, with available = false and limitations for targets beyond the terminus per draft Contract 3. H12 stays experimental. Store immutable results by run, issue, target, horizon and model version. In a separate evaluator join only subsequently available reported arrivals with numeric delays. Return signed error (prediction minus observed), absolute error and horizon MAE with eligible and excluded counts, null for empty groups. Default to hidden pending scores. Contract 5 proposes include_future_actuals_for_eval=false by default. If enabled, isolate posthoc_evaluation from observed state, inputs and prediction caches. Presentation before observation requires review. Compare like chronological cohorts against [Task 4 §§1–2](../../FogGuard-Data-Audit/task4_report.md), whose H1/H3/H6 MAEs were 4.53/11.87/18.66 minutes. These are audit references only.

## D. Forecast sampling

[Weather pipeline §§1–3](../../FogGuard-Data-Audit/weather_pipeline_report.md) reports 53% NOAA thermodynamic and 2.7% numeric visibility coverage across overlap segments. NOAA FG/BR/HZ observations are categorical. ERA5 reanalysis covered 99.8% but has roughly five days of lag and lacks direct visibility. Neither supplies archived forecasts. Task 4 §3 found zero matching snapshots through December 12, 2026. Do not backfill with today's forecast.

Read immutable saved Open-Meteo forecast snapshots offline. For future approved collection follow [script 15](../../FogGuard-Data-Audit/scripts/15_collect_forecast_snapshot_v2.py) and [README](../../FogGuard-Data-Audit/README.md). Deduplicate station and optional two-valid-endpoint midpoint cells, batch 25, request two days hourly at 00:30, 06:30, 12:30 and 18:30 IST. The audited 124-cell capture had 5,332 positive-lead rows of 5,952. Coverage varies by capture. Log failed cells and units, publish immutable versions, refresh on eligible new captures and realign on changed passage estimates. Never refresh historical sessions from live requests.

The prototype uses keyless access. Confirm usage rights, quotas and any required authentication with the lead before scheduling or paid archive access. Use backend secret configuration only. The timeout and retry policy is provisional pending approval. Allow 30 seconds per request and three attempts total with exponential backoff for transient failures. Respect Retry-After on 429 and defer when budget expires. Stop on permanent errors. No provider selection or scheduler activation here.

## E. Normalize and align

- Accept finite decimal degrees, latitude −90…90 and longitude −180…180. Reject (0,0), flag outside audit India bounds 6…38 N and 68…98 E for review and skip sampling. Use longitude first for GeoJSON. For script 13 hub samples require an approved point_id mapping and validate returned coordinates separately. For v2 match requested grid by script 15 quarter-degree rounding on each axis (ties to even). Keep station identity separate from cell. A midpoint sample needs its own labelled approximate time halfway between reliable departure and arrival estimates.
- Use ISO 8601 instants with offset, compare in UTC, display Asia/Kolkata (+05:30). Example 00:30 IST on Dec 2 equals 19:00Z Dec 1. Preserve full dates and source day offsets across midnight. Reject ambiguous clock-only rollover, naive timestamps without documented zone, conflicting UTC/IST or negative run intervals.
- Provider issuance is the model release instant, if known. The collector records capture start as forecast_issue_time_utc before fetching batches. Proven availability means receipt or publication evidence for the relevant data. Forecast valid time is the hour being predicted. Provider issuance and availability cannot be inferred from capture start. Require capture and proven availability ≤ reference_time_utc (prediction issue or schedule-only cursor), plus lead_hours > 0. Reject contradictory provider times, inconsistent lead beyond rounding and false future flags. Require approved evidence for legacy captures. Check duplicates by [snapshot version](DATA_AND_CONTRACT_REQUIREMENTS.md).
- Within matching source/model/cell and approved freshness window, choose latest eligible capture covering passage, then nearest future valid hour within 30 minutes, earlier on ties. The 30-minute tolerance and tie rule are provisional pending approval. Half an hourly interval limits mismatch. Never extrapolate outside covered hours or bridge missing hours. Return offset and source. Fail closed if freshness policy is undefined.
- Validate source units before normalization. Use °C for temperature and dew point, % RH, m/s wind (raw km/h divided by 3.6 once), metres visibility and dimensionless WMO code. Apply pipeline §2 QC as draft screening for these corridors (temperature −10…55, dew point −20…45 and ≤ temperature + 0.5, RH 0…100, wind 0…60, visibility 0…100000 m). Null invalid or nonfinite fields and flag them. These checks do not classify hazards.

## F. Degradation

Keep route and predictor independent of advisory failure. Missing coordinates, missing archive, uncovered time/cell, stale data, invalid provenance and exhausted provider retries each yield unavailable with a specific reason and null measurements. A previously saved capture may be used only if independently eligible, with age and fallback disclosed. For partial fields keep valid values, list omissions and suppress dependent messages. All fields absent means unavailable. Never infer safe conditions.

## G. Advisory

Synthetic Contract 4 DRAFT example with a predicted ten-minute delay, no eligible capture and no inferred weather. Proposed extensions awaiting review include passage basis, timing offset, source, model, humidity, dew point, wind, WMO code, partial status, message and category. Keep categories unset pending evidence and approval of thresholds and wording. Never attribute delays to weather.

```json
{
  "train_number":"00123","reference_time_utc":"2026-12-01T18:30:00Z",
  "is_advisory_only":true,
  "advisory_disclaimer":"Weather is advisory context only and is excluded from v1 delay predictions.",
  "weather_available":false,
  "advisories":[{
    "location":{"station_code":"BBB","segment_label":null,"grid_lat":26.25,"grid_lon":80.25},
    "forecast_issue_time_utc":null,"expected_passage_time_utc":"2026-12-01T19:10:00Z",
    "forecast_valid_time_utc":null,"lead_hours":null,
    "visibility_m":null,"temperature_c":null,"weather_condition":null,
    "missing_data":true,"missing_reason":"no_archived_forecast_snapshot_before_issue_time"
  }]
}
```

## H. Verification

Use [planned cases](TEST_PLAN.md) to check ordering, replay boundaries, independent outcome evaluation, forecast provenance and cross-service isolation before seeking integration review.
