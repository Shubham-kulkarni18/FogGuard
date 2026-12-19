# FogGuard Dataset Setup & Inventory Guide

Source of truth for all datasets audited and produced during Phases 1–4 (`FogGuard-Data-Audit/`). Grounded strictly in verified audit outputs (`README.md`, `data_audit_report.md`, `weather_pipeline_report.md`, `task3_prediction_time_audit.md`, `task3_operational_features_report.md`, `task4_report.md`).

> **Important Git Rule:** Large raw/cached datasets (~280 MB total) are **excluded via `.gitignore`** and exist **only on the local authoring machine unless regenerated** by running the scripts below. Never force-add large files or secrets into Git.

---

## 1. Railway Train & Station Master Data

- **Dataset Name:** `Indian-Railway-Data` (`stations.json`, `trains.json`)
- **Source:** `https://github.com/prasenjit-27/Indian-Railway-Data`
- **Purpose:** Station codes, station names, coordinates, zone metadata, and train routes (`15274`, `13010`, `13020`, etc.).
- **Licence / Usage Conditions:** **MIT License**
- **Current Local Availability:** Present on local authoring machine; **NOT** automatically available in a fresh Git clone.
- **Tracked in Git:** No
- **Excluded by `.gitignore`:** Yes (`FogGuard-Data-Audit/data_cache/indian_railway_data/`)
- **Required Local Files:**
  - `FogGuard-Data-Audit/data_cache/indian_railway_data/stations.json` (~1.8 MB)
  - `FogGuard-Data-Audit/data_cache/indian_railway_data/trains.json` (~92.2 MB)
- **Regeneration Instructions:** Run `python FogGuard-Data-Audit\scripts\01_fetch_sources.py` (from `FogGuard-Data-Audit/`).
- **Validation Requirements:** Filter out 293 stations with `(0.0, 0.0)` placeholder coordinates (`6°N–38°N, 68°E–98°E` India check); do not rely on `state` field alone (51.1% blank); filter `completeOrderedRoute` to commercial halts; apply verified aliases where station codes changed (`AYC`->`FD`, `DDU`->`MGS`). Backend repository inspection (`FG-009`) also confirmed `stations.json` index `3235` (`code='P'`) has a blank `name`, `trains.json` index `4918` (`trainNumber='06345'`) has a blank `trainName`, and `344` of `5,208` trains contain repeated station codes in `completeOrderedRoute`.
- **Responsible Team Member:** Member 1 (storage/loading) & Member 3 (route resolution)
- **Known Limitations:** Contains discontinued trains, non-commercial passing points, and minor geocoding inaccuracies noted in Phase 1 topology checks.

---

## 2. Railway Topology & GIS Geometry

### 2A. RSTGCN Network & Schedule Data
- **Dataset Name:** `RSTGCN` (`IRN_edges.csv`, `stations_zones_mapping.json`, `train_routes_Sep2024.csv`, `train_routes_delays_Sep2024.csv`)
- **Source:** `https://github.com/KoyenaChowdhury/RSTGCN` (arXiv:2510.01262 / IEEE T-ITS 2026; packaged inside `Indian-Railway-Network-and-Delays.zip`)
- **Purpose:** Station adjacency edge graph (`IRN_edges.csv`), zone mapping validation, and September 2024 train route cross-checks.
- **Licence / Usage Conditions:** **No SPDX license file in repo** (Academic research dataset; upstream README requests citation).
- **Current Local Availability:** Present on local authoring machine; **NOT** available in a fresh Git clone.
- **Tracked in Git:** No
- **Excluded by `.gitignore`:** Yes (`FogGuard-Data-Audit/data_cache/rstgcn/`)
- **Required Local Files:** `FogGuard-Data-Audit/data_cache/rstgcn/*` (~111 MB extracted + zip)
- **Regeneration Instructions:** `python FogGuard-Data-Audit\scripts\01_fetch_sources.py`
- **Validation Requirements:** Query `IRN_edges.csv` as **undirected** edges (0% reverse duplicates stored); check edge `distance > 0`.
- **Responsible Team Member:** Member 3 & Member 1
- **Known Limitations:** Logical adjacency graph only — does not contain track polyline coordinates; 261 RSTGCN stations are absent from `stations.json`.

