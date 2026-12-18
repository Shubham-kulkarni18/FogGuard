# FogGuard Data Audit & Weather Pipeline

Beginner-friendly Python data audit, weather-joining pipeline, and causal multi-horizon ML validation for **FogGuard** — auditing Indian Railways schedules, topology, GIS track geometry, historical delays, NOAA GHCNh observations, Copernicus ERA5 reanalysis, operational railway features, and NWP forecast snapshots before building any frontend or AWS deployment.

> **Scope:** Data validation, causal feature engineering, and rolling-origin benchmarking only. No frontend or AWS deployment is included.

## Project Structure

```text
FogGuard-Data-Audit/
├── README.md
├── requirements.txt
│
├── # Phase 1: Initial Data Audit (preserved untouched)
├── data_audit_report.md                  # Initial audit findings, data quality & leakage analysis
├── route_coverage.csv                    # Audited UP/Bihar candidate trains (NTES, Kaggle, RSTGCN)
├── weather_station_coverage.csv          # Active 2026 NOAA GHCNh stations within 60 km of top 3 routes
├── sample_joined_dataset.csv             # Initial Train 15274 delay + NOAA GHCNh join
│
├── # Phase 2: Improved Weather Pipeline & Second ML Experiment (preserved untouched)
├── weather_pipeline_report.md            # ERA5, NOAA pres_wx, multi-route join & ML experiment report
├── weather_coverage_by_route.csv         # Route-level coverage at 10/25/40/60 km & ERA5 grid coverage
├── weather_coverage_by_month.csv         # Month-level coverage across Oct–Dec 2026
├── improved_joined_dataset.csv           # Trains 15274, 13010, 13020 segments + NOAA + ERA5 join
├── model_comparison.csv                  # Phase 2 chronological Val/Test MAE & RMSE
│
├── # Phase 3 (Task 3): Prediction-Time Audit & En-Route vs Pre-Departure (preserved untouched)
├── task3_prediction_time_audit.md        # Pre-departure vs En-route audit, 7 leakage checks & forecast plan
├── task3_operational_features_report.md  # Operational NTES audit, rolling-origin results & recommendation
├── task3_dataset_summary.csv             # Train/segment/weather coverage summary for Task 3
├── task3_model_comparison.csv            # Rolling-origin MAE/RMSE/MedAE/Bias + journey-clustered 95% CIs
├── task3_metrics_by_train.csv            # Task 3 test metrics broken down by train
├── task3_metrics_by_month.csv            # Task 3 test metrics broken down by month
│
├── # Phase 4 (Task 4): Fair Benchmarking, Origin Fix & Multi-Horizon Prediction
├── task4_report.md                       # Task 4 report answering all 7 decision questions
├── task4_baseline_comparison.csv         # Persistence, Hist-Adj Persistence, Ridge, XGB, CatBoost + H1 origin fix
├── task4_multihorizon_model_comparison.csv # Multi-horizon H1/H3/H6/H12 comparison on identical records
├── task4_metrics_by_train.csv            # Multi-horizon test metrics by train (13010, 13020, 15274)
├── task4_metrics_by_horizon.csv          # Multi-horizon summary across H1, H3, H6, H12
├── task4_weather_comparison.csv          # Operational vs Retro-ERA5 vs NOAA & FG/BR fog stratification
├── task4_forecast_collection_health.csv  # Health log for 124-cell immutable NWP forecast snapshots
│
├── data_cache/                           # Cached reference files, Parquet extracts & forecast snapshots
└── scripts/
    ├── common.py                         # Shared HTTP caching, Haversine distance, code normalization
    ├── 01_fetch_sources.py               # Phase 1: Fetch metadata, licenses & compact reference files
    ├── 02_audit_trains_topology.py       # Phase 1: Validate stations, North India routes & RSTGCN edges
    ├── 03_audit_delay_datasets.py        # Phase 1: Stream & compare HF delay configs -> route_coverage.csv
    ├── 04_audit_gis_and_weather.py       # Phase 1: Audit IR_Tracks GIS & NOAA GHCNh station list
    ├── 05_join_delays_weather.py         # Phase 1: Train 15274 join -> sample_joined_dataset.csv
    ├── 06_baseline_leakfree_check.py     # Phase 1: Initial Ridge baseline & quality checks
    ├── 07_era5_cds_probe_and_fetch.py    # Phase 2: Probe CDS ERA5 API & fetch 0.25-deg ERA5 grid
    ├── cds_era5_download_template.py     # Phase 2: Standalone cdsapi NetCDF download script (needs key)
    ├── 08_audit_noaa_pres_wx.py          # Phase 2: Audit pres_wx_MW1 (FG/BR/HZ) & QC-clean NOAA data
    ├── 09_build_improved_join_and_quality.py # Phase 2: Multi-route midpoint NOAA + ERA5 join
    ├── 10_second_ml_experiment.py        # Phase 2: Single-split Naive/Ridge/XGBoost/CatBoost comparison
    ├── 11_audit_prediction_time_and_leakage.py # Phase 3: Prediction-time audit, causal history & operational features
    ├── 12_task3_experiments.py           # Phase 3: 3-fold rolling-origin experiments & journey bootstrap CIs
    ├── 13_collect_forecast_snapshot.py   # Phase 3: Initial 5-hub forecast snapshot prototype
    ├── 14_build_task4_multihorizon_dataset.py # Phase 4: Build H1/H3/H6/H12 causal dataset with origin fix
    ├── 15_collect_forecast_snapshot_v2.py# Phase 4: Reliable 124-cell forecast collector & health logger
    └── 16_task4_experiments.py           # Phase 4: Fair baselines, multi-horizon, paired CIs & fog stratification
```

