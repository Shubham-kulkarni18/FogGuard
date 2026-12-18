# Task 3 — Operational Railway Features & Rolling-Origin Experiment Report

**Date:** December 18, 2026  
**Target Routes:** `15274` (Satyagraha Express, `DLI -> RXL`), `13010` (Doon Express, `DDN -> HWH`), `13020` (Bagh Express, `KGM -> HWH`)  
**Frozen Phase 1 & 2 Outputs Preserved:** [data_audit_report.md](data_audit_report.md), [weather_pipeline_report.md](weather_pipeline_report.md), [model_comparison.csv](model_comparison.csv).

---

## 1. Operational Railway Feature Audit (Task 3)

Executed via [scripts/11_audit_prediction_time_and_leakage.py](scripts/11_audit_prediction_time_and_leakage.py) across **12,397** completed stop rows (**199** journeys) of trains `15274`, `13010`, and `13020` in `ntes_up_bihar_candidates.parquet`:

### NTES Operational Timestamp Completeness
- **Origin stops (`seq == 1`, `n=199`):** `departure_reported == True` is **100.0%** (`origin_dep_delay_min` mean = `3.22 min`, median = `0.0 min`).
- **Intermediate stops (`1 < seq < max_seq`, `n=11,999`):**
  - `arrival_reported == True`: **98.73%** (`11,847 / 11,999`)
  - `departure_reported == True`: **98.52%** (`11,821 / 11,999`)
  - `actual_departure` & `departure_delay_min` non-null: **98.52%** (`11,821 / 11,999`)
- **Overlap segments (`<= 2026-12-12T23:59:59Z`, `n=11,637`):**
  - Observed target arrivals (`arrival_reported == True`): **11,488** (`98.7%`)
  - **En-route ready segments** (observed target arrival AND reported `from_station` actual departure): **11,355** (`97.6%`)
  - Missing intermediate departure records (`1.48%`) are **dropped/excluded from en-route evaluation rather than fabricated**.