### 2B. India Geodata Railways GIS
- **Dataset Name:** `india-geodata` (`IR_Tracks.parquet`, `IR_Stations.parquet`)
- **Source:** `https://yashveeeeeeer.github.io/india-geodata/` (`infra/railways` tag; upstream repo redirects `yashveeeeeer` -> `yashveeeeeeer`)
- **Purpose:** Audit whether physical railway track polylines can be matched to train segments.
- **Licence / Usage Conditions:** **CC0 1.0 (Public Domain)** per `infra/railways` `metadata.json` (other layers in that repo vary).
- **Current Local Availability:** Present on local authoring machine; **NOT** available in a fresh Git clone.
- **Tracked in Git:** No
- **Excluded by `.gitignore`:** Yes (`FogGuard-Data-Audit/data_cache/india_geodata/`)
- **Required Local Files:** `IR_Tracks.parquet` (~14.6 MB), `IR_Stations.parquet` (~1.2 MB)
- **Regeneration Instructions:** `python FogGuard-Data-Audit\scripts\01_fetch_sources.py`
- **Validation Requirements:** Verified **not usable for direct physical route matching** (`stationfro`, `stationto`, `ersection` are 0% populated; median segment span 1.21 km).
- **Responsible Team Member:** Member 3 & Member 4 (map disclaimer)
- **Known Limitations:** MVP route maps must use cleaned station coordinates + straight-line segment midpoints and state that explicitly.

---

## 3. Historical Train Delay Datasets

### 3A. Hugging Face Raw & UP/Bihar Extracts
- **Dataset Name:** `pjay-in/indian-railways-delays` (`2026-10-10_` NTES preferred; `2025-02-08_2026-02-07` Kaggle-converted cautionary)
- **Source:** `https://huggingface.co/datasets/pjay-in/indian-railways-delays`
- **Purpose:** Historical run-level station arrival/departure delays for trains `15274`, `13010`, `13020` (and candidate UP/Bihar selection).
- **Licence / Usage Conditions:** **CC-BY-4.0** (Kaggle subset upstream originally MIT by `rxydenxd`).
- **Current Local Availability:** Filtered candidate Parquets + samples present locally; **NOT** available in a fresh Git clone.
- **Tracked in Git:** Only `FogGuard-Data-Audit/data_cache/candidate_trains_up_bihar.csv` (155 KB) is tracked; Parquets are **NOT** tracked.
- **Excluded by `.gitignore`:** Yes (`FogGuard-Data-Audit/data_cache/hf_delays/`)
- **Required Local Files:** `ntes_up_bihar_candidates.parquet` (~17.1 MB), `kaggle_winter_up_bihar_candidates.parquet` (~11.8 MB), `samples/ntes_sample.parquet`, `samples/kaggle_sample.parquet`
- **Regeneration Instructions:** `python FogGuard-Data-Audit\scripts\03_audit_delay_datasets.py`
- **Validation Requirements:** Prefer `2026-10-10_` NTES (`2026-10-08` to `2026-12-16`); keep `arrival_reported == True` and `departure_reported == True` separate from unreported rows; convert IST (`+05:30`) timestamps cleanly to UTC; never use `2025-02-08_2026-02-07` Kaggle-converted runs as clean ground truth (on-time runs filtered out, reconstructed actuals, no intermediate departures).
- **Responsible Team Member:** Member 1 (ingestion) & Member 2/3 (causal replay/evaluation)
- **Known Limitations:** `2026-10-10_` currently spans only Oct–Dec 16, 2026 (overlapping ERA5/NOAA up to `2026-12-12`); peak late-Dec/Jan fog season is not yet covered. **Verified in `FG-009`:** `ntes_up_bihar_candidates.parquet` (`1,276,058` rows) contains **NO report publication, polling, or ingestion timestamp column** — only `source_file` (e.g. `data/2026/10/2026-10-10.parquet`) and scheduled/actual IST (`+05:30`) event timestamps. It also contains `61` rows where `arrival_reported=False` with non-null estimated `actual_arrival`/`arrival_delay_min`, and `6,459` rows where `arrival_reported` is `null`.

