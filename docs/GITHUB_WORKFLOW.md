# FogGuard GitHub Workflow & Data Safety Policy

## 1. Branching Strategy

- **`main` (Stable Branch):** Holds only verified baseline documentation, completed audit deliverables, and tested release milestones. Never push incomplete experimental work directly to `main`.
- **`feature/fogguard-mvp` (Active Development Branch):** All MVP implementation steps (`FG-006` onward) are developed, tested, committed, and pushed here before any merge into `main`.

## 2. Step-by-Step Commit & Push Rules

Every single step (`FG-XXX`) must follow this sequence:
1. Inspect relevant existing files and explain planned changes.
2. Implement only the current step.
3. Run relevant tests and verify zero regressions.
4. Update `docs/IMPLEMENTATION_LOG.md` and `docs/IMPLEMENTATION_PLAN.md`.
5. Run safety checks before committing:
   ```powershell
   git status
   git diff --cached
   ```
   Confirm no secrets, credentials, `.venv`, or oversized raw datasets are staged.
6. Commit using Conventional Commit + Step ID format:
   - `docs: add implementation roadmap [FG-003]`
   - `chore: add .gitignore and data-safety rules [FG-004]`
   - `feat(backend): add FastAPI health endpoint [FG-008]`
   - `fix(ml): prevent future data leakage [FG-016]`
   - `test(ml): validate H3 predictions [FG-013]`
7. Push to GitHub and verify the remote branch contains the commit:
   ```powershell
   git push -u origin <branch>
   git ls-remote origin refs/heads/<branch>
   ```
8. Record the verified commit hash and push status in `docs/IMPLEMENTATION_LOG.md`.

## 3. Non-Destructive Safety Rules

Never execute destructive commands that discard work or rewrite shared history:
- `git reset --hard` (prohibited)
- `git clean -fd` (prohibited)
- `git push --force` (prohibited)
- `git checkout .` (prohibited)

If a push fails due to authentication, network, or diverged histories, record the error in `docs/IMPLEMENTATION_LOG.md`, resolve safely (`git pull --rebase` or credential refresh), and retry only after inspecting `git status`.

## 4. Large Dataset & Secret Exclusion Policy

The following files are excluded via `.gitignore` and **must never be pushed to GitHub**:
- Python virtual environments (`.venv/`, `venv/`), bytecode (`__pycache__/`, `*.pyc`), training logs (`catboost_info/`), Node builds (`node_modules/`, `.next/`).
- Credentials and secrets (`.env`, `.env.*`, `.cdsapirc`, `*.pem`, `*.key`, `*secret*`, `*credentials*`).
- Large raw & cached datasets inside `FogGuard-Data-Audit/data_cache/` (regenerable via `FogGuard-Data-Audit/scripts/`):

| Excluded Local Path | Size | Original Source | How to Regenerate Locally |
| :--- | :---: | :--- | :--- |
| `FogGuard-Data-Audit/data_cache/indian_railway_data/trains.json` | 92.2 MB | `github.com/prasenjit-27/Indian-Railway-Data` (MIT) | `python FogGuard-Data-Audit\scripts\01_fetch_sources.py` |
| `FogGuard-Data-Audit/data_cache/indian_railway_data/stations.json` | 1.8 MB | `github.com/prasenjit-27/Indian-Railway-Data` (MIT) | `python FogGuard-Data-Audit\scripts\01_fetch_sources.py` |
| `FogGuard-Data-Audit/data_cache/rstgcn/*` | ~111 MB | `github.com/KoyenaChowdhury/RSTGCN` | `python FogGuard-Data-Audit\scripts\01_fetch_sources.py` |
| `FogGuard-Data-Audit/data_cache/hf_delays/*` | ~31 MB | `huggingface.co/datasets/pjay-in/indian-railways-delays` (CC-BY-4.0) | `python FogGuard-Data-Audit\scripts\03_audit_delay_datasets.py` |
| `FogGuard-Data-Audit/data_cache/india_geodata/*` | ~16 MB | `github.com/yashveeeeeeer/india-geodata` (`infra/railways`, CC0-1.0) | `python FogGuard-Data-Audit\scripts\01_fetch_sources.py` |
| `FogGuard-Data-Audit/data_cache/noaa_ghcnh/by_year_2026/*`, `ghcnh-station-list.csv`, `noaa_oct_dec_2026_cleaned.parquet` | ~11 MB | `s3://noaa-ghcnh-pds/` (`us-east-1`) | `python FogGuard-Data-Audit\scripts\04_audit_gis_and_weather.py` & `08_audit_noaa_pres_wx.py` |
| `FogGuard-Data-Audit/data_cache/era5_grid/*` | 2.9 MB | Open-Meteo Historical Archive (`models=era5`, CC-BY-4.0) | `python FogGuard-Data-Audit\scripts\07_era5_cds_probe_and_fetch.py` |
| `FogGuard-Data-Audit/data_cache/task3_causal_dataset.parquet`, `task4_multihorizon_dataset.parquet` | 4.3 MB | Derived locally from NTES + NOAA + ERA5 | `python FogGuard-Data-Audit\scripts\11_audit_prediction_time_and_leakage.py` & `14_build_task4_multihorizon_dataset.py` |
| `FogGuard-Data-Audit/improved_joined_dataset.csv` | 5.8 MB | Derived Phase 2 multi-route joined table | `python FogGuard-Data-Audit\scripts\09_build_improved_join_and_quality.py` |

Small, essential audit reports, comparison CSVs, sample joined outputs (`sample_joined_dataset.csv`), audit JSON summaries (`data_cache/*.json`), and initial sample forecast snapshots (`data_cache/forecast_snapshots/forecast_snapshot_20261218T*.parquet`) **are tracked in Git** to preserve reproducibility.
