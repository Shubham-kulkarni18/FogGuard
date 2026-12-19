# FogGuard Backend

Modular FastAPI backend structure (`FG-006`), Python environment (`FG-007`), FastAPI application + `/health` endpoint (`FG-008`), and read-only railway dataset repositories (`FG-009`) for FogGuard.

> **Current Status:** Backend structure (`FG-006`), Python `3.13.5` `.venv` + dependencies (`FG-007`, including `pyarrow~=23.0.1`), `GET /health` (`FG-008`), and read-only train/station/historical-journey repositories (`FG-009`) are implemented. Train and journey listing APIs (`FG-010`), prediction engine (`FG-011`–`FG-017`), historical replay (`FG-018`–`FG-021`), and weather advisory (`FG-022`–`FG-026`) have not been implemented yet.  
> All shared schemas in [`docs/TEAM_API_CONTRACTS.md`](../docs/TEAM_API_CONTRACTS.md) remain **`DRAFT — NOT YET APPROVED`**.

---

## Python Environment Setup (Windows PowerShell)

- **Supported Python:** `Python 3.11+` (verified on **`Python 3.13.5`** on Windows).
- **Virtual environment path:** `backend/.venv/` (excluded from Git via `.gitignore`).

```powershell
# 1. Navigate to the backend directory
cd backend

# 2. Verify Python version (3.11+)
python --version

# 3. Create the virtual environment (do NOT commit .venv)
python -m venv .venv

# 4. Activate the virtual environment in PowerShell
.\.venv\Scripts\Activate.ps1
# If script execution is blocked for the current session:
# Set-ExecutionPolicy -ExecutionPolicy Bypass -Scope Process

# 5. Upgrade pip (optional) and install pinned backend dependencies
python -m pip install -r requirements.txt
```

### Verification Commands

Run inside the activated `backend\.venv`:

```powershell
# Verify installed dependency imports and versions
python -c "import fastapi, uvicorn, pydantic, pytest, httpx; print(fastapi.__version__, uvicorn.__version__, pydantic.__version__, pytest.__version__, httpx.__version__)"

# Verify pytest CLI and run backend tests
pytest --version
python -m pytest -v

# Start the local FastAPI server (from backend/ with .venv active)
uvicorn app.main:app --reload
# Health check endpoint: GET http://127.0.0.1:8000/health -> {"status": "healthy"}

# Verify syntax compilation of backend Python modules
Get-ChildItem -Recurse -Filter "*.py" app, tests | ForEach-Object { python -m py_compile $_.FullName }
```

---

## Directory Structure & Responsibilities

```text
backend/
├── .venv/                   # Local virtual environment (gitignored — do not commit)
├── requirements.txt         # Pinned compatible backend dependencies (FG-007)
├── app/
│   ├── __init__.py          # Backend application package marker
│   ├── main.py              # FastAPI app factory & router registration (FG-008)
│   ├── api/
│   │   ├── __init__.py
│   │   └── health.py        # GET /health endpoint returning {"status": "healthy"}
│   ├── core/
│   │   ├── __init__.py
│   │   ├── config.py        # Application Settings dataclass (FG-008)
│   │   └── data_config.py   # Env-configurable dataset paths (FG-009)
│   ├── schemas/
│   │   ├── __init__.py
│   │   ├── health.py        # Pydantic HealthResponse model (FG-008)
│   │   └── railway.py       # Proposed internal canonical repository schemas (FG-009)
│   ├── services/            # Business logic (ML predictions, replay, weather advisory)
│   └── repositories/        # Read-only cached dataset access (FG-009)
│       ├── __init__.py
│       ├── exceptions.py    # DatasetNotFoundError, DatasetMalformedError
│       ├── stations.py      # StationRepository (stations.json)
│       ├── trains.py        # TrainRepository (trains.json)
│       └── journeys.py      # HistoricalJourneyRepository (NTES Parquet)
├── tests/
│   ├── __init__.py
│   ├── test_health.py       # App import, /health 200 payload, and route-scope tests
│   └── test_repositories.py # Fixture-based tests for all FG-009 repositories
└── README.md                # Backend setup and architecture overview
```

### Configurable Dataset Path Environment Variables (`FG-009`)

Defaults resolve relative to the repository root (`FogGuard-Data-Audit/data_cache/`); override via environment variables without hardcoding machine paths:

- `FOGGUARD_DATA_CACHE_DIR`
- `FOGGUARD_STATIONS_PATH`
- `FOGGUARD_TRAINS_PATH`
- `FOGGUARD_NTES_DELAYS_PATH`

### Package Boundaries

- **`app/api/`:** HTTP route definitions, query/path parameter parsing, and response status handling (`Member 1`, integrating modules from `Members 2 & 3`). No business logic or direct file I/O should live here.
- **`app/core/`:** Centralized runtime settings (local dataset directory paths, environment flags, horizon constraints keeping `H1`/`H3`/`H6` active and `H12` experimental) and shared exceptions (`Member 1`).
- **`app/schemas/`:** Request and response validation schemas aligned strictly with approved contracts in `docs/TEAM_API_CONTRACTS.md` (preserving `DEMO / HISTORICAL REPLAY MODE` and advisory-only weather flags).
- **`app/services/`:** Domain business logic, cleanly isolated by team ownership:
  - Delay prediction engine (`2_hist_segment_adj_persistence`, `Member 2`, `FG-011`–`FG-017`)
  - Historical station-by-station replay (`Member 3`, `FG-018`–`FG-021`)
  - Advisory weather snapshot matching (`Member 3`, `FG-022`–`FG-026`)
- **`app/repositories/`:** Data-access layer reading validated local datasets (`stations.json`, `trains.json`, `ntes_up_bihar_candidates.parquet`, immutable forecast snapshots) per `docs/DATA_SETUP.md` (`Member 1`, `FG-009`).
- **`tests/`:** Automated backend, API, causal leakage-prevention, and replay validation tests.
