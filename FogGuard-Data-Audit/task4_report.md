# FogGuard Task 4 Report — Fair Benchmarking, Multi-Horizon Prediction & Weather Forecast Readiness

**Date:** December 18, 2026  
**Scope:** Fair operational baseline comparisons, origin-segment missingness fix, causal multi-horizon prediction (`H1`, `H3`, `H6`, `H12`), retrospective ERA5 vs NOAA vs archived forecast evaluation, and reliable 124-cell forecast snapshot scheduling.  
**Preserved Prior Outputs:** [data_audit_report.md](data_audit_report.md) (Phase 1), [weather_pipeline_report.md](weather_pipeline_report.md) (Phase 2), [task3_prediction_time_audit.md](task3_prediction_time_audit.md), and [task3_operational_features_report.md](task3_operational_features_report.md) (Task 3) remain untouched.

---

## Executive Summary

1. **Historical Segment-Adjusted Persistence Beats ML Across All Horizons (`H1`, `H3`, `H6`, `H12`):**  
   Evaluating all operational models on identical chronological rolling-origin test records revealed that **`2_hist_segment_adj_persistence`** (`curr_dep_delay_min + causal_median_delta`) outperforms `Persistence`, `Ridge`, `XGBoost`, and `CatBoost` at every horizon:
   - **H1:** `4.53 min` MAE vs `Persistence 9.00` (**-4.47 min**, 95% paired CI `[-4.81, -4.12]`, `49.68%` gain; vs `Ridge 5.14`, `XGBoost 5.47`, `CatBoost 5.59`).
   - **H3:** `11.87 min` MAE vs `Persistence 18.25` (**-6.38 min**, `[-7.00, -5.78]`, `34.95%` gain; vs `Ridge 12.79`, `XGBoost 13.09`).
   - **H6:** `18.66 min` MAE vs `Persistence 27.87` (**-9.20 min**, `[-10.33, -8.23]`, `33.03%` gain; vs `Ridge 20.14`, `CatBoost 20.23`, `XGBoost 20.79`).
   - **H12:** `30.65 min` MAE vs `Persistence 42.39` (**-11.74 min**, `[-14.72, -8.79]`, `27.69%` gain; vs `Ridge 32.35`, `CatBoost 32.42`, `XGBoost 34.00`).
2. **Origin-Segment Fix Restored Coverage Without Fabricating Data:** Retaining origin segments (`is_origin_segment=1`, keeping `curr_arr_delay_min` as `NaN`) added **+89 test rows** (`4,562 -> 4,651`) and expanded H1 coverage from 155 to 158 target stations with minimal metric shift (`4.47 -> 4.53 min` MAE).
3. **Why Weather Didn't Win Overall — Yet Shows Clear Signal During `H12` Fog/Mist (`FG/BR`):**  
   Across all records, adding retrospective ERA5 or observed NOAA features yielded little or no gain over `Operational-Only XGBoost` and remained behind `Hist-Adjusted Persistence`. However, stratifying `H12` by observed NOAA `FG/BR` weather revealed a sharp physical regime shift: during **`FG/BR` fog/mist (`n=342`)**, persistence error doubled to **`64.17 min` MAE (`bias = -58.01 min`)**, and adding retrospective ERA5 cut XGBoost MAE by **`-3.41 min`** (`46.67 -> 43.26 min`, RMSE `64.43 -> 61.12 min`) while NOAA cut it by **`-1.95 min`** (`44.72 min`).
4. **Live Forecast Archive Gap:** No historical forecast snapshots overlap the `2026-10-08 .. 2026-12-12` NTES dataset (`0` matched rows). The upgraded collector ([scripts/15_collect_forecast_snapshot_v2.py](scripts/15_collect_forecast_snapshot_v2.py)) successfully captured **124/124** corridor grid cells (`5,952` rows, `5,332` with `lead_hours > 0`, `0` duplicates, `100%` visibility/temp) and is ready for scheduled winter archiving.

---

## 1. Part A & Part B — Fair Operational Baselines & Origin-Segment Fix

Executed via [scripts/14_build_task4_multihorizon_dataset.py](scripts/14_build_task4_multihorizon_dataset.py) and [scripts/16_task4_experiments.py](scripts/16_task4_experiments.py) across 3 rolling-origin folds (`Nov 16–23`, `Nov 24–Dec 2`, `Dec 3–12`). Full table: [task4_baseline_comparison.csv](task4_baseline_comparison.csv).

### Origin-Segment Fix Impact at H1 (`80` journeys, `27` test dates, `3` trains)

