# FogGuard Shared API Contracts

> **IMPORTANT NOTICE:** Every contract in this document is **`DRAFT — NOT YET APPROVED`**.  
> **None of these endpoints exist yet.** Backend foundation (`FG-006`–`FG-010`) has not started. Do not implement production frontend clients or assume frozen schemas until the relevant contract moves to `APPROVED`.

---

## Contract Approval Process

1. **Proposal:** Producer (typically Member 1, 2, or 3) drafts request/response schema, validation rules, and example JSON here.
2. **Review:** Consuming members (especially Member 4 for Frontend and Integration Lead) verify UI, prediction, leakage, and missing-data requirements.
3. **Sign-off:** Consensus is recorded in the contract's **Approval Status** and **Revision History** table, plus noted in `docs/IMPLEMENTATION_LOG.md`.
4. **Breaking Changes:** Any field rename, type change, or semantic change after approval requires updating the revision history and notifying dependent members before merging to `feature/fogguard-mvp`.

---

## Contract 1 — Train Search

- **Approval Status:** `DRAFT — NOT YET APPROVED`
- **Owner:** Member 1 (Backend & Data Foundation)
- **Consumers / Reviewers:** Member 3, Member 4
- **Planned Target Endpoint:** `GET /api/v1/trains` (proposed, not yet implemented)

### Proposed Fields
- **Query Parameters (Request):**
  - `q` (`string`, optional): Partial train number or train name filter.
  - `corridor` (`string`, optional): Corridor filter (e.g., `UP_BIHAR`).
- **Response (`items[]`):**
  - `train_number` (`string`, required): 5-digit Indian Railways train number (e.g., `"15274"`).
  - `train_name` (`string`, required): Official train name (e.g., `"Satyagraha Express"`).
  - `source_station` (`object`: `{ code, name }`): Origin station.
  - `destination_station` (`object`: `{ code, name }`): Terminus station.
  - `stop_count` (`integer`): Total commercial stops on route.
  - `available_route_info` (`object`): Flags showing whether station coordinates, schedule times, and historical replay dates are available (`has_station_coords`, `has_historical_runs`, `usable_replay_runs`, `replay_date_range`).

### Example JSON (`DRAFT`)
```json
{
  "status": "draft_example",
  "count": 1,
  "items": [
    {
      "train_number": "15274",
      "train_name": "Satyagraha Express",
      "source_station": { "code": "DLI", "name": "Delhi Junction" },
      "destination_station": { "code": "RXL", "name": "Raxaul Junction" },
      "stop_count": 47,
      "available_route_info": {
        "has_station_coords": true,
        "has_historical_runs": true,
        "usable_replay_runs": 64,
        "replay_date_range": ["2026-10-08", "2026-12-12"]
      }
    }
  ]
}
```

### Validation Rules
- `train_number` must be stripped and normalized as string (preserving leading zeros if any).
- Return only real routes backed by validated dataset sources (`stations.json`, `trains.json`, `ntes_up_bihar_candidates.parquet`). Never fabricate routes or station counts.
- `usable_replay_runs` and `replay_date_range` must reflect verified local dataset availability (returning `0` / `null` if local delay cache is absent).

### Dependencies
- `FG-009` (Dataset loading & caching)
- `FG-010` (Train & journey listing APIs)

### Revision History
| Version | Date | Author | Status | Summary |
| :--- | :--- | :--- | :--- | :--- |
| `0.1-draft` | 2026-12-19 | Member 1 | `DRAFT — NOT YET APPROVED` | Initial draft in `FG-005A`. |

---

## Contract 2 — Route and Station Information

- **Approval Status:** `DRAFT — NOT YET APPROVED`
- **Owner:** Member 3 (Routes, Replay & Weather) & Member 1 (API Routing)
- **Consumers / Reviewers:** Member 2, Member 4
- **Planned Target Endpoint:** `GET /api/v1/trains/{train_number}/route` (proposed, not yet implemented)

