# FogGuard GitHub Workflow & Data Safety Policy

## 1. Branching Strategy

- **`main` (Stable Branch):** Holds only verified baseline documentation, completed audit deliverables, and tested release milestones. **No member may push directly to `main`.**
- **`feature/fogguard-mvp` (Integration Branch):** Shared integration branch where verified member features converge via Pull Requests. **No member pushes directly to `feature/fogguard-mvp`.**
- **Four Individual Development Branches (created from `feature/fogguard-mvp`):**
  - `feature/member-1-backend` — Member 1 (`FG-006`–`FG-010`, plus Integration Lead setup)
  - `feature/member-2-ml` — Member 2 (`FG-011`–`FG-017`)
  - `feature/member-3-route-weather` — Member 3 (`FG-018`–`FG-026`)
  - `feature/member-4-frontend` — Member 4 (`FG-027`–`FG-035`)

## 2. Pull Request, Review & Synchronization Workflow

1. **Branch Synchronization (before starting work & before opening a PR):**
   ```powershell
   git fetch origin
   git merge origin/feature/fogguard-mvp
   ```
   Confirm tests pass after merging any upstream updates.
2. **Pull Request Target & Template:**
   - Every Pull Request from `feature/member-X-...` **must target `feature/fogguard-mvp`**.
   - Fill out all sections and checklist items in `.github/PULL_REQUEST_TEMPLATE.md` with honest test output and updated personal work log (`docs/team-logs/member-X-log.md`).
3. **Review & Merge Responsibilities:**
   - **Integration Lead (Member 1)** reviews all PRs for scope adherence, contract alignment (`docs/TEAM_API_CONTRACTS.md`), leakage safeguards, passing tests, and `.gitignore` hygiene before merging into `feature/fogguard-mvp`.
   - Changes affecting shared contracts require review from dependent members before merge.
4. **Conflict Resolution:**
   - Resolve conflicts locally by merging `origin/feature/fogguard-mvp` into your member branch (`git merge origin/feature/fogguard-mvp`), inspecting both sides carefully without overwriting another member's module without coordination, running all tests, and committing the merge resolution. Never resolve conflicts with `git push --force` or `git checkout --theirs/--ours` blindly.

## 3. Step-by-Step Commit & Push Rules

Every single step (`FG-XXX`) must follow this sequence:
1. Verify you are on your assigned branch (`git branch --show-current`) and synchronized with `origin/feature/fogguard-mvp`.
2. Inspect relevant existing files and explain planned changes.
3. Implement only the current step.
4. Run relevant tests and verify zero regressions.
5. Update your personal work log (`docs/team-logs/member-X-log.md`); the Integration Lead updates `docs/IMPLEMENTATION_LOG.md` and `docs/IMPLEMENTATION_PLAN.md` centrally.
6. Run safety checks before committing:
   ```powershell
   git status
   git diff --cached
   ```
   Confirm no secrets, credentials, `.venv`, or oversized raw datasets are staged.
7. Commit using Conventional Commit + Step ID format (`<type>(<scope>): <description> [FG-XXX]`):
   - `docs: add implementation roadmap [FG-003]`
   - `chore: add .gitignore and data-safety rules [FG-004]`
   - `docs: add four-member team collaboration guides [FG-005A]`
   - `feat(backend): add FastAPI health endpoint [FG-008]`
   - `fix(ml): prevent future data leakage [FG-016]`
   - `test(ml): validate H3 predictions [FG-013]`
8. Push strictly to your own remote branch (`origin/feature/member-X-...`) and verify on GitHub:
   ```powershell
   git push -u origin <your-member-branch>
   git ls-remote origin refs/heads/<your-member-branch>
   ```
9. Record the verified commit hash and push status in your log.

## 4. Non-Destructive Git Safety Rules

Never execute destructive commands that discard work or rewrite shared history:
- `git reset --hard` (prohibited)
- `git clean -fd` (prohibited)
- `git push --force` (prohibited)
- `git checkout .` (prohibited)

If a push fails due to authentication, network, or diverged histories, record the exact error in your log, resolve safely (`git fetch origin` + `git merge origin/<branch>` or credential refresh), and retry only after inspecting `git status`.

## 5. Large Dataset & Secret Exclusion Policy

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