## Windows PowerShell Setup (Python 3.11+)

```powershell
# 1. Verify Python 3.11 or newer
python --version

# 2. Create and activate a virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# If script execution is restricted in PowerShell:
# Set-ExecutionPolicy -ExecutionPolicy Bypass -Scope Process

# 3. Install dependencies
python -m pip install --upgrade pip
pip install -r requirements.txt
```

## Copernicus CDS API Credentials (Optional for Direct NetCDF Downloads)

1. Register at <https://cds.climate.copernicus.eu/> and accept the dataset terms on <https://cds.climate.copernicus.eu/datasets/reanalysis-era5-single-levels>.
2. Copy your token from <https://cds.climate.copernicus.eu/profile> and create `$env:USERPROFILE\.cdsapirc`:
   ```powershell
   @"
   url: https://cds.climate.copernicus.eu/api
   key: YOUR-PERSONAL-ACCESS-TOKEN
   "@ | Set-Content -Path "$env:USERPROFILE\.cdsapirc" -Encoding ASCII
   ```
3. Run:
   ```powershell
   pip install cdsapi>=0.7.0
   python scripts\cds_era5_download_template.py
   ```

## Reproducing All Experiments

### Phase 1 & Phase 2
```powershell
python scripts\01_fetch_sources.py
python scripts\02_audit_trains_topology.py
python scripts\03_audit_delay_datasets.py
python scripts\04_audit_gis_and_weather.py
python scripts\05_join_delays_weather.py
python scripts\06_baseline_leakfree_check.py
python scripts\07_era5_cds_probe_and_fetch.py
python scripts\08_audit_noaa_pres_wx.py
python scripts\09_build_improved_join_and_quality.py
python scripts\10_second_ml_experiment.py
```

### Phase 3 / Task 3
```powershell
python scripts\11_audit_prediction_time_and_leakage.py
python scripts\12_task3_experiments.py
```

### Phase 4 / Task 4
```powershell
# Build multi-horizon causal dataset (runs offline from data_cache/) and run experiments:
python scripts\14_build_task4_multihorizon_dataset.py
python scripts\16_task4_experiments.py

# Collect an immutable 124-cell forecast snapshot (requires internet access):
python scripts\15_collect_forecast_snapshot_v2.py
```

## Scheduling Winter Forecast Collection on Windows (Task Scheduler)

To capture immutable forecast snapshots 4 times daily at **00:30, 06:30, 12:30, and 18:30 IST** (assuming local Windows timezone is IST):

```powershell
$ProjectDir = "D:\amazon-hackathon\fog_guard\FogGuard-Data-Audit"
$PythonExe  = "$ProjectDir\.venv\Scripts\python.exe"  # or C:\Python313\python.exe
$ScriptPath = "$ProjectDir\scripts\15_collect_forecast_snapshot_v2.py"
$Action     = New-ScheduledTaskAction -Execute $PythonExe -Argument "`"$ScriptPath`"" -WorkingDirectory $ProjectDir

$Times = @("00:30", "06:30", "12:30", "18:30")
$Triggers = $Times | ForEach-Object { New-ScheduledTaskTrigger -Daily -At $_ }
$Settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries

Register-ScheduledTask -TaskName "FogGuard_Forecast_Snapshots" `
  -Action $Action -Trigger $Triggers -Settings $Settings `
  -Description "Collect 124-cell Open-Meteo winter weather forecast snapshots for FogGuard"
```

Verify scheduled runs in PowerShell with:
```powershell
Get-ScheduledTaskInfo -TaskName "FogGuard_Forecast_Snapshots"
Import-Csv .\task4_forecast_collection_health.csv | Format-Table -AutoSize
```
