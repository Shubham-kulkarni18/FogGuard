# Task 3 — Prediction-Time & Leakage Audit

**Date:** December 18, 2026  
**Scope:** Auditing genuine feature availability at prediction issue time (`Use Case A: Pre-Departure` vs `Use Case B: En-Route`), verifying all 7 historical feature leakage controls, and defining the winter forecast snapshot collection plan.  
**Previous Reports Preserved:** [data_audit_report.md](data_audit_report.md) (Phase 1) and [weather_pipeline_report.md](weather_pipeline_report.md) (Phase 2).

---

## 1. Executive Summary of Issues Found in Phase 2 (`09` & `10`)

Auditing [scripts/09_build_improved_join_and_quality.py](scripts/09_build_improved_join_and_quality.py) and [scripts/10_second_ml_experiment.py](scripts/10_second_ml_experiment.py) via [scripts/11_audit_prediction_time_and_leakage.py](scripts/11_audit_prediction_time_and_leakage.py) uncovered **three material causal flaws**:

1. **Checking `weather_time <= scheduled_arrival_utc` was NOT sufficient for Pre-Departure (`Use Case A`):**  
   In Phase 2, weather was joined at `scheduled_arrival_utc`. Across all **11,637** overlap segments of trains `15274`, `13010`, and `13020`, **100.0%** of `scheduled_arrival_utc` timestamps occur **after** `t_pred_predep_utc = origin_scheduled_departure_utc - 60 min` (by 1.2 to 37.4 hours). Therefore, **0%** of Phase 2's `scheduled_arrival`-joined NOAA observations would have existed pre-departure.
2. **ERA5 Reanalysis is NOT a Live Forecast:**  
   Phase 2's ERA5 grid values (`0.25°` `archive-api.open-meteo.com?models=era5`) are retrospective 4D-Var atmospheric reanalysis (`~5-day` ERA5T latency; latest valid hour `2026-12-12T23:00Z` on `2026-12-18`). Even when `era5_time_utc <= scheduled_arrival_utc`, ERA5 assimilates observations across 12-hour windows and is unavailable in real time or days ahead. Thus ERA5 is valid only for **retrospective research**, never as a live pre-departure forecast.
3. **Phase 2's `scheduled_arrival_utc` Join Also Leaked Future Weather for 28.38% of En-Route Segments (`Use Case B`):**  
   On **3,302 of 11,637 segments (28.38%)**, `prev_actual_departure_utc < scheduled_arrival_utc` (because the train had not fallen behind schedule by more than the segment running time). Joining weather at `scheduled_arrival_utc` therefore pulled weather observations from **after** `t_pred_enroute_utc = prev_actual_departure_utc`.
4. **Multi-Day Journey Leakage in Phase 2's `.shift(1)` Historical Averages (`31.58%` of rows):**  
   Scheduled journey durations are **24.08 h** (`15274`), **34.08 h** (`13010`), and **37.42 h** (`13020`) — up to **42.07 h** actual. Sorting by `journey_date` (`start_date`) and calling `.shift(1)` leaked **3,675 rows (31.58%)** where yesterday's `actual_arrival_utc` at `to_station` occurred **after** today's `t_pred_predep_utc`!

---

## 2. Prediction Use Cases Separated (Task 1)