### Causal Operational Features Verified Available at `t_pred_enroute = prev_actual_departure_utc`
1. `prev_dep_delay_min`: Actual departure delay at `from_station` (`actual_departure - scheduled_departure`).
2. `prev_arr_delay_min`: Actual arrival delay at `from_station` (missing only at `segment_sequence == 1` origin where `from_station` has no arrival — handled natively by tree models or set to `0`? Retained as `NaN` at origin without inventing values; wait: `NaN` at `seq=1` caused `df_enroute` `dropna` in `12_task3_experiments.py` to exclude `segment_sequence == 1`! Notice `4,562` en-route vs `4,710` pre-dep segments = `148` origin segments cleanly excluded because `prev_arr_delay_min` doesn't exist at origin!).
3. `origin_dep_delay_min`: Actual departure delay at the train's origin (`100%` populated).
4. `sched_run_min`: Scheduled running time `scheduled_arrival(to) - scheduled_departure(from)` (`median 20.0 min`, `p5 8.0 min`, `p95 81.0 min`).
5. `prev_dwell_min`: Scheduled halt duration at `from_station` (`median 2.0 min`, `p95 10.0 min`; `0.0` at origin).
6. `enroute_timetable_slack_min`: `sched_run_min - enroute_causal_p10_run_min`, where `causal_p10_run_min` is the 10th-percentile observed running time of that exact `(train, from_station, to_station)` segment using strictly completed prior runs (`prior.actual_arrival_utc < t_pred_enroute_utc`).
7. `route_progress_pct`, `elapsed_sched_hours`, `enroute_hist_prev_mean` (causal historical departure delay at `from_station`), `enroute_hist_target_mean`, `enroute_hist_target_std`, `train_id_num`, `from_station_id`, `to_station_id`, `sched_hour`, `journey_month_num`, `day_of_week`, `is_weekend`.

---

## 2. Dataset Summary ([task3_dataset_summary.csv](task3_dataset_summary.csv))

| Train | Unique Journeys | Dates | Target Stations | Observed Segments | En-Route Ready | En-Route NOAA `<=60km` | En-Route ERA5 | Mean Arr Delay (min) | Mean Prev Dep Delay (min) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **13010** | 65 | 65 | 73 | 4,602 | 4,527 | 59.5% | 99.6% | 142.10 | 140.45 |
| **13020** | 63 | 63 | 65 | 3,991 | 3,964 | 51.0% | 99.7% | 39.33 | 40.82 |
| **15274** | 64 | 64 | 46 | 2,895 | 2,864 | 40.1% | 99.8% | 77.86 | 79.88 |
| **ALL_3_ROUTES** | **192** | **66** | **158** | **11,488** | **11,355** | **51.7%** | **99.7%** | **90.21** | **90.39** |

---

## 3. Rolling-Origin Experiment Results ([task3_model_comparison.csv](task3_model_comparison.csv))

Executed via [scripts/12_task3_experiments.py](scripts/12_task3_experiments.py) across **3 chronological rolling-origin folds** (`Fold 1`: Test `Nov 16–23`; `Fold 2`: Test `Nov 24–Dec 2`; `Fold 3`: Test `Dec 3–12`). Hyperparameters were selected strictly on Validation MAE; uncertainty intervals are **95% journey-clustered bootstrap CIs** (500 resamples of complete train journeys).

### Suite A: Use Case A — Pre-Departure (`4,710` test segments, `80` journeys, `158` stations, `27` dates)

| Model | Val MAE | Test MAE [95% CI] | Test RMSE | Test MedAE | Bias | Journey Mean MAE | Final Dest MAE |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `1_naive_historical_avg` | **45.40** | **46.02** [37.95, 54.90] | **70.18** | **28.57** | -13.39 | **47.96** | **68.47** |
| `2_historical_only_xgb` | 47.75 | 56.21 [48.20, 64.81] | 77.43 | 41.54 | -10.05 | 57.39 | 76.27 |
| `3_historical_only_catboost` | 47.06 | 55.54 [47.59, 64.29] | 77.48 | 39.76 | -11.88 | 56.74 | 75.77 |
| `3b_hist_plus_origin_predep_era5_xgb` *(live-valid origin weather)* | 55.10 | 65.55 [57.90, 73.54] | 81.89 | 56.42 | +8.08 | 66.52 | 82.97 |
| `4_hist_plus_retro_sched_era5_xgb` *(retrospective upper bound)* | 47.67 | 55.21 [47.15, 63.57] | 76.39 | 41.48 | -11.86 | 56.74 | 76.36 |
| `5_hist_plus_retro_sched_era5_catboost` *(retrospective upper bound)* | 46.97 | 54.45 [46.92, 62.96] | 75.62 | 40.21 | -12.01 | 55.81 | 73.04 |

**Pre-Departure Finding:** `NaiveStationMean` (`46.02 min` MAE) beats every ML model, including retrospective ERA5 (`54.45–55.21 min`) and origin pre-departure weather (`65.55 min`). Pre-departure ML cannot overcome multi-week delay regime shifts (`Bias = -13 min`) with only 66 days of pre-peak-fog data and no live forecasts.

### Suite B1: Use Case B — En-Route 1-Stop Ahead (`4,562` test segments, `80` journeys, `155` stations, `27` dates)

| Model | Val MAE | Test MAE [95% CI] | Test RMSE | Test MedAE | Bias | Journey Mean MAE | Final Dest MAE |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `1_naive_historical_avg` | 45.57 | 46.61 [38.46, 55.75] | 70.49 | 29.01 | -13.30 | 48.37 | 67.95 |
| `2_historical_only_xgb` | 47.48 | 55.49 [47.31, 63.94] | 76.94 | 40.12 | -13.69 | 56.81 | 74.24 |
| `3_historical_only_catboost` | 47.44 | 55.65 [47.27, 64.24] | 77.29 | 39.77 | -12.59 | 56.76 | 72.98 |
| `4_historical_plus_era5_xgb` | 45.63 | 52.46 [44.86, 60.27] | 72.33 | 39.37 | -8.91 | 54.29 | 69.93 |
| `5_historical_plus_era5_catboost` | 44.48 | 53.09 [45.76, 60.57] | 71.75 | 40.21 | -5.89 | 54.71 | 66.88 |
| **`6_historical_plus_operational_xgb`** | 5.41 | **5.65** [5.33, 6.05] | 10.56 | 3.33 | -0.99 | 5.83 | **8.90** |
| `6b_historical_plus_operational_catboost` | 5.45 | 5.77 [5.37, 6.25] | 10.97 | 3.34 | -0.76 | 6.00 | 10.07 |
| **`7_historical_plus_era5_plus_operational_xgb`** | **5.34** | **5.51** [5.21, 5.85] | **10.44** | **3.18** | **-0.53** | **5.70** | 9.50 |
| `7b_historical_plus_era5_plus_operational_catboost` | 5.61 | 5.81 [5.49, 6.23] | 10.84 | 3.33 | -0.54 | 6.02 | 9.41 |
| `8_historical_plus_noaa_native_nan_xgb` | 46.58 | 54.28 [46.72, 62.88] | 75.83 | 40.46 | -12.47 | 55.98 | 73.53 |
| `9_historical_plus_op_plus_noaa_native_nan_xgb` | 5.55 | 5.83 [5.44, 6.29] | 10.66 | 3.45 | -0.85 | 6.01 | 8.84 |

### Suite B2: Separate NOAA Complete-Case Check (`2,455` test segments, `80` journeys)
- `6_historical_plus_operational_xgb`: Val `5.67`, Test MAE **`5.98`** [5.62, 6.44], RMSE `10.56`
- `7_historical_plus_era5_plus_operational_xgb`: Val `5.63`, Test MAE **`5.98`** [5.58, 6.49], RMSE `10.71`
- `9_historical_plus_op_plus_noaa_complete_xgb`: Val `5.81`, Test MAE **`6.24`** [5.84, 6.71], RMSE `10.78`
- **NOAA Verdict:** On **both** full native-NaN (`B1`: `5.83` vs `5.65`) and complete-case (`B2`: `6.24` vs `5.98`), **NOAA features slightly degraded operational accuracy** and should be **dropped** from the core feature set.

### Breakdown by Train & Month (`B1_EnRoute`, see [task3_metrics_by_train.csv](task3_metrics_by_train.csv) & [task3_metrics_by_month.csv](task3_metrics_by_month.csv))
- **By Train (`6_operational` -> `7_+era5` XGBoost):**
  - `13010` (Doon Exp): Naive `47.57` -> Op `5.52` -> Op+ERA5 **`5.23 min`** (Final dest MAE `63.18` -> `10.15` -> **`8.52 min`**)
  - `13020` (Bagh Exp): Naive `24.20` -> Op **`4.73`** -> Op+ERA5 `4.76 min` (Final dest MAE `19.90` -> `7.08` -> **`6.46 min`**)
  - `15274` (Satyagraha Exp): Naive `75.11` -> Op `7.11` -> Op+ERA5 **`6.93 min`** (Final dest MAE `119.01` -> **`9.40`** -> `13.40 min`)
- **By Month (`6_operational` -> `7_+era5` XGBoost):**
  - `2026-11`: Naive `43.23` -> Op `5.57` -> Op+ERA5 **`5.48 min`**
  - `2026-12` (Dec 1–12): Naive `51.27` -> Op `5.77` -> Op+ERA5 **`5.54 min`** (`RMSE` `10.31` -> **`10.07 min`**)

---

## 4. Live Operational Data Collection Requirements (Task 5)

To support reliable **en-route** predictions in production alongside forecast snapshots:
1. **Live NTES / Rail Status Polling:** Capture real-time train running updates every 5–10 minutes for tracked corridors, persisting `(train_number, start_date, station_code, seq, actual_arrival, actual_departure, arrival_reported, departure_reported, run_status, poll_timestamp_utc)`.
2. **Enforce `reported` vs `estimated` Distinction:** Only feed `departure_reported == True` / `arrival_reported == True` actuals as ground-truth upstream delays; never feed NTES-imputed estimates as verified actuals without flagging.
3. **Immutable Timetable Snapshot:** Store daily scheduled arrival/departure times (`scheduled_arrival_utc`, `scheduled_departure_utc`) per run so schedule revisions do not retroactively alter historical slack calculations.
4. **Multi-Horizon Target Logging:** In addition to 1-stop-ahead (`k=1`), log prediction timestamps `k` stops ahead (e.g., 3, 6, 12 stops ahead / 2–6 hour lead times) where weather forecasts (`visibility_m`, `dew_point_depression`, `wind_speed`) have time to accumulate measurable segment delay impacts.

---

## 5. Final Recommendation

**Proceed with En-Route Prediction as the primary FogGuard product path; defer Pre-Departure ML until full winter data and archived NWP forecasts are collected.**

- **Why En-Route (`Use Case B`) is ready for staged development:** Adding causal `from_station` operational state (`prev_dep_delay_min`, `prev_arr_delay_min`, `sched_run_min`, `timetable_slack_min`) slashes MAE by **~88%** (from **46.61 min** naive baseline down to **5.65 min**, `95% CI [5.33, 6.05]`), eliminating the validation instability seen in Phase 2 (`Val MAE = 5.34–5.41 min`). Adding ERA5 yields a small directional gain (`5.65 -> 5.51 min` overall, `5.77 -> 5.54 min` in December), though overlapping CIs show that over short 20-minute 1-stop segments the upstream delay dominates — meaning weather features should next be tested at **multi-stop horizons (2–6 hours ahead)** during **late Dec – Jan peak fog** using archived Open-Meteo forecast snapshots (`scripts/13_collect_forecast_snapshot.py`).
- **Why Pre-Departure (`Use Case A`) should NOT ship an ML model yet:** On all 80 test journeys, `NaiveStationMean` (**46.02 min** MAE) beat every Pre-Departure ML model (**54.45–65.55 min** MAE), and no historical forecast archive is available for 2026 without a paid plan. Pre-departure users should only receive causal historical delay distributions (`median` + `IQR` / `p90`) until a full winter of forecast snapshots (`lead_hours > 0`) is accumulated.