| Suite | Model | Test Rows | Stations | Val MAE | Test MAE [95% CI] | Test RMSE | MedAE | Bias | MAE Diff vs Persistence [95% Paired CI] |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `H1_before_origin_fix` | `1_persistence` | 4,562 | 155 | 8.91 | 8.95 [8.53, 9.44] | 16.20 | 4.00 | +0.48 | 0.00 |
| `H1_before_origin_fix` | **`2_hist_segment_adj_persistence`** | 4,562 | 155 | **4.51** | **4.47** [4.23, 4.72] | 9.84 | **2.00** | -1.90 | **-4.48** [-4.82, -4.13] (`50.05%`) |
| `H1_before_origin_fix` | `3_ridge_operational` | 4,562 | 155 | 4.98 | 5.08 [4.86, 5.33] | **9.65** | 3.09 | +0.49 | -3.87 [-4.24, -3.49] (`43.22%`) |
| `H1_before_origin_fix` | `4_xgboost_operational` | 4,562 | 155 | 5.17 | 5.42 [5.12, 5.78] | 10.33 | 3.13 | -0.64 | -3.54 [-3.85, -3.21] (`39.51%`) |
| `H1_after_origin_fix` | `1_persistence` | 4,651 | 158 | 8.96 | 9.00 [8.60, 9.47] | 16.41 | 4.00 | +0.27 | 0.00 |
| `H1_after_origin_fix` | **`2_hist_segment_adj_persistence`** | 4,651 | 158 | **4.53** | **4.53** [4.30, 4.80] | 10.19 | **2.00** | -1.88 | **-4.47** [-4.81, -4.12] (`49.68%`) |
| `H1_after_origin_fix` | `3_ridge_operational` | 4,651 | 158 | 5.02 | 5.14 [4.90, 5.42] | **9.94** | 3.04 | +0.53 | -3.86 [-4.23, -3.50] (`42.90%`) |
| `H1_after_origin_fix` | `4_xgboost_operational` | 4,651 | 158 | 5.19 | 5.47 [5.15, 5.86] | 10.65 | 3.07 | -0.64 | -3.53 [-3.85, -3.22] (`39.24%`) |
| `H1_after_origin_fix` | `5_catboost_operational` | 4,651 | 158 | 5.42 | 5.59 [5.29, 5.96] | 10.79 | 3.24 | -0.69 | -3.42 [-3.70, -3.10] (`37.95%`) |

**Why `2_hist_segment_adj_persistence` and `Ridge` Beat Tree Models:**  
Next-station delay follows an additive physical identity (`target_delay ≈ curr_dep_delay + segment_recovery_delta`). Standard decision trees split `curr_dep_delay_min` into step-function leaves and lose precision at tail values, whereas `hist_segment_adj_persistence` preserves slope `1.0` and applies a causal L1-optimal median segment shift (`prior.actual_arrival_utc < t_pred_utc`), and `Ridge` preserves linear additivity (`RMSE = 9.94` vs `10.65`).

---

## 2. Part C — Multi-Horizon Prediction (`H1`, `H3`, `H6`, `H12`)

Every prediction is anchored at `t_pred_utc = curr_station.actual_departure_utc`, using **zero** intermediate station actuals between `curr_station` and `target_station`.

### Supervised Dataset Counts & Exclusions (`scripts/14_build_task4_multihorizon_dataset.py`)

| Horizon | Total Pairs | Excluded: Outside Overlap (`> Dec 12`) | Excluded: Missing `curr_dep` | Excluded: Unreported `target_arr` | Kept Supervised | Origin Segments Retained |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **H1** | 12,198 | 561 | 169 | 113 | **11,355** | 190 |
| **H3** | 11,800 | 547 | 161 | 120 | **10,972** | 189 |
| **H6** | 11,203 | 526 | 145 | 120 | **10,412** | 192 |
| **H12** | 10,009 | 482 | 128 | 116 | **9,283** | 188 |

### Multi-Horizon Model Comparison ([task4_multihorizon_model_comparison.csv](task4_multihorizon_model_comparison.csv) & [task4_metrics_by_horizon.csv](task4_metrics_by_horizon.csv))

| Horizon | `n_test` (`journeys`) | `1_persistence` MAE | **`2_hist_seg_adj_pers`** MAE [Diff CI vs Pers] | `3_ridge_op` MAE | `4_xgb_op` MAE | `5_catboost_op` MAE | `6_xgb_op+retroERA5`* MAE | `7_cb_op+retroERA5`* MAE |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **H1** | 4,651 (80) | 9.00 | **4.53** [-4.81, -4.12] | 5.14 | 5.47 | 5.59 | 5.53 | 5.95 |
| **H3** | 4,012 (80) | 18.25 | **11.87** [-7.00, -5.78] | 12.79 | 13.09 | 13.22 | 13.02 | 13.24 |
| **H6** | 2,898 (79) | 27.87 | **18.66** [-10.33, -8.23] | 20.14 | 20.79 | 20.23 | 21.25 | 20.84 |
| **H12** | 1,972 (79) | 42.39 | **30.65** [-14.72, -8.79] | 32.35 | 34.00 | 32.42 | 33.22 | 32.46 |