| Dimension | Use Case A: Pre-Departure | Use Case B: En-Route (1-Stop Ahead) |
| :--- | :--- | :--- |
| **User Scenario** | User queries train before origin departure to check expected downstream arrival delays. | Train is actively running; user checks arrival delay at the next scheduled station `to_station`. |
| **Prediction Issue Time (`t_pred`)** | `origin_scheduled_departure_utc - 60 min` | `prev_actual_departure_utc` (actual departure from `from_station`) |
| **Timetable Features Available** | Yes (`train_number`, `from_station`, `to_station`, `segment_sequence`, `sched_run_min`, `prev_dwell_min`, `elapsed_sched_hours`, calendar) | Yes (same static timetable features + causal `timetable_slack_min`) |
| **Current-Run Operational State** | **None** (origin hasn't departed yet; no intermediate station actuals exist) | **Yes** (`prev_dep_delay_min`, `prev_arr_delay_min`, `origin_dep_delay_min`, `prev_dep_reported=True`) |
| **Historical Train Averages** | Only completed observations with `prior.actual_arrival_utc < t_pred_predep_utc` | Only completed observations with `prior.actual_arrival_utc < t_pred_enroute_utc` |
| **Weather Features Genuinely Available** | **Only NWP weather forecasts issued `<= t_pred_predep_utc`** for valid time `scheduled_arrival_utc` (unavailable historically without paid archive), OR origin-side observations `<= t_pred_predep_utc`. | Observed NOAA GHCNh stations `<= t_pred_enroute_utc` (3-hour backward window, `<=60 km`) + NWP forecasts issued `<= t_pred_enroute_utc`. (ERA5 used only for retrospective analysis.) |

---

## 3. Feature-by-Feature Timestamp & Availability Audit

| Feature Group | Observation / Valid Timestamp | Issue / Availability Latency | Genuine at `t_pred_predep`? | Genuine at `t_pred_enroute`? | Audit Action Taken in Task 3 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **NOAA GHCNh (`noaa_temp_c`, `dew_point`, `humidity`, `wind`, `pres_wx`)** | `noaa_obs_time_utc` (`<= t_pred`) | Near-real-time METAR/SYNOP (subject to ~30–180 min station cadence) | **Only at origin** `<= t_pred_predep_utc` (not downstream stops) | **Yes** when re-joined strictly at `noaa_obs_time_utc <= prev_actual_departure_utc` (`0` negative-age rows) | Re-joined separately as `predep_noaa_*` (at origin) and `enroute_noaa_*` (`<= prev_act_dep_utc`). |
| **NOAA Direct `visibility_km`** | `noaa_obs_time_utc` | 97.3% missing in Oct–Dec 2026 | **No** (missing + downstream future) | **Unusable** (97.3% missing) | Kept separate; omitted from ML features. |
| **ERA5 Grid (`era5_temp_c`, `dewpoint`, `blh_m`, `cloud_cover`, `u10`, `v10`)** | `era5_time_utc` (`floor(t, 1h)`) | **~5-day lag** (ERA5T) + 12h assimilation window | **Only as retrospective upper bound** (`retro_sched_era5_*`) or origin `predep_era5_*` | **Retrospective research only** (`enroute_era5_*` aligned `<= t_pred_enroute_utc`, `0` negative-age rows) | Labeled explicitly as retrospective reanalysis; never presented as a live pre-departure forecast. |
| **Open-Meteo Live Forecast (`/v1/forecast`)** | `forecast_valid_time_utc` | `forecast_issue_time_utc` (`<= t_pred`) | **Yes in live deployment** (if `lead_hours > 0`) | **Yes in live deployment** (if `lead_hours > 0`) | Cannot backfill Oct–Dec 2026 historically without paid Professional Historical Forecast plan; snapshot collector built for future winter collection. |

---

## 4. Historical Feature Leakage Verification (Task 2)

All 7 checks were audited programmatically in [scripts/11_audit_prediction_time_and_leakage.py](scripts/11_audit_prediction_time_and_leakage.py) and [scripts/12_task3_experiments.py](scripts/12_task3_experiments.py):

1. **Historical averages use only earlier observations:** Verified. Every expanding statistic (`hist_target_mean`, `hist_target_std`, `hist_target_count`, `hist_prev_mean`, `causal_p10_run_min`) uses `np.searchsorted(sorted_actual_arrival_utc, t_pred_utc, side="left")`, strictly enforcing `prior.actual_arrival_utc < t_pred_utc`. Fixed the **3,675-row (31.58%)** multi-day run overlap present in Phase 2.
2. **Current journey outcomes never enter their own features:** Verified. Because `t_pred_predep_utc < scheduled_arrival_utc < actual_arrival_utc` and `t_pred_enroute_utc = prev_actual_departure_utc < actual_arrival_utc`, `side="left"` excludes the current observation and all unfinished runs.
3. **Train / validation / test remain strictly chronological:** Verified across 3 rolling-origin folds (`Fold 1`: Train `< Nov 8`, Val `Nov 8–15`, Test `Nov 16–23`; `Fold 2`: Train `< Nov 16`, Val `Nov 16–23`, Test `Nov 24–Dec 2`; `Fold 3`: Train `< Nov 24`, Val `Nov 24–Dec 2`, Test `Dec 3–12`).
4. **No future date enters earlier predictions:** Verified. Out-of-time validation and test splits never contribute rows back to earlier folds' historical indices (`actual_arrival_utc < t_pred_utc`).
5. **Preprocessing & feature selection fitted on training/validation only:** Verified. Tree models (`XGBoost`, `CatBoost`) use deterministic ID mappings (`train_id_num`, `from_station_id`, `to_station_id`) with zero target encoding; hyperparameter selection (`max_depth`, regularization, early stopping) uses **Validation MAE only**.
6. **Naive baseline strictly causal:** Verified. `1_naive_historical_avg` predicts `predep_hist_target_mean` (Use Case A) or `enroute_hist_target_mean` (Use Case B), both filtered by `prior.actual_arrival_utc < t_pred_utc`.
7. **No target-station `actual_arrival` or `actual_departure` used as input:** Verified. Operational features in Use Case B come strictly from **`from_station` (previous stop)** (`prev_dep_delay_min`, `prev_arr_delay_min`) and **`origin`** (`origin_dep_delay_min`); target-station `actual_arrival` and `actual_departure` are excluded from all feature lists.

---

## 5. Winter Forecast Snapshot Collection Plan (Task 5)

Because ERA5 has a ~5-day lag and Open-Meteo's Historical Forecast API is paid, FogGuard must archive **live forecast snapshots before departure** throughout winter 2026–2027.

Implemented prototype: [scripts/13_collect_forecast_snapshot.py](scripts/13_collect_forecast_snapshot.py) (verified live on 2026-12-18 at `04:34:02Z`, saving 240 rows across 5 corridor hubs).

### Required Forecast Snapshot Schema & Rules
- **Storage Isolation:** Store forecast snapshots under `data_cache/forecast_snapshots/forecast_snapshot_<YYYYMMDDTHHMMSSZ>.parquet` — **never overwrite or merge them into NOAA observation tables or ERA5 reanalysis tables**.
- **Required Columns (verified in prototype):**
  - `forecast_issue_time_utc` (exact UTC timestamp when the API snapshot was captured)
  - `forecast_valid_time_utc` and `forecast_valid_time_ist` (target hour the forecast applies to)
  - `lead_hours` (`(valid - issue) / 3600`; **only rows with `lead_hours > 0` are valid future forecasts** — prototype run confirmed Open-Meteo returns negative-lead hours back to `00:00Z` of the current day, which must be filtered out during joins)
  - `point_id`, `grid_lat`, `grid_lon`
  - `weather_source` (`open-meteo-forecast-api`), `weather_model` (`open-meteo_best_match`)
  - `temperature_c`, `dew_point_c`, `relative_humidity_pct`, `wind_speed_ms`, `visibility_m` (when genuinely returned by the model), `weather_code_wmo` (WMO code, e.g., `45` fog)
- **Operational Collection Cadence:** Run scheduled captures 4× daily (`00:30`, `06:30`, `12:30`, `18:30 IST`) across the 124 route grid cells so every train departure can join the latest snapshot with `forecast_issue_time_utc <= t_pred_utc` and `lead_hours > 0`.
