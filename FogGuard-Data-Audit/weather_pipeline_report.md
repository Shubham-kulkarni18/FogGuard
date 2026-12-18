# FogGuard Weather Pipeline & Second ML Experiment Report

**Date:** December 18, 2026  
**Scope:** Improving the FogGuard weather-data pipeline for top North India corridors (`15274` Satyagraha Express, `13010` Doon Express, `13020` Bagh Express) using Copernicus ERA5 single-level reanalysis and NOAA GHCNh present-weather codes (`pres_wx_MW1`), followed by a fair chronological ML comparison.  
**Initial Audit Preserved:** See [data_audit_report.md](data_audit_report.md) for the untouched Phase 1 audit.

---

## Executive Summary

1. **Direct Copernicus CDS API Status:** Probing `cds.climate.copernicus.eu` confirmed all 6 target variables exist in `reanalysis-era5-single-levels` (temporal extent `1940-01-01` to `2026-12-12 UTC`, license `CC-BY-4.0`) and confirmed **direct horizontal visibility is absent**. Direct CDS NetCDF download could not execute on this machine because `~/.cdsapirc`, `CDSAPI_KEY`, and `cdsapi` are unavailable. A ready-to-run template ([scripts/cds_era5_download_template.py](scripts/cds_era5_download_template.py)) and setup instructions ([README.md](README.md)) are provided.
2. **Credential-Free ERA5 Access:** Using Open-Meteo's Historical Weather Archive API (`archive-api.open-meteo.com/v1/archive?models=era5`, CC-BY-4.0 — distinct from the paid Historical Forecast API), we retrieved **real 0.25° gridded ERA5 hourly reanalysis** for all **124** route/midpoint grid cells covering `2026-10-08 00:00Z` through `2026-12-12 23:00Z` (`196,416` valid hourly rows, 0 missing values inside the ERA5 window).
3. **NOAA GHCNh Present-Weather (`pres_wx_MW1`) Discovery:** While numeric `visibility_km` remains 97.3% missing in Oct–Dec 2026, `pres_wx_MW1` is populated on **50.3%** of observations (`19,170 / 38,110` rows across 44 stations) and captures **1,471+ fog events** (`FG:12`, `FG:45`, `FG:42`, `FG:44`, etc.), **3,483 mist events** (`BR:10`), and **12,855 haze events** (`HZ:05`). Strict QC removed **285** invalid `relative_humidity` values (up to `6121%`), **242** rows where `dew_point > temperature + 0.5°C`, **2** out-of-range temperatures (`-29.6°C`), and **2** out-of-range dew points (`86°C`).
4. **Improved Multi-Route Join (`15274`, `13010`, `13020`):** Matching segment midpoints to the nearest suitable NOAA station within **60 km** (`<= 180 min` prior to `scheduled_arrival`) raised NOAA thermodynamic coverage from **39.4% to 53.0%** overall (**65.0%** on `13010`, **49.7%** on `13020`, **38.3%** on `15274`) and captured **301 fog** and **1,283 mist** events, while ERA5 achieved **99.8%** coverage (`11,612 / 11,637` overlap segments).
5. **Second ML Experiment Verdict:** On identical chronological test records (`2026-11-30` to `2026-12-12`), **NOAA alone did not improve predictions** over `Historical-only`, whereas **ERA5 reduced early-December Test MAE by 1.2 to 3.2 minutes** (`XGBoost 46.70` vs `48.50–49.89 min` on `n=2,153`; `CatBoost 45.79` vs `47.02–48.17 min` on `n=1,160`). However, **on the late-November Validation split, `NaiveStationMean` (`46.17` / `39.78 min`) beat every ML model**, and Oct–Dec 12 still excludes peak Jan fog. **Verdict: ERA5 is verified as a viable weather backbone, but FogGuard does NOT yet have enough peak-winter data or real-time run-state features to justify deploying a production weather-aware delay model.**

---

## 1. ERA5 Data Investigation (Task 1)

Executed via [scripts/07_era5_cds_probe_and_fetch.py](scripts/07_era5_cds_probe_and_fetch.py):

