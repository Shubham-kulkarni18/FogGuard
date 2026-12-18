# FogGuard Data Audit Report

**Audit Date:** December 18, 2026  
**Python Environment:** Python 3.13.5 (Windows)  
**Scope:** Dataset validation, schema/quality inspection, spatial & temporal join verification, feature-leakage audit, and simple baseline benchmarking for predicting North India (Uttar Pradesh & Bihar) train arrival delays.

---

## Executive Summary

| Dataset / Question | Verdict | Key Finding |
| :--- | :--- | :--- |
| **1. Train & Station Master** (`Indian-Railway-Data`) | **Usable with cleaning** | 8,990 stations and 5,208 trains, but **293 stations have `(0.0, 0.0)` placeholder coordinates**, **4,593 stations (51.1%) have blank `state`**, and `trains.json` `completeOrderedRoute` mixes non-stop passing points with commercial halts. |
| **2. Railway Topology** (`RSTGCN`) | **High quality (undirected)** | 4,735 stations and 9,336 edges in `IRN_edges.csv`. Storage is **undirected** (0% reverse duplicates); when queried undirected, **100.0%** of all 81,163 consecutive stop pairs in `train_routes_Sep2024.csv` match `IRN_edges.csv`. |
| **3. GIS Track Geometry** (`india-geodata`) | **Not directly matchable** | `IR_Tracks.parquet` has 35,545 short LineString/MultiLineString fragments (~1.2 km median span), **0% populated** `stationfro`/`stationto`/`ersection` fields, and no train/route keys. Exact physical route matching is **not directly possible** without snapping and graph routing. |
| **4. Historical Delays** (`pjay-in/indian-railways-delays`) | **NTES config usable; Kaggle config risky** | **NTES (`2026-10-10_`)**: 66 daily files (`2026-10-10` to `2026-12-16`), 10.69M rows, explicit `arrival_reported` & `run_quality`. **Kaggle (`2025-02-08_2026-02-07`)**: `arrival_reported`/`run_quality` 100% null, `status` always `completed`, reconstructed actuals, on-time runs filtered out. |
| **5. Historical Weather** (`NOAA GHCNh`) | **Major 2026 visibility gap** | 382 India stations have 2026 Parquet files, but starting **April 2026** major airports switched `Source_Code` from `223` (ISD) to `413`, causing numeric `visibility` availability to drop from **100% (Jan–Feb 2026 & 2025)** to **1.2%–3.7% in Oct–Dec 2026**. Temp/RH/dew-point remain ~100% at airports, but only 20%–32% at 3-hourly SYNOP stations. |
| **6. Atmospheric Reanalysis** (`ERA5 single-levels`) | **No direct visibility** | Copernicus ERA5 single-levels provides hourly gridded `2m_temperature`, `2m_dewpoint_temperature`, cloud cover, and boundary-layer height, **not** native horizontal visibility. Useful as gap-free thermodynamic background (dew-point depression), not direct visibility. |
| **7. Forecast API** (`Open-Meteo`) | **Good for live inference only** | Limited 2-day forecast test succeeded for NDLS, LKO, PNBE (`visibility` in meters, plus `temperature_2m`, `relative_humidity_2m`, `dew_point_2m`, `wind_speed_10m`). Cannot backfill historical training data without paid Historical Forecast Professional plan. |
| **8. End-to-End Join & Baseline** (`Train 15274`) | **Partial join; baseline inconclusive** | Across 2,944 overlap segments (`<= 2026-12-12`), strict backward weather join (`<= 180 min`) matched **39.4%** on temp/humidity/dew-point and only **2.2%** on `visibility`. Chronological Ridge baseline (`>= 2026-11-25`) achieved **MAE 67.48 min** (historical-only, 95.3% coverage) vs **70.74 min** (historical + thermodynamic weather on 37.2% matched subset). |

**Overall Recommendation:** Do **not** train a complex ML/GNN model yet on the `2026-10-10_` + `GHCNh 2026` pair alone. Before modeling:
1. Resolve the Oct–Dec 2026 weather coverage bottleneck (use ERA5 single-levels thermodynamic variables + airport `pres_wx_MW1` fog/mist codes `FG`/`BR` from GHCNh, or fall back to high-availability airport stations within a wider radius for temp/dew-point/humidity).
2. Accumulate full Jan–Feb 2027 NTES winter runs (or validate carefully against 2025–2026 winter weather) before building connecting-train missed-connection risk models.