### 3B. Derived Causal ML & Multi-Horizon Datasets
- **Dataset Name:** `task3_causal_dataset.parquet` and `task4_multihorizon_dataset.parquet`
- **Source:** Locally derived from NTES (`ntes_up_bihar_candidates.parquet`), cleaned NOAA QC dataset, and ERA5 grid.
- **Purpose:** Leak-free causal operational and multi-horizon (`H1`, `H3`, `H6`, `H12`) training/benchmarking tables.
- **Licence / Usage Conditions:** Inherits upstream licences (CC-BY-4.0 / NOAA Open Data).
- **Current Local Availability:** Present locally; **NOT** available in a fresh Git clone.
- **Tracked in Git:** No
- **Excluded by `.gitignore`:** Yes (`FogGuard-Data-Audit/data_cache/task3_causal_dataset.parquet`, `task4_multihorizon_dataset.parquet`)
- **Required Local Files:** `task3_causal_dataset.parquet` (~2.2 MB), `task4_multihorizon_dataset.parquet` (~2.1 MB)
- **Regeneration Instructions:** Run `11_audit_prediction_time_and_leakage.py` then `14_build_task4_multihorizon_dataset.py` after upstream caches exist.
- **Validation Requirements:** Origin segments retained with `is_origin_segment=1` and `curr_arr_delay_min=NaN`; zero intermediate future actuals between `curr_station` and `target_station`; strictly chronological folds.
- **Responsible Team Member:** Member 2 (ML validation) & Member 1 (backend integration)
- **Known Limitations:** Covers 192 journeys (`11,355` H1 / `10,972` H3 / `10,412` H6 / `9,283` H12 supervised rows) from `2026-10-08` to `2026-12-12`.

---

## 4. Historical Weather Data (NOAA GHCNh)

- **Dataset Name:** `NOAA GHCNh` (`Global Historical Climatology Network hourly`)
- **Source:** AWS Open Data bucket `s3://noaa-ghcnh-pds/` (`us-east-1`, public read without AWS credentials)
- **Purpose:** Retrospective audit of airport/SYNOP observations (`pres_wx_MW1` `FG`/`BR`/`HZ` codes and thermodynamic readings) near the 3 routes.
- **Licence / Usage Conditions:** **Public Domain / NOAA Open Data** (U.S. Government work; WMO Res. 40 terms apply to select feeds).
- **Current Local Availability:** Present locally; **NOT** available in a fresh Git clone (except small country list & station summary CSV).
- **Tracked in Git:** Only `ghcn-countries.txt` and `noaa_pres_wx_station_summary.csv` are tracked; station list, raw 2026 Parquets, and `noaa_oct_dec_2026_cleaned.parquet` are **NOT** tracked.
- **Excluded by `.gitignore`:** Yes (`by_year_2026/`, `ghcnh-station-list.csv`, `noaa_oct_dec_2026_cleaned.parquet`)
- **Regeneration Instructions:** Run `04_audit_gis_and_weather.py` then `08_audit_noaa_pres_wx.py`.
- **Validation Requirements:** Parse `DATE` strictly as **UTC** and convert to `Asia/Kolkata` (`+05:30`); keep `noaa_visibility_km` separate from `pres_wx_MW1`; apply QC bounds (`RH in [0,100]`, `Td <= T + 0.5`, `T in [-10,55]`).
- **Responsible Team Member:** Member 3
- **Known Limitations:** Starting April 2026 (`Source_Code` `223` -> `413`), numeric `visibility` collapsed to `~2.7%` populated across Oct–Dec 2026; omitted from core operational ML features.

---

## 5. ERA5 Reanalysis Weather Data