### Copernicus CDS Verification
- **Catalogue Endpoint:** `https://cds.climate.copernicus.eu/api/catalogue/v1/collections/reanalysis-era5-single-levels` returned HTTP `200`.
- **Extent & License:** `1940-01-01T00:00:00+00:00` to `2026-12-12T00:00:00+00:00` (ERA5T near-real-time ~5-day lag), license `CC-BY-4.0`.
- **Visibility Check:** Inspecting the live CDS `form.json` schema confirmed **`visibility` is NOT present** in `reanalysis-era5-single-levels`. ERA5 does **not** provide direct horizontal visibility.
- **Credentials Check:** `~/.cdsapirc` = `False`, `CDSAPI_KEY` env = `False`, `cdsapi` package installed = `False`. Direct CDS NetCDF download was therefore skipped cleanly without fabricating data, and [scripts/cds_era5_download_template.py](scripts/cds_era5_download_template.py) was created for authenticated runs.

### Verified Target Variables & Unit Conversions

| CDS Variable Name | CDS Native Unit | Open-Meteo `models=era5` Unit | Pipeline Normalized Unit | Fog / Delay Physical Role |
| :--- | :--- | :--- | :--- | :--- |
| `2m_temperature` | `K` | `°C` | `era5_temp_c` (`°C`) | Near-surface air temperature |
| `2m_dewpoint_temperature` | `K` | `°C` | `era5_dewpoint_c` (`°C`) | Moisture content; yields `era5_dewpoint_depression_c = T - Td` (fog risk when `< 2°C`) and Magnus `era5_rh_pct` |
| `boundary_layer_height` | `m` | `m` | `era5_blh_m` (`m`) | Shallow boundary layers (`< 200 m`) trap radiation fog and pollutants in the Indo-Gangetic Plain |
| `total_cloud_cover` | `0–1` fraction | `%` | `era5_total_cloud_cover` (`0–1`) | Clear winter skies (low cloud cover) drive overnight radiative cooling |
| `10m_u_component_of_wind` | `m s**-1` | `km/h` | `era5_u10_ms` (`m/s`, `/ 3.6`) | Eastward wind component |
| `10m_v_component_of_wind` | `m s**-1` | `km/h` | `era5_v10_ms` (`m/s`, `/ 3.6`) | Northward wind component; yields `era5_wind_speed_ms = hypot(u, v)` (calm winds `< 2 m/s` favor persistent fog) |

### Credential-Free ERA5 0.25° Grid Retrieval
- Queried `https://archive-api.open-meteo.com/v1/archive` with `models=era5` across **124** unique `0.25° × 0.25°` grid cells snapped to all stops and segment midpoints of trains `15274`, `13010`, and `13020`.
- Returned **208,320** total hourly rows (`2026-10-08` to `2026-12-16`), of which **196,416** rows (`2026-10-08 00:00 UTC` to `2026-12-12 23:00 UTC`) are valid with **0 missing values** across all 6 ERA5 variables.

---

## 2. NOAA GHCNh Present-Weather & QC Audit (Task 2)

Executed via [scripts/08_audit_noaa_pres_wx.py](scripts/08_audit_noaa_pres_wx.py) across the **44** active 2026 stations within 60 km of the 3 routes (`184,592` full-year rows; `38,110` Oct 8 – Dec 16 rows):

### `pres_wx_MW1` Encoding & Availability
- GHCNh encodes WMO/METAR present-weather tokens as `<ABBR>:<WMO_CODE>` in `pres_wx_MW1` (`19,170` non-null rows in Oct–Dec 2026 across 35 of 44 stations; `pres_wx_AU1`/`AW1` also present on `22,711` rows).
- **Fog (`FG`, `noaa_pres_wx_fog_flag`):** Encoded as `FG:12` (shallow fog, 837), `FG:45` (fog sky invisible, 481), `FG:42` (fog thinning, 51), `FG:44` (fog unchanging, 38), `FG:46` (30), `FG:11` (patchy shallow fog, 26), `FG:47` (8) — **26 stations** recorded fog events in Oct–Dec 2026 (e.g., Gaya 267, Gorakhpur 221, Patna 204, Delhi Safdarjung 189, Varanasi 162, Lucknow 113).
- **Mist (`BR`, `noaa_pres_wx_mist_flag`):** Encoded as `BR:10` (3,483 rows in Oct–Dec 2026).
- **Haze (`HZ`, `noaa_pres_wx_haze_flag`):** Encoded as `HZ:05` (12,855 rows in Oct–Dec 2026).
- **Strict Separation:** Direct numeric `noaa_visibility_km` (from `visibility`, 2.7% available) is stored in its own column and **never conflated** with `pres_wx_MW1` categorical flags or ERA5 thermodynamic proxies.