### Proposed Fields
- **Path Parameter (Request):** `train_number` (`string`, required)
- **Response:**
  - `train_number` (`string`, required)
  - `train_name` (`string`, required)
  - `geometry_precision` (`string`, required): Explicitly `"station_coordinates_and_straight_segment_midpoints"` — **NOT** physical track polyline geometry (because Phase 1 GIS audit confirmed `IR_Tracks.parquet` has 0% populated station/route foreign keys).
  - `stops[]`:
    - `sequence` (`integer`, 1-based ordered commercial stop index)
    - `station_code` (`string`, normalized uppercase; alias notes where stations changed such as `AYC`/`FD`, `DDU`/`MGS`)
    - `station_name` (`string`)
    - `latitude` (`float | null`, WGS84; `null` if missing/placeholder `(0.0, 0.0)`)
    - `longitude` (`float | null`, WGS84; `null` if missing/placeholder `(0.0, 0.0)`)
    - `distance_from_prev_km` (`float | null`, where available from verified edge/route distance or Haversine approximation — flagged cleanly)
    - `distance_source` (`string`, e.g., `"rstgcn_track_km"`, `"haversine_approx"`, or `"unavailable"`)
    - `scheduled_arrival_time` / `scheduled_departure_time` (`string | null`, timetable schedule where available)

### Example JSON (`DRAFT`)
```json
{
  "train_number": "15274",
  "train_name": "Satyagraha Express",
  "geometry_precision": "station_coordinates_and_straight_segment_midpoints",
  "geometry_disclaimer": "Locations represent cleaned station coordinates and straight-line segment midpoints, not physical railway track polylines.",
  "stops": [
    {
      "sequence": 1,
      "station_code": "DLI",
      "station_name": "Delhi",
      "latitude": 28.6619,
      "longitude": 77.2274,
      "distance_from_prev_km": 0.0,
      "distance_source": "origin"
    },
    {
      "sequence": 2,
      "station_code": "DSA",
      "station_name": "Delhi Shahdara",
      "latitude": 28.6749,
      "longitude": 77.2896,
      "distance_from_prev_km": 6.2,
      "distance_source": "haversine_approx"
    }
  ]
}
```

### Validation Rules
- Replace `(0.0, 0.0)` placeholder coordinates with `null`; never plot `(0.0, 0.0)` or fabricate missing coordinates.
- Ordered sequence must preserve consecutive commercial halt ordering (`sequence = 1..N`).
- Frontend map components must display the `geometry_precision` caveat rather than claiming exact track-geometry routing.

### Dependencies
- `FG-009` (Dataset loading), `FG-018`+ (Route resolution & representation)

### Revision History
| Version | Date | Author | Status | Summary |
| :--- | :--- | :--- | :--- | :--- |
| `0.1-draft` | 2026-12-19 | Member 1 / Member 3 | `DRAFT — NOT YET APPROVED` | Initial draft in `FG-005A`. |

---

## Contract 3 — Delay Prediction

- **Approval Status:** `DRAFT — NOT YET APPROVED`
- **Owner:** Member 2 (AI/ML Prediction Engine) & Member 1 (API Routing)
- **Consumers / Reviewers:** Member 3, Member 4
- **Planned Target Endpoint:** `POST /api/v1/predictions` (proposed, not yet implemented)

### Proposed Fields
- **Request Body:**
  - `train_number` (`string`, required)
  - `journey_date` (`string`, `YYYY-MM-DD`, required)
  - `current_station_code` (`string` or `current_sequence` `integer`, required)
  - `current_observed_dep_delay_min` (`float`, required — observed departure delay at `current_station`)
  - `horizon` (`string`, enum: `"H1" | "H3" | "H6"`, required; **`"H12"` must NOT be exposed as a validated v1 horizon**)
  - `prediction_issue_time_utc` (`string`, ISO-8601 UTC timestamp, optional/resolved from replay station departure time)
- **Response Body:**
  - `train_number` (`string`)
  - `journey_date` (`string`)
  - `current_station_code` (`string`)
  - `target_station` (`object`: `{ sequence, station_code, station_name } | null`)
  - `horizon` (`string`: `"H1" | "H3" | "H6"`)
  - `predicted_delay_min` (`float | null`)
  - `prediction_method` (`string`, e.g., `"2_hist_segment_adj_persistence"` or `"persistence_fallback"`)
  - `historical_sample_count` (`integer`, count of strictly prior completed journeys used for median segment delta)
  - `available` (`boolean`)
  - `limitations` (`string[]`, explicit caveats such as sparse sample fallback, origin-segment handling, or replay context)
  - `uses_weather_features` (`boolean`, must be `false` in v1)