*\*Models 6 & 7 use retrospective ERA5 reanalysis for research benchmarking only — not live forecasts.*

### Breakdown by Train ([task4_metrics_by_train.csv](task4_metrics_by_train.csv))
- **Train `13010` (Doon Express):** `2_hist_segment_adj_persistence` wins all 4 horizons (`H1: 4.32`, `H3: 10.52`, `H6: 18.10`, `H12: 28.40 min` vs `XGBoost 5.45 / 12.36 / 22.17 / 36.55`).
- **Train `13020` (Bagh Express):** Lowest overall delays; `2_hist_segment_adj_persistence` wins `H1` (`4.25`), while `CatBoost/XGBoost` outperform at `H6` (`15.00` vs `15.69`) and `H12` (`21.49` vs `24.47 min`).
- **Train `15274` (Satyagraha Express):** Highest delay volatility; `2_hist_segment_adj_persistence` wins all 4 horizons (`H1: 5.23`, `H3: 16.07`, `H6: 24.59`, `H12: 44.13 min`), cutting Persistence (`12.07 / 25.80 / 40.84 / 54.68`) by up to `56.7%`.

---

## 3. Part D & Part F — Weather Forecast & Fog/Mist Stratification ([task4_weather_comparison.csv](task4_weather_comparison.csv))

1. **Archived Forecast Snapshots (`data_cache/forecast_snapshots/`):**  
   Checked dynamically during dataset construction: the archive contains snapshots starting **`2026-12-18T04:34:02Z`**, whereas the historical NTES + ERA5 overlap ends **`2026-12-12`**. Therefore **`0` genuine forecast-matched rows** exist for Oct–Dec 12 (`5_operational_plus_archived_forecast_unavailable` recorded transparently without fabricating forecasts).
2. **Full-Set Weather Comparison (XGBoost):**  
   Adding `retro_era5` or `noaa` (native `NaN`) changed XGBoost MAE by `< 0.8 min` (`H1`: `5.47` vs `5.53`/`5.49`; `H3`: `13.09` vs `13.02`/`12.88`; `H6`: `20.79` vs `21.25`/`20.69`; `H12`: `34.00` vs `33.22`/`33.99`), remaining behind `2_hist_segment_adj_persistence`.
3. **Fog/Mist (`FG/BR`) vs Non-Fog Stratification (NOAA Complete-Case Subset):**

| Horizon | Weather Regime (`NOAA pres_wx`) | `n_test` (`journeys`) | `1_persistence` MAE (Bias) | `2_op_only_xgb` MAE | `3_op+retroERA5_xgb` MAE | `4_op+NOAA_xgb` MAE |
| :---: | :--- | :---: | :---: | :---: | :---: | :---: |
| **H1** | `FG/BR` Fog/Mist | 674 (79) | 8.85 (-0.47) | **5.54** | 5.70 | 5.67 |
| **H1** | Non-Fog | 1,840 (79) | 9.53 (+0.59) | **6.15** | 6.31 | 6.28 |
| **H6** | `FG/BR` Fog/Mist | 352 (76) | 36.45 (-19.45) | **27.39** | 27.63 | 28.48 |
| **H6** | Non-Fog | 938 (77) | 26.34 (-10.49) | **23.46** | 23.74 | 24.22 |
| **H12** | **`FG/BR` Fog/Mist** | **342 (73)** | **64.17 (-58.01)** | 46.67 (-25.23) | **43.26 (-20.91)** | **44.72 (-24.46)** |
| **H12** | Non-Fog | 444 (72) | **28.65 (-11.26)** | 34.33 (+2.86) | 33.60 (+2.27) | 33.17 (+1.51) |

**Physical Interpretation:** Over short `H1`–`H6` horizons, weather adds no measurable signal over operational state. At **`H12` (~8–12 hours ahead)** during actual fog/mist (`FG/BR`), train delays escalate sharply (**-58.01 min** persistence bias), and atmospheric state (`RetroERA5`: **-3.41 min**, `NOAA`: **-1.95 min** vs `Op-Only XGB`) begins capturing fog-induced slowdown — confirming that **long-horizon (`H12+`) peak-winter fog** is where weather forecasts matter.

---

## 4. Part E — Forecast Collection Reliability ([task4_forecast_collection_health.csv](task4_forecast_collection_health.csv))