### Physical Quality Control & Timezones
- **Anomalies nulled out (never fabricated):**
  - `relative_humidity` outside `[0, 100]%`: **285** rows (e.g. `429%`, `6121%`).
  - `dew_point > temperature + 0.5°C` (impossible supersaturation): **242** rows.
  - `temperature` outside `[-10, 55]°C`: **2** rows (`-29.6°C`).
  - `dew_point` outside `[-20, 45]°C`: **2** rows (`86°C`).
  - `wind_speed` outside `[0, 60] m/s` & `visibility` outside `[0, 100] km`: **0** rows.
  - Duplicate `(station, dt_utc)` timestamps: **0** rows.
- **Timezone alignment:** All NOAA `DATE` timestamps are parsed as **UTC** and explicitly converted to **`Asia/Kolkata` (`+05:30`)**, matching NTES schedule/actual timestamps (`ISO-8601` strings preserved in both UTC and IST).

---

## 3. Multi-Route Join & Coverage Analysis (Tasks 3 & 4)

Executed via [scripts/09_build_improved_join_and_quality.py](scripts/09_build_improved_join_and_quality.py) across completed NTES runs of trains **`15274`**, **`13010`**, and **`13020`** (`12,198` total segments; **`11,637`** segments in the `<= 2026-12-12T23:59:59Z` weather overlap window; `0` duplicate segment keys):

- **Coordinate alignment:** All 47 stops of `15274` and 66 stops of `13020` resolve directly in `stations.json`. On `13010`, 2 renamed junctions (`AYC -> FD`, `DDU -> MGS`) were mapped via verified station aliases, and `YNRK` (Yog Nagari Rishikesh) fell back to the valid endpoint (`to_station`/`from_station`) rather than inventing coordinates. Result: **0 `missing_coords` rows**.
- **Nearest Suitable NOAA Logic:** Rather than matching to a dead/900-min SYNOP station or silently matching >60 km away, each segment midpoint queries all active NOAA stations within **60 km** and selects the **closest station that actually has a valid `temp_c` reading within `[scheduled_arrival - 180 min, scheduled_arrival]`**. Segments with no valid observation within 60 km remain `NaN`.

### Route-Level Coverage (`weather_coverage_by_route.csv`, overlap `<= 2026-12-12`)

| Train | Overlap Segments | Observed Arrivals | NOAA `<=10 km` | NOAA `<=25 km` | NOAA `<=40 km` | NOAA `<=60 km` | NOAA Direct `vis_km` | NOAA `pres_wx` (`FG`/`BR` events) | ERA5 Grid (`0.25°`) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **13010** (Doon Exp) | 4,685 | 4,602 | 6.0% | 25.9% | 43.9% | **65.0%** | 3.3% | 43.0% (`99` FG / `713` BR) | **99.7%** |
| **13020** (Bagh Exp) | 4,032 | 3,991 | 2.3% | 21.8% | 33.2% | **49.7%** | 2.2% | 30.5% (`119` FG / `347` BR) | **99.8%** |
| **15274** (Satyagraha Exp) | 2,920 | 2,895 | 0.0% | 10.4% | 23.8% | **38.3%** | 2.4% | 26.8% (`83` FG / `223` BR) | **100.0%** |
| **ALL 3 ROUTES** | **11,637** | **11,488** | **3.2%** | **20.6%** | **35.2%** | **53.0%** | **2.7%** | **34.6% (`301` FG / `1,283` BR)** | **99.8%** |

### Month-Level Coverage (`weather_coverage_by_month.csv`, `ALL_3_ROUTES`)

