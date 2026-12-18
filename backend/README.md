# FogGuard Backend

Modular FastAPI backend structure for FogGuard (`FG-006`).

> **Current Status:** Directory skeleton created in `FG-006` only. Virtual environment and FastAPI dependencies (`FG-007`), FastAPI app initialization & `/health` endpoint (`FG-008`), dataset loading (`FG-009`), train/journey listing APIs (`FG-010`), prediction engine (`FG-011`–`FG-017`), historical replay (`FG-018`–`FG-021`), and weather advisory (`FG-022`–`FG-026`) have not been implemented yet.  
> All shared schemas in [`docs/TEAM_API_CONTRACTS.md`](../docs/TEAM_API_CONTRACTS.md) remain **`DRAFT — NOT YET APPROVED`**.

---

## Directory Structure & Responsibilities

```text
backend/
├── app/
│   ├── __init__.py          # Backend application package marker
│   ├── main.py              # Application entrypoint skeleton (FastAPI app deferred to FG-008)
│   ├── api/                 # HTTP endpoints and FastAPI routers
│   ├── core/                # Application configuration and shared settings
│   ├── schemas/             # Pydantic request and response validation models
│   ├── services/            # Business logic (ML predictions, replay, weather advisory)
│   └── repositories/        # Read-only dataset access and local cache loading
├── tests/                   # Automated unit, contract, and leakage-prevention tests
└── README.md                # Backend architecture overview
```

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