### 5A. Direct Copernicus CDS API (`reanalysis-era5-single-levels`)
- **Dataset Name:** Copernicus ERA5 Single Levels
- **Source:** `https://cds.climate.copernicus.eu/datasets/reanalysis-era5-single-levels`
- **Purpose:** Verified schema probe only (`2m_temperature`, `2m_dewpoint_temperature`, `boundary_layer_height`, `total_cloud_cover`, `10m_u_component_of_wind`, `10m_v_component_of_wind`).
- **Licence / Usage Conditions:** **Copernicus License (CC-BY-4.0)** — attribution required; personal `~/.cdsapirc` token required for NetCDF download.
- **Current Local Availability:** **Not downloaded locally** (`~/.cdsapirc`, `CDSAPI_KEY`, and `cdsapi` are unavailable). Template script `cds_era5_download_template.py` is tracked in Git.
- **Tracked in Git:** Template & probe summary (`audit_era5.json`) tracked; `.cdsapirc` explicitly blocked in `.gitignore`.
- **Excluded by `.gitignore`:** `.cdsapirc` is excluded.
- **Validation Requirements:** Confirmed ERA5 does **not** provide direct horizontal `visibility` and has ~5-day ERA5T latency (`retrospective research only`, **never** live forecast input).
- **Responsible Team Member:** Member 3 (research reference)

### 5B. Credential-Free Gridded ERA5 Archive Extract
- **Dataset Name:** Open-Meteo Historical Weather Archive (`models=era5`)
- **Source:** `https://archive-api.open-meteo.com/v1/archive` (`models=era5`)
- **Purpose:** Retrospective 0.25° gridded hourly benchmarking across 124 route grid cells (`2026-10-08` to `2026-12-12`).
- **Licence / Usage Conditions:** **CC-BY-4.0** (free for non-commercial use per Open-Meteo terms).
- **Current Local Availability:** Present locally (`era5_north_india_oct_dec_2026.parquet`, ~2.9 MB); **NOT** available in a fresh Git clone.
- **Tracked in Git:** No
- **Excluded by `.gitignore`:** Yes (`FogGuard-Data-Audit/data_cache/era5_grid/`)
- **Regeneration Instructions:** `python FogGuard-Data-Audit\scripts\07_era5_cds_probe_and_fetch.py`
- **Validation Requirements:** Research comparison **only** — must **NEVER** be fed into live or replay prediction engines (`FG-026` / Part 7 requirement).
- **Responsible Team Member:** Member 3 & Member 2
- **Known Limitations:** Retrospective reanalysis (~5-day lag); not a forecast issued before train departure.

---

## 6. Open-Meteo Forecast API Data

- **Dataset Name:** Open-Meteo Weather Forecast API (`/v1/forecast`)
- **Source:** `https://open-meteo.com/en/docs` (`/v1/forecast`)
- **Purpose:** Live forecast snapshots for 124 deduplicated corridor grid cells (`visibility` in meters, `temperature_2m`, `dew_point_2m`, `relative_humidity_2m`, `wind_speed_10m`, `weather_code`).
- **Licence / Usage Conditions:** **CC-BY-4.0** for non-commercial `/v1/forecast` API use; **Historical Forecast API requires a paid Professional plan** (not available in this project).
- **Current Local Availability:** Limited probe JSON `FogGuard-Data-Audit/data_cache/open_meteo_test.json` is tracked in Git.
- **Tracked in Git:** Yes (`open_meteo_test.json`)
- **Excluded by `.gitignore`:** No
- **Responsible Team Member:** Member 3
- **Known Limitations:** Cannot retrospectively backfill Oct–Dec 2026 forecasts without a paid plan.

---

## 7. Existing Forecast Snapshots

- **Dataset Name:** Immutable Open-Meteo Corridor Forecast Snapshots
- **Source:** Collected locally via `scripts/13_collect_forecast_snapshot.py` & `scripts/15_collect_forecast_snapshot_v2.py` from Open-Meteo `/v1/forecast`.
- **Purpose:** Advisory weather context matching corridor grid cells with strict `forecast_issue_time_utc <= reference_time_utc` and `lead_hours > 0`.
- **Licence / Usage Conditions:** **CC-BY-4.0** (Open-Meteo non-commercial).
- **Current Local Availability:** Two initial verification snapshots exist locally and are tracked in Git:
  - `FogGuard-Data-Audit/data_cache/forecast_snapshots/forecast_snapshot_20261218T043402Z.parquet` (13.9 KB, 5 hubs prototype)
  - `FogGuard-Data-Audit/data_cache/forecast_snapshots/forecast_snapshot_20261218T044447Z.parquet` (49.7 KB, 124/124 grid cells, 5,952 rows)