| Month | Overlap Segments | NOAA `<=60 km` | NOAA `pres_wx` Reported | NOAA Fog (`FG`) Events | NOAA Mist (`BR`) Events | NOAA Direct `vis_km` | ERA5 Grid Coverage |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **2026-10** | 4,121 | 55.9% | 34.5% | 5 | 499 | 1.7% | 99.4% (`25` rows fell on `2026-10-07 UTC` before fetch start) |
| **2026-11** | 5,520 | 50.2% | 33.3% | 186 | 601 | 3.4% | 100.0% |
| **2026-12** (1–12) | 1,996 | 54.8% | 38.4% | 110 | 183 | 3.0% | 100.0% |

### Missing-Value & Leakage Verification (Overlap Window `n=11,637`)
- **Missing counts:** `noaa_temp_c` 5,471 (47.01%), `noaa_dew_point_c` 5,487 (47.15%), `noaa_humidity_pct` 5,491 (47.19%), `noaa_wind_speed_ms` 8,181 (70.30%), `noaa_pres_wx_code` 7,611 (65.40%), `noaa_visibility_km` 11,321 (97.28%); `era5_*` 25 rows (0.21%, all at the `2026-10-07 UTC` start boundary).
- **Zero future leakage verified:** `noaa_weather_age_min < 0` count = **0**; `era5_age_min < 0` count = **0**.
- **Prediction-time feature availability:**
  - *Short-horizon segment prediction (just before `scheduled_arrival`):* NOAA observations with `noaa_obs_time_utc <= scheduled_arrival_utc` and ERA5 hour `floor(scheduled_arrival_utc, '1h')` are observed/causal. However, in **live** production inference, historical ERA5 reanalysis has a ~5-day lag (`2026-12-12` cutoff on `2026-12-18`), so live inference must substitute **NWP forecasts** (e.g., Open-Meteo `/v1/forecast`) issued before `prediction_time`, whereas historical Open-Meteo **forecast** archives require a paid Professional plan.
  - *Pre-departure full-route prediction:* Only weather observed before `origin_departure_time` (plus pre-departure NWP forecasts) would be available.

---

## 4. Second ML Experiment Results (Task 5)

Executed via [scripts/10_second_ml_experiment.py](scripts/10_second_ml_experiment.py) on clean **observed** arrivals (`arrival_reported == True`) with strictly causal expanding historical features (`hist_station_mean_delay`, `hist_station_std_delay`, `hist_station_obs_count` shifted by 1 `journey_date` per `(train_number, to_station)`).

**Chronological Splits:**
- **Train:** `journey_date < 2026-11-18` (mean delay: `82.75 min`)
- **Validation:** `2026-11-18 <= journey_date < 2026-11-30` (mean delay: `112.60 min`)
- **Test:** `2026-11-30 <= journey_date <= 2026-12-12` (mean delay: `93.94 min`)

### Suite A: Full ERA5 Overlap (`n_train=6,552`, `n_val=2,169`, `n_test=2,153` — Native `NaN` Handling for NOAA)

| Feature Set | Model | Val MAE (min) | Val RMSE (min) | Test MAE (min) | Test RMSE (min) |
| :--- | :--- | :---: | :---: | :---: | :---: |
| `naive_historical_avg` | `NaiveStationMean` | **46.17** | **74.80** | 49.67 | 70.04 |
| `1_historical_only` | `Ridge(alpha=1)` | 52.87 | 78.85 | 53.42 | 71.78 |
| `1_historical_only` | `XGBoost(depth=3)` | 50.60 | 77.86 | 49.89 | 66.70 |
| `1_historical_only` | `CatBoost(depth=4)` | 50.83 | 77.87 | 48.50 | 64.00 |
| `2_historical_plus_noaa` | `XGBoost(depth=4)` | 51.05 | 79.70 | 49.07 | 65.64 |
| `2_historical_plus_noaa` | `CatBoost(depth=4)` | 51.27 | 77.93 | 48.99 | 64.46 |
| `3_historical_plus_era5` | `Ridge(alpha=1)` | 54.61 | 79.47 | 54.58 | 73.22 |
| `3_historical_plus_era5` | **`XGBoost(depth=4)`** | 49.27 | 77.55 | **46.70** | **62.77** |
| `3_historical_plus_era5` | `CatBoost(depth=4)` | 50.93 | 77.23 | 47.26 | 62.86 |
| `4_historical_plus_noaa_plus_era5` | `XGBoost(depth=4)` | 50.05 | 78.57 | **46.65** | 63.10 |
| `4_historical_plus_noaa_plus_era5` | `CatBoost(depth=4)` | 50.95 | 77.44 | 48.19 | 63.35 |