---

## 1. Source Attribution & Licenses

| # | Dataset | Upstream Source / URL | License | Audit Scope & Notes |
| :-: | :--- | :--- | :--- | :--- |
| 1 | **Indian-Railway-Data** (`stations.json`, `trains.json`) | [prasenjit-27/Indian-Railway-Data](https://github.com/prasenjit-27/Indian-Railway-Data) | **MIT License** | Full inspection of `stations.json` (1.91 MB) and `trains.json` (96.67 MB). |
| 2 | **RSTGCN Railway Network & Delays** (`IRN_edges.csv`, `stations_zones_mapping.json`, `train_routes_Sep2024.csv`, `train_routes_delays_Sep2024.csv`) | [KoyenaChowdhury/RSTGCN](https://github.com/KoyenaChowdhury/RSTGCN) ([arXiv:2510.01262](https://arxiv.org/abs/2510.01262) / IEEE T-ITS 2026) | **No SPDX license file in repo** (Academic research dataset; requires citation per README) | Extracted 4 target files from `Indian-Railway-Network-and-Delays.zip` (24.04 MB). |
| 3 | **India Geodata — Railways** (`IR_Tracks.parquet`, `IR_Stations.parquet`) | [yashveeeeeeer/india-geodata](https://yashveeeeeeer.github.io/india-geodata/) (Note: `yashveeeeeer` redirects to `yashveeeeeeer`; tag `infra/railways`, compiled from IR GeoPortal, Survey of India, PM GatiShakti, Bhuvan) | **CC0 1.0 (Public Domain)** (`metadata.json` for `infra/railways`; repo mixes per-layer licenses) | Audited `IR_Tracks.parquet` (15.31 MB) and `IR_Stations.parquet` (1.25 MB). |
| 4 | **Indian Railways Train Delays** (`2026-10-10_` and `2025-02-08_2026-02-07`) | [pjay-in/indian-railways-delays](https://huggingface.co/datasets/pjay-in/indian-railways-delays) (NTES/CRIS crawl + Kaggle `rxydenxd` conversion) | **CC-BY-4.0** (Kaggle subset upstream originally MIT by `rxydenxd`) | Streamed all 66 NTES files (105.21 MB) and 131 winter + monthly-sample Kaggle partitions. |
| 5 | **NOAA GHCNh (Global Historical Climatology Network hourly)** | `s3://noaa-ghcnh-pds/` (`us-east-1`, NOAA NCEI AWS Open Data) | **Public Domain / NOAA Open Data** (U.S. Government work; WMO Res. 40 terms apply to select global feeds) | Audited `ghcnh-station-list.csv` (2.20 MB) and 44 nearby 2026 India station Parquets + 2025 comparison (`VILK`). |
| 6 | **Copernicus ERA5 Single Levels** | [reanalysis-era5-single-levels](https://cds.climate.copernicus.eu/datasets/reanalysis-era5-single-levels) (ECMWF / C3S) | **Copernicus License** (Attribution required; free registration/CDS API key for bulk download) | Audited variable specifications; no bulk ERA5 GRIB/NetCDF downloaded. |
| 7 | **Open-Meteo Weather Forecast API** | [open-meteo.com/en/docs](https://open-meteo.com/en/docs) | **CC-BY-4.0** (Free for non-commercial use; commercial/Historical Forecast API requires paid plan) | Executed limited 2-day forecast test for NDLS, LKO, PNBE (`open_meteo_test.json`). |

---

## 2. Train, Station & Topology Validation (Tasks B & D)

Executed via [`scripts/02_audit_trains_topology.py`](scripts/02_audit_trains_topology.py):

### Station Master (`stations.json` vs `stations_zones_mapping.json`)
- **`stations.json`:** 8,990 records, 8,990 unique codes (0 duplicate codes), 0 null coordinate fields.
- **Coordinate anomalies:** **293 stations (3.3%)** have `(latitude=0.0, longitude=0.0)` placeholder coordinates (e.g., `XX-BECE`, `BJUP`, `CIKA`, `SREE`, `VMC`). All 293 fail the India bounding box (`6°N–38°N, 68°E–98°E`).
- **Missing state/zone metadata:** **4,593 stations (51.1%)** have `state == ""`, including major North India junctions (`NDLS`, `ANVT`, `LKO`, `CNB`, `GKP`, `PNBE`, `DBG`, `MGS`). Delhi stations are labeled `"Delhi NCT"` (28 stations), not `"Delhi"`. Consequently, filtering by `state` text alone misses key UP/Bihar corridor hubs; geographic bounding-box checks are required.
- **RSTGCN cross-match:** Of **4,735** stations in `stations_zones_mapping.json`, **4,474 (94.5%)** exist in `stations.json` and **261 (5.5%)** are missing (e.g., `AYC`, `ABRV`, `ACPR`). Among the 4,474 matched stations: 1,959 match zones exactly, 2,222 have empty zone in `stations.json`, 69 differ only in case (`ECoR` vs `ECOR`), and 224 differ in naming convention (`KR` vs `KRCL`, `NER` vs `NE`, or `?`).

### Schedule & Edge Graph Validation (`trains.json` & `train_routes_Sep2024.csv` vs `IRN_edges.csv`)
- **Passing-station inflation in `trains.json`:** `completeOrderedRoute` across 5,208 trains contains **411,429 consecutive pairs** because it includes non-commercial passing stations (`arrivalTime == departureTime`, or `None/None`, e.g., `12435` lists 399 points vs 21 commercial stops). Extracting commercial halts (`origin`, `destination`, or `arrivalTime != departureTime`) leaves **98,753 pairs**.
- **Undirected storage of `IRN_edges.csv`:** `IRN_edges.csv` has **9,336 rows**, with **0 reverse pairs (`0.0%`)** — every track segment is stored once as an undirected edge `(from, to)`.
- **Consecutive stop match rates:**
  - `RSTGCN train_routes_Sep2024.csv` (3,892 trains, 81,163 pairs): **49.95%** directed match, **100.0%** undirected match against `IRN_edges.csv`.
  - `trains.json` commercial halts (98,753 pairs): **64.32%** undirected match (lower because `trains.json` contains older/discontinued trains and passenger routes absent from RSTGCN's Sep 2024 graph).
  - `trains.json` raw `completeOrderedRoute` (411,429 pairs): **39.39%** undirected match.
- **Distance validation on `IRN_edges.csv`:**
  - 5 edges have `distance <= 0`.
  - 602 edges involve at least one station missing from `stations.json`, and 64 involve `(0.0, 0.0)` coordinates.
  - Among edges with valid non-zero coordinates, **38 edges** have `haversine_km > track_km + 5 km` (largest discrepancy: `BAF -> SIRD`, track 18 km vs Haversine 39.77 km, pointing to minor station geocoding inaccuracies in `stations.json`).

---

## 3. Historical Train Delays Audit & Top 3 Routes (Tasks C & I)

Executed via [`scripts/03_audit_delay_datasets.py`](scripts/03_audit_delay_datasets.py) and saved to [`route_coverage.csv`](route_coverage.csv).

### Separate Inspection of Both Hugging Face Configurations

| Metric | Config 1: `2026-10-10_` (NTES — **Preferred**) | Config 2: `2025-02-08_2026-02-07` (Kaggle-converted — **Caution**) |
| :--- | :--- | :--- |
| **Partitions Inspected** | All **66** files (`2026-10-10` to `2026-12-16`) | **131** files (all winter months `2025-02`, `2025-11`, `2025-12`, `2026-01`, `2026-02` + 15th of Mar–Oct 2025) |
| **Total Rows / Runs** | 10,690,951 rows / 561,794 runs | 5,925,778 rows / 370,536 runs |
| **Run Status Breakdown** | `completed`: 528,858; `cancelled`: 11,969; `partially_cancelled`: 8,142; `incomplete`: 7,937; `not_started`: 3,247; `diverted`: 1,641 | `completed`: **370,536 (100%)** — cancelled/diverted runs absent |
| **Observed vs Estimated Flags** | `arrival_reported=True`: 6,823,440 (63.8%); `False`: 3,844,195 (36.0%); `None`: 23,316 | `arrival_reported`: **100% null**; `departure_reported`: **100% null**; `run_quality`: **100% null** |
| **Actual Time Provenance** | Directly crawled from NTES (`actual_arrival` & `actual_departure` present) | Reconstructed (`scheduled + delay`); `actual_departure` is `NaT` at intermediate stops |
| **Selection Bias** | Preserves on-time, delayed, cancelled, and diverted runs | Upstream source undocumented; 27,139 completely on-time runs filtered out per dataset card |
| **Candidate UP/Bihar Extract** | 1,276,058 rows (`0` duplicates) | 879,800 rows (`0` duplicates) |

**Observed vs Estimated Separation (NTES Candidate Extract, 1,276,058 rows):**
- **`arrival_reported == True`:** 1,052,129 rows (1,051,985 numeric delays), `mean = 54.02 min`, `median = 27.0 min` (83,283 negative/early arrivals; 2,246 > 12 hours).
- **`arrival_reported == False`:** 217,470 rows — 217,409 have `NaN` delay (unreported/origin/cancelled), and only **61 rows** have numeric estimated delays with extreme outliers (`mean = 650.21 min`, `median = 461.0 min`). Never mix `arrival_reported == False` rows into clean evaluation targets without explicit flagging.

### Best Three North India (UP & Bihar) Candidate Routes

Filtering `route_coverage.csv` to daily trains traversing **both** Uttar Pradesh (`>= 10` UP-core stops) and Bihar (`>= 10` Bihar-core stops) with full presence across NTES, Kaggle winter, and RSTGCN Sep 2024:

| Rank | Train | Route | UP / Bihar Core Stops | NTES Usable Runs (Winter Nov–Dec) | NTES Reported Arrival % | Mean Observed Delay (min) | Kaggle Winter Runs (Reconstructed) | RSTGCN Sep 2024 Rows |
| :-: | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **1** | **15274** Satyagraha Express | `DLI` -> `RXL` | **38 UP / 12 Bihar** (47/47 geocoded) | **67** (**45** winter) | **97.1%** (`0.990` quality) | **80.5** | 119 | 1,350 |
| **2** | **13010** Doon Express | `DDN` -> `HWH` | **44 UP / 10 Bihar** (71/74 geocoded) | **67** (**44** winter) | **97.0%** (`0.982` quality) | **139.5** | 114 | 2,070 |
| **3** | **13020** Bagh Express | `KGM` -> `HWH` | **25 UP / 31 Bihar** (66/66 geocoded) | **65** (**43** winter) | **96.0%** (`0.974` quality) | **39.2** | 100 | 1,920 |

Train **15274 (Satyagraha Express)** was selected as the #1 route for the Task G–H join because 100% of its 47 stops are geocoded, it has the highest winter usable runs (45) and highest reported-arrival completeness (97.1%), and runs exclusively through the Delhi–UP–Bihar winter fog belt.

---

## 4. GIS Track Geometry Audit (Task E)

Executed via [`scripts/04_audit_gis_and_weather.py`](scripts/04_audit_gis_and_weather.py) on `IR_Tracks.parquet` and `IR_Stations.parquet`:
- **Geometry format:** GeoParquet 1.1.0 (`EPSG:4326`), 35,545 rows (`35,378` WKB `LineString`, `167` `MultiLineString`).
- **Fragmentation:** Median bounding-box span is only **1.207 km** (90th percentile **2.855 km**) — tracks are broken into short unlinked physical segments rather than station-to-station route polylines.
- **Missing join keys:** `stationfro`, `stationto`, `ersection`, `gauge`, and `electrified` are **0.0% populated** (all empty/whitespace or null). Only `tmssection` (99.02%), `division` (100.0%), `railway` (99.99%), and `state` (99.72%) are populated.
- **Station alignment:** `IR_Stations.parquet` contains 12,780 rows (7,334 unique non-empty `sttncode` values); 136 of the 161 stops across the top 3 routes match by `sttncode` (`DLI` and `DDU` are absent from `sttncode`).
- **Conclusion:** **Exact physical route matching is NOT directly possible** from `IR_Tracks.parquet` and `RSTGCN`. `IRN_edges.csv` provides logical station adjacency without polylines, while `IR_Tracks.parquet` provides fragmented track geometry without station/route foreign keys. For FogGuard MVP, station coordinates + segment midpoints are sufficient for weather matching.

---

## 5. Weather & Visibility Data Audit (Task F)

Executed via [`scripts/04_audit_gis_and_weather.py`](scripts/04_audit_gis_and_weather.py) and saved to [`weather_station_coverage.csv`](weather_station_coverage.csv):

- **NOAA GHCNh (`s3://noaa-ghcnh-pds/`):**
  - 38,870 global stations; **586 India (`IN*`) stations**; **374** have 2025 Parquet files and **382** have 2026 Parquet files (updated through `2026-12-12T19:30:00 UTC`).
  - **74** India stations lie within 60 km of the top 3 routes; **44** are active in 2026. Only **11** of those 44 report at <= 60-minute cadence (airports like `VIDD`, `VILK`, `VEBN`, `VEPT`, `VEGY`, `VEGK`); most `INM*` SYNOP stations report at 180-min or 360-min intervals (`Basti INM00042279` has a 900-min median gap).
  - **Critical 2026 Visibility Drop-Off:** Inspecting `INI0000VILK` (Lucknow) across 2025 and 2026 revealed **93.6%–100.0% `visibility` availability throughout all of 2025 and Jan–Feb 2026** (`Source_Code = 223`). Starting April 2026, `Source_Code` transitioned to `413`, and numeric `visibility` availability collapsed to **1.2%–3.7% in Oct–Dec 2026** at major airports (`VIDP`, `VILK`, `VEBN`, `VEGK`, `VEGY`), even though `temperature`, `dew_point_temperature`, `relative_humidity`, and `wind_speed` remained **99.8%–100% populated** and `pres_wx_MW1` still recorded `FG`/`BR`/`HZ` fog/mist codes on ~53% of rows.
  - **QC anomalies:** Raw SYNOP files contain unphysical outliers (e.g., `INM00042383` Motihari `RH = 6121%`, `T = -29.6°C`, `Td = 86°C`; `INMU0020408` Gorakhpur `RH = 429%`). Explicit physical range filtering is mandatory before joining.
  - **Timezone:** `DATE` in GHCNh is **UTC** (verified via diurnal temperature peak at `09:00 UTC` = `14:30 IST`), whereas NTES timestamps are **IST (`+05:30`)**.
- **Copernicus ERA5 (`reanalysis-era5-single-levels`):** Does **not** provide a direct horizontal visibility parameter. Can supply gap-free hourly gridded thermodynamic inputs (`2m_temperature`, `2m_dewpoint_temperature`, boundary layer height, cloud cover) to compute fog-risk proxies.
- **Open-Meteo Forecast API:** Limited 48-hour test for NDLS, LKO, PNBE succeeded (HTTP 200), returning hourly `visibility` (meters), `temperature_2m`, `relative_humidity_2m`, `dew_point_2m`, and `wind_speed_10m`. Historical backfill requires the paid Historical Forecast Professional plan and is not assumed available.

---

## 6. Joined Dataset & Data Quality for Train 15274 (Tasks G, H & I)

Executed via [`scripts/05_join_delays_weather.py`](scripts/05_join_delays_weather.py) and saved to [`sample_joined_dataset.csv`](sample_joined_dataset.csv):

- **Join design:** Consecutive stops on completed NTES runs of Train `15274` (`DLI -> RXL`) were paired into segments `(from_station, to_station, segment_sequence)` and matched to the nearest active 2026 GHCNh station (`to_station` coordinates) using a **strict backward `merge_asof`** (`weather_obs_dt_ist <= scheduled_arrival`, max 180-minute lookback).
- **Coverage & quality metrics:**
  - Total NTES runs for `15274`: **67** (all 67 `completed`, 0 duplicate stop rows, `2026-10-08` to `2026-12-15`, 3,082 segments).
  - Overlap window with GHCNh 2026 (`<= 2026-12-12`): **2,944 segments**.
  - **Observed vs missing arrivals:** **2,919** (`99.2%`) have `arrival_reported=True` (`mean = 78.59 min`, `median = 47.0 min`); **25** (`0.8%`) have `arrival_reported=False` (all 25 have `NaN` actual arrival and `NaN` delay).
  - **Weather match yield (`<= 180 min` lookback):**
    - `temperature`, `humidity`, `dew_point`: **39.4%** (`1,159 / 2,944`)
    - `wind_speed`: **24.7%**
    - `visibility`: **2.2%**
    - Median station distance: **35.6 km** (max **85.9 km**); median weather lag before scheduled arrival: **29.0 min**.
  - **Why only 39.4% matched?** Several intermediate UP/Bihar stops map to sparse 3-hourly/15-hourly SYNOP stations (`INM00042187` Moradabad 360-min cadence, `INM00042266` Shahjahanpur 24% populated, `INM00042279` Basti 900-min cadence, `INM00042383` Motihari 20% populated), which frequently have no valid reading inside a 3-hour window.

---

## 7. Feature Leakage Analysis & Baseline Comparison (Tasks J & K)

Executed via [`scripts/06_baseline_leakfree_check.py`](scripts/06_baseline_leakfree_check.py):

### What Features Are Genuinely Available at Prediction Time?
To avoid **future information leakage**:
1. **Do NOT join weather on `actual_arrival`:** When predicting delay before arrival, `actual_arrival` is unknown; joining on `actual_arrival` leaks the future delay duration into weather selection.
2. **Causal historical delay stats:** Per-station historical mean/std delays must be computed strictly from prior dates (`journey_date < current_date` via `.shift(1).expanding()`), never from full-dataset averages or random train/test splits.
3. **Weather availability at prediction time:** Only observations with `weather_obs_time <= prediction_issue_time` (or NWP forecasts issued prior to `prediction_issue_time`, e.g., Open-Meteo in live inference) are leak-free. For `sample_joined_dataset.csv`, `weather_obs_time <= scheduled_arrival` is valid for short-horizon segment arrival prediction; for pre-departure full-route prediction, weather must be restricted to `<= origin_departure_time` (or NWP forecasts).

### Simple Ridge Baseline Comparison (Chronological Split: Train `< 2026-11-25`, Test `>= 2026-11-25`)

| Feature Set | Overlap Coverage (`n=2,919` observed) | Evaluation Subset (`>= 2026-11-25`) | Naive Station Mean MAE | Ridge MAE (min) | Ridge RMSE (min) |
| :--- | :---: | :--- | :---: | :---: | :---: |
| **Historical-only** (`segment_sequence`, `sched_hour`, `is_weekend`, causal `hist_station_mean/std`) | **95.3%** (2,781 rows) | Full test (`n=825`; `train=1,956`) | 73.00 | **67.48** | **89.92** |
| **Historical-only** (same model on weather-matched subset) | — | Matched test (`n=330`; `train=757`) | 71.57 | **65.73** | 88.68 |
| **Historical + Leak-free GHCNh Thermo Weather** (`temperature`, `humidity`, `dew_point`, `T - Td`, `distance`; `visibility` omitted) | **37.2%** (1,087 rows; **2.2%** with `visibility`) | Matched test (`n=330`; `train=757`) | 71.57 | 70.74 | **88.49** |

**Key Takeaway:** On this 64-run Oct–Dec 2026 sample, adding raw linear GHCNh thermodynamic weather **reduced coverage from 95.3% to 37.2%** and **did not improve MAE** (`70.74` vs `65.73` min), largely because (a) GHCNh `visibility` is 97.8% missing in Oct–Dec 2026, (b) peak Jan fog has not occurred yet, and (c) linear temperature trends overfit seasonal cooling across a short 7-week training window.

---

## 8. Recommended Next Steps Before Modeling

1. **Fix weather coverage & visibility proxy:** Combine GHCNh airport `pres_wx_MW1` (`FG`/`BR`) flags with Copernicus ERA5 single-levels hourly gridded reanalysis (`2m_temperature`, `2m_dewpoint_temperature`, `boundary_layer_height`, `total_cloud_cover`) to get 100% spatial/temporal coverage across all UP/Bihar stops without SYNOP station gaps.
2. **Collect full winter 2026–2027 NTES observations:** Continue ingesting `2026-10-10_` daily Parquets through **February 2027** so the model sees peak Indo-Gangetic fog (late Dec – Jan) under consistent NTES reporting (`arrival_reported=True`).
3. **Add upstream run-state features (when predicting mid-journey):** For connecting-train missed-connection risk, real-time upstream departure delay (`from_station` actual departure minus scheduled) and downstream recovery slack will be critical causal predictors alongside corridor fog risk.