- **Tracked in Git:** Yes (both initial 2026-12-18 sample snapshots)
- **Excluded by `.gitignore`:** Not currently excluded (if continuous scheduled runs generate many new snapshots in the future, add selective `.gitignore` rules before committing large archives).
- **Regeneration / Scheduled Collection:** `python FogGuard-Data-Audit\scripts\15_collect_forecast_snapshot_v2.py` (Windows Task Scheduler recommended at `00:30`, `06:30`, `12:30`, `18:30 IST` per `FogGuard-Data-Audit/README.md`).
- **Validation Requirements:** Preserve immutable `forecast_issue_time_utc`; filter strictly to `lead_hours > 0` (`is_future_forecast == True`); verify `0` duplicate `(point_id, forecast_valid_time_utc)` rows.
- **Responsible Team Member:** Member 3
- **Known Limitations:** Snapshots start `2026-12-18T04:34:02Z`, so **`0` archived snapshots overlap** the `2026-10-08 .. 2026-12-12` NTES historical replay window.

---

## 8. Model Comparison & Audit Deliverables

- **Dataset Name:** Phase 1–4 Audit Summaries & Benchmark CSVs
- **Source:** Executed scripts `01`–`16` inside `FogGuard-Data-Audit/scripts/`.
- **Tracked in Git (`FogGuard-Data-Audit/`):**
  - `route_coverage.csv`, `weather_station_coverage.csv`, `sample_joined_dataset.csv` (~411 KB), `model_comparison.csv`, `weather_coverage_by_route.csv`, `weather_coverage_by_month.csv`
  - `task3_dataset_summary.csv`, `task3_model_comparison.csv`, `task3_metrics_by_train.csv`, `task3_metrics_by_month.csv`
  - `task4_baseline_comparison.csv`, `task4_multihorizon_model_comparison.csv`, `task4_metrics_by_train.csv`, `task4_metrics_by_horizon.csv`, `task4_weather_comparison.csv`, `task4_forecast_collection_health.csv`
  - `data_cache/audit_*.json`, `data_cache/join_summary.json`, `data_cache/source_metadata.json`
- **Excluded by `.gitignore`:** `FogGuard-Data-Audit/improved_joined_dataset.csv` (~5.8 MB; regenerate via `09_build_improved_join_and_quality.py`).
- **Responsible Team Member:** Member 1 (reference stewardship) & Member 2 (`task4_*` prediction verification)

---

## 9. Unresolved Data-Access Requirements & Blockers

1. **Fresh Clone Local Cache Missing (~280 MB):** Teammates cloning from GitHub must run `FogGuard-Data-Audit/scripts/01`–`14` (documented in `FogGuard-Data-Audit/README.md`) to populate `data_cache/` locally, or share a verified offline archive outside Git.
2. **Historical Open-Meteo Forecast Archive Gap:** No free historical forecast archive exists for `2026-10-08 .. 2026-12-12` (requires paid Open-Meteo Historical Forecast Professional plan). Weather advisory responses during historical replay on Oct–Dec 12 dates must transparently report unavailable forecast snapshots.
3. **Copernicus CDS API Credentials Unavailable:** `~/.cdsapirc` and `CDSAPI_KEY` are not configured locally (only Open-Meteo `models=era5` archive was fetched, and ERA5 must not be used for live/replay delay prediction).
4. **Live Train Tracking Feed Not Connected:** NTES historical Parquets are static crawled partitions (`2026-10-08` to `2026-12-16`). Genuine real-time train tracking requires a separate live NTES polling integration; v1 MVP operates strictly in `DEMO / HISTORICAL REPLAY MODE`.
5. **Winter Peak Fog Accumulation Pending:** Continuous 4× daily execution of `15_collect_forecast_snapshot_v2.py` plus Jan–Feb 2027 NTES updates are required before re-evaluating whether forecast weather improves `H12+` predictions.