### Example JSON (`DRAFT`)
```json
{
  "train_number": "15274",
  "journey_date": "2026-12-08",
  "current_station_code": "LKO",
  "target_station": {
    "sequence": 21,
    "station_code": "GD",
    "station_name": "Gonda Junction"
  },
  "horizon": "H3",
  "predicted_delay_min": 52.0,
  "prediction_method": "2_hist_segment_adj_persistence",
  "historical_sample_count": 38,
  "available": true,
  "uses_weather_features": false,
  "limitations": [
    "En-route causal prediction anchored at LKO actual departure; no intermediate future actuals used.",
    "Weather context is excluded from v1 delay prediction."
  ]
}
```

### Validation Rules
- Reject or flag `horizon = "H12"` from v1 production prediction endpoints (or return `422 Unprocessable Entity` with experimental-horizon notice).
- Enforce `prior.actual_arrival_utc < prediction_issue_time_utc` when computing `historical_sample_count` and median segment recovery delta.
- If `current_sequence + horizon_stops > total_stops`, return `available: false` with a clear `limitations` explanation rather than fabricating a target station.
- If `historical_sample_count == 0` (or below minimum fallback threshold), clearly set `prediction_method` to the fallback method (e.g., `persistence_fallback`) and document it in `limitations`.

### Dependencies
- `FG-011`–`FG-017` (Prediction engine, fallback handling, leakage checks)

### Revision History
| Version | Date | Author | Status | Summary |
| :--- | :--- | :--- | :--- | :--- |
| `0.1-draft` | 2026-12-19 | Member 1 / Member 2 | `DRAFT — NOT YET APPROVED` | Initial draft in `FG-005A`. |

---

## Contract 4 — Weather Advisory

- **Approval Status:** `DRAFT — NOT YET APPROVED`
- **Owner:** Member 3 (Routes, Replay & Weather) & Member 1 (API Routing)
- **Consumers / Reviewers:** Member 4
- **Planned Target Endpoint:** `GET /api/v1/weather/advisory` (proposed, not yet implemented)

### Proposed Fields
- **Query Parameters (Request):**
  - `train_number` (`string`, required)
  - `reference_time_utc` (`string`, ISO-8601 UTC, required)
  - `current_sequence` (`integer`, optional)
- **Response Body:**
  - `is_advisory_only` (`boolean`, **must always be `true`**)
  - `advisory_disclaimer` (`string`, e.g., `"Weather is displayed for situational advisory context only and is NOT used as an input or causal factor in the v1 delay predictor."`)
  - `weather_available` (`boolean`)
  - `advisories[]`:
    - `location` (`object`: `{ station_code, segment_label, grid_lat, grid_lon }`)
    - `forecast_issue_time_utc` (`string | null`)
    - `expected_passage_time_utc` (`string`)
    - `forecast_valid_time_utc` (`string | null`)
    - `lead_hours` (`float | null`, must be `> 0` for valid future forecasts)
    - `visibility_m` (`float | null`)
    - `temperature_c` (`float | null`)
    - `weather_condition` (`string | null`, decoded WMO weather description where available)
    - `missing_data` (`boolean`)
    - `missing_reason` (`string | null`, e.g., `"no_archived_forecast_snapshot_before_issue_time"`)

### Example JSON (`DRAFT`)
```json
{
  "train_number": "15274",
  "reference_time_utc": "2026-12-08T18:10:00Z",
  "is_advisory_only": true,
  "advisory_disclaimer": "Weather is displayed for situational advisory context only and is not a proven cause or active input to the v1 delay predictor.",
  "weather_available": false,
  "advisories": [
    {
      "location": {
        "station_code": "GD",
        "segment_label": "BUW -> GD midpoint",
        "grid_lat": 27.0,
        "grid_lon": 81.75
      },
      "forecast_issue_time_utc": null,
      "expected_passage_time_utc": "2026-12-08T21:30:00Z",
      "forecast_valid_time_utc": null,
      "lead_hours": null,
      "visibility_m": null,
      "temperature_c": null,
      "weather_condition": null,
      "missing_data": true,
      "missing_reason": "No archived Open-Meteo forecast snapshot exists with forecast_issue_time_utc <= 2026-12-08T18:10:00Z."
    }
  ]
}
```

### Validation Rules
- Only serve saved forecast snapshots satisfying `forecast_issue_time_utc <= reference_time_utc` and `lead_hours > 0`.
- **Never** substitute retrospective ERA5 reanalysis for live or replay forecast advisories, and **never** impute or fabricate missing visibility/temperature values.
- If no matching forecast snapshot exists (expected for Oct–Dec 12 historical replay), return `weather_available: false` and explicit `missing_data: true` indicators.