### Suite B: Complete NOAA + ERA5 Intersection (`n_train=3,347`, `n_val=1,196`, `n_test=1,160` — Same Complete Records)

| Feature Set | Model | Val MAE (min) | Val RMSE (min) | Test MAE (min) | Test RMSE (min) |
| :--- | :--- | :---: | :---: | :---: | :---: |
| `naive_historical_avg` | `NaiveStationMean` | **39.78** | **62.36** | 49.76 | 71.07 |
| `1_historical_only` | `Ridge(alpha=10)` | 49.60 | 71.56 | 49.59 | 71.26 |
| `1_historical_only` | `XGBoost(depth=4)` | 42.55 | 65.91 | 48.17 | 64.23 |
| `1_historical_only` | `CatBoost(depth=4)` | 46.22 | 69.04 | 47.02 | 62.71 |
| `2_historical_plus_noaa` | `Ridge(alpha=100)` | 49.42 | 71.64 | 50.33 | 71.89 |
| `2_historical_plus_noaa` | `XGBoost(depth=4)` | 43.97 | 66.98 | 48.76 | 64.65 |
| `2_historical_plus_noaa` | `CatBoost(depth=6)` | 46.37 | 69.84 | 46.84 | 62.53 |
| `3_historical_plus_era5` | `Ridge(alpha=100)` | 52.09 | 74.12 | 51.79 | 73.01 |
| `3_historical_plus_era5` | `XGBoost(depth=4)` | 42.87 | 66.20 | 46.23 | 62.36 |
| `3_historical_plus_era5` | **`CatBoost(depth=6)`** | 46.28 | 69.76 | **45.79** | **61.23** |
| `4_historical_plus_noaa_plus_era5` | `XGBoost(depth=4)` | 43.31 | 67.20 | 46.26 | 62.04 |
| `4_historical_plus_noaa_plus_era5` | `CatBoost(depth=6)` | 46.58 | 70.14 | 45.91 | 61.56 |

---

## 5. Honest Verdict: Does FogGuard Have Enough Real Data to Justify a Weather-Aware Delay Model?

**Not yet for production — yes as a targeted R&D next step once peak winter data lands.**

1. **What improved:** Replacing sparse NOAA point-station visibility with **0.25° ERA5 thermodynamic & boundary-layer grids** raised weather coverage from **39.4% to 99.8%**, and combining ERA5 with gradient-boosted trees (`XGBoost`/`CatBoost`) reduced early-December Test MAE by **1.2 to 3.2 minutes** compared to `Historical-only` (and **3.0 to 4.0 minutes** vs `NaiveStationMean`). Meanwhile, NOAA `pres_wx_MW1` successfully captured 301 fog and 1,283 mist events along the corridors.
2. **Why it is NOT yet sufficient for production:**
   - **Validation vs Test instability:** On the late-November Validation split (`2026-11-18` to `2026-11-29`), **every ML model underperformed `NaiveStationMean`** (`46.17` vs `49.27–54.61` min in Suite A; `39.78` vs `42.55–52.39` min in Suite B) because multi-day non-weather congestion shifts outweigh static weather correlations across a 40-day training window.
   - **Missing peak-fog season:** The NTES + ERA5 overlap ends at **`2026-12-12`**, prior to peak Indo-Gangetic dense fog (late December through January).
   - **Missing upstream train run-state:** Predicting arrival delay accurately enough to compute missed-connection risk requires causal **upstream departure delay** (`from_station` actual departure minus scheduled) and downstream timetable slack alongside weather.
   - **Live vs Historical mismatch:** ERA5 reanalysis has a ~5-day lag and lacks direct visibility, whereas Open-Meteo's free live forecast includes `visibility` (m) but has no free historical forecast archive for calibration.

**Recommended Gate Before Full Modeling:** Continue ingesting daily NTES runs through **February 2027**, backfill/align ERA5 via authenticated CDS (`~/.cdsapirc`) or `models=era5` across the full winter, add causal upstream run-state features, and re-run this same chronological benchmark before deploying any weather-aware delay or missed-connection risk model.