[scripts/15_collect_forecast_snapshot_v2.py](scripts/15_collect_forecast_snapshot_v2.py) upgrades the collector to:
- Deduplicate all **124** `0.25°` corridor grid cells across stops & midpoints of `15274`, `13010`, and `13020`.
- Batch queries (`25` cells/call) with 3-attempt exponential-backoff retry and log succeeded/failed cells.
- Enforce immutable timestamped Parquet outputs (`FileExistsError` guard against overwrites) and duplicate-row checks.
- Preserve `forecast_issue_time_utc`, `forecast_valid_time_utc`, `lead_hours`, `is_future_forecast`, `weather_source`, `weather_model`, and `units_json`.
- **Verified Run (`2026-12-18T04:44:47Z`):** `124/124` cells succeeded, `0` failed, `5,952` rows (`5,332` with `lead_hours > 0`), `0` duplicates, `100.0%` visibility and temperature non-null.

*(See [README.md](README.md) for Windows Task Scheduler commands at `00:30`, `06:30`, `12:30`, and `18:30 IST`.)*

---

## 5. Part G — Direct Answers to the 7 Decision Questions

1. **Does XGBoost improve on simple delay persistence?**  
   **Yes, strongly.** Paired journey-clustered 95% CIs show `4_xgboost_operational` beats `1_persistence` at every horizon: `H1` **-3.53 min** (`[-3.85, -3.22]`), `H3` **-5.17 min** (`[-5.85, -4.53]`), `H6` **-7.08 min** (`[-8.48, -5.77]`), and `H12` **-8.39 min** (`[-11.50, -4.98]`).
2. **Does a historical segment-recovery baseline perform better than XGBoost?**  
   **Yes.** `2_hist_segment_adj_persistence` beats `XGBoost` (and `CatBoost` and `Ridge`) at **all 4 horizons**: `H1` (`4.53` vs `5.47`), `H3` (`11.87` vs `13.09`), `H6` (`18.66` vs `20.79`), and `H12` (`30.65` vs `34.00`).
3. **Which prediction horizon is most reliable?**  
   **H1** is the most accurate (`4.53 min` MAE, `2.00 min` MedAE), while **H3 (`11.87 min`) and H6 (`18.66 min`)** offer the best practical balance between multi-hour lead time (for missed-connection alerts) and low error.
4. **Does forecast weather add measurable value at H3, H6 or H12?**  
   **Unverified for live forecasts (`0` overlapping archived snapshots)**; using retrospective ERA5 as a proxy, it did **not** beat `2_hist_segment_adj_persistence` overall at `H3`, `H6`, or `H12` (`XGBoost` + ERA5 improved `H12` over `Op-Only XGB` by `-0.78 min` on the full set and `-1.89 min` on the NOAA subset, still behind `30.65 min` segment-adjusted persistence).
5. **Does weather improve predictions during fog/mist periods?**  
   **Yes at H12, not at H1/H6.** During observed `FG/BR` fog/mist at `H12`, `RetroERA5` reduced XGBoost MAE by **`-3.41 min`** (`46.67 -> 43.26`) and `NOAA` reduced it by **`-1.95 min`** (`44.72`), whereas during non-fog `H12` weather models underperformed persistence.
6. **Does one model generalize across all three trains?**  
   **Partially.** `2_hist_segment_adj_persistence` generalizes best overall across `13010`, `13020`, and `15274`, while absolute error varies ~2× by route (`13020` is easiest; `15274` has the highest variance), and `XGBoost/CatBoost` beat `2_hist_segment_adj_persistence` on `13020` at `H6`/`H12`.
7. **Is there enough data for a credible model or do we need more collection?**  
   **Enough for a credible operational en-route baseline (`2_hist_segment_adj_persistence` / `Ridge`), NOT yet enough for a weather-aware ML model.** We need full Jan–Feb 2027 peak-fog NTES runs paired with continuous archived forecast snapshots (`15_collect_forecast_snapshot_v2.py`).

---

## 6. Final Recommendation for FogGuard's First Staged Prototype

- **Recommended Model:** **`2_hist_segment_adj_persistence`** (`curr_dep_delay_min + causal_median_delta`, or **`Ridge`** with `curr_dep_delay_min` + `hist_horizon_delta_median` + `horizon_timetable_slack_min` — alternatively an **offset-boosted residual tree** predicting `target_arr_delay - curr_dep_delay` rather than raw delay so linear persistence isn't distorted by tree leaves!).
- **Recommended Horizons:** **En-route `H1`–`H6` (`1` to `6` stops ahead)** for the first staged prototype (`4.53` to `18.66 min` MAE), expanding to `H12+` with forecast weather once January 2027 fog & forecast snapshots are collected.
- **Keep Weather Disabled in v1 Inference ML:** Display live Open-Meteo visibility/fog conditions as **advisory context** in the UI rather than feeding weather into delay regression until archived peak-winter forecast validation proves a positive gain over `2_hist_segment_adj_persistence`.