### Dependencies
- `FG-022`–`FG-026` (Forecast snapshot loader, route-time matcher, advisory validator)

### Revision History
| Version | Date | Author | Status | Summary |
| :--- | :--- | :--- | :--- | :--- |
| `0.1-draft` | 2026-12-19 | Member 1 / Member 3 | `DRAFT — NOT YET APPROVED` | Initial draft in `FG-005A`. |

---

## Contract 5 — Historical Replay

- **Approval Status:** `DRAFT — NOT YET APPROVED`
- **Owner:** Member 3 (Routes, Replay & Weather) & Member 1 (API Routing)
- **Consumers / Reviewers:** Member 2, Member 4
- **Planned Target Endpoint:** `GET /api/v1/replay/{train_number}/{journey_date}` (proposed, not yet implemented)

### Proposed Fields
- **Path / Query Parameters (Request):**
  - `train_number` (`string`, required)
  - `journey_date` (`string`, `YYYY-MM-DD`, required)
  - `replay_sequence` (`integer`, optional — defaults to current replay step)
  - `include_future_actuals_for_eval` (`boolean`, optional, default `false` — strictly separated post-hoc comparison field, never passed into prediction features)
- **Response Body:**
  - `mode_label` (`string`, **must always equal `"DEMO / HISTORICAL REPLAY MODE"`**)
  - `is_live_tracking` (`boolean`, **must always be `false`**)
  - `train_number` (`string`)
  - `journey_date` (`string`)
  - `replay_position` (`object`: `{ sequence, station_code, station_name, issue_time_utc, reported_dep_delay_min }`)
  - `observed_stations_up_to_replay[]`: Only historical observations at `sequence <= replay_sequence` where reported flags are valid (`arrival_reported` / `departure_reported`).
  - `predictions[]`: H1, H3, and H6 predictions computed strictly from causal state at `replay_position`.
  - `posthoc_evaluation[]` *(optional, clearly labeled evaluation-only)*: Where target `arrival_reported == true` and evaluation mode is enabled, provides `{ target_sequence, target_station_code, predicted_delay_min, actual_arrival_delay_min, abs_error_min }`; `null` when unreported.

### Example JSON (`DRAFT`)
```json
{
  "mode_label": "DEMO / HISTORICAL REPLAY MODE",
  "is_live_tracking": false,
  "train_number": "15274",
  "journey_date": "2026-12-08",
  "replay_position": {
    "sequence": 18,
    "station_code": "LKO",
    "station_name": "Lucknow Charbagh",
    "issue_time_utc": "2026-12-08T18:10:00Z",
    "reported_dep_delay_min": 49.0
  },
  "observed_stations_up_to_replay": [
    {
      "sequence": 18,
      "station_code": "LKO",
      "scheduled_arrival_utc": "2026-12-08T17:15:00Z",
      "actual_arrival_utc": "2026-12-08T18:02:00Z",
      "arrival_reported": true,
      "arrival_delay_min": 47.0,
      "departure_reported": true,
      "departure_delay_min": 49.0
    }
  ],
  "predictions": [
    {
      "horizon": "H1",
      "target_sequence": 19,
      "target_station_code": "BBK",
      "predicted_delay_min": 51.0,
      "prediction_method": "2_hist_segment_adj_persistence"
    }
  ],
  "posthoc_evaluation": [
    {
      "horizon": "H1",
      "target_sequence": 19,
      "target_station_code": "BBK",
      "predicted_delay_min": 51.0,
      "actual_arrival_delay_min": 53.0,
      "abs_error_min": 2.0
    }
  ]
}
```

### Validation Rules
- Always include `"mode_label": "DEMO / HISTORICAL REPLAY MODE"` and `"is_live_tracking": false`.
- Prediction calculation inputs must have **zero access** to any observation at `sequence > replay_sequence`.
- Keep `arrival_reported == false` rows clearly marked (`actual_arrival_delay_min: null`); never fill unreported arrivals with estimated placeholders during evaluation.

### Dependencies
- `FG-018`–`FG-021` (Historical journey selection, replay, evaluation, leakage prevention)
- `FG-012`–`FG-016` (H1/H3/H6 causal predictor)

### Revision History
| Version | Date | Author | Status | Summary |
| :--- | :--- | :--- | :--- | :--- |
| `0.1-draft` | 2026-12-19 | Member 1 / Member 3 | `DRAFT — NOT YET APPROVED` | Initial draft in `FG-005A`. |
