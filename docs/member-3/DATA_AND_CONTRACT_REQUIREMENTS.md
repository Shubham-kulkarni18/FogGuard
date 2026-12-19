# Data and contract requirements — DRAFT

## Local inventory at integration revision a911c02

[DATA_SETUP.md](../DATA_SETUP.md) is authoritative for setup. The inventory below reflects this checkout, not the original authoring machine. File presence was checked locally. Source fields come from the [audit](../../FogGuard-Data-Audit/data_audit_report.md) and [scripts](../../FogGuard-Data-Audit/scripts/), with numeric references identifying scripts. Raw types and Parquet contents were not independently verified. Paths are relative to FogGuard-Data-Audit/data_cache/ unless prefixed by ../.

The guide permits local regeneration following the [audit README](../../FogGuard-Data-Audit/README.md) and prerequisites for scripts 01–14, or a verified offline archive outside Git. Neither was obtained here. Request versions, checksums, permissions and canonical fixtures. Keep excluded data outside Git per [workflow §5](../GITHUB_WORKFLOW.md) and [ignore rules](../../.gitignore). FG-007 defines [backend requirements](../../backend/requirements.txt) separately. FG-009 adds pyarrow~=23.0.1 and railway repositories.

### Untracked, ignored and locally absent

| Path | Purpose and minimum fields to verify | Source, licence per audit and regeneration |
|---|---|---|
| indian_railway_data/trains.json | Metadata and timetable. trainNumber, trainName, runningDays, completeOrderedRoute with stationCode, arrivalTime, departureTime. Check variants and endpoint clocks | prasenjit-27/Indian-Railway-Data, MIT, 01 then audit 02 |
| indian_railway_data/stations.json | Unique code, name, coordinates.latitude and longitude. Reject 293 audited placeholder pairs | Same MIT master, 01 then 02 |
| hf_delays/ntes_up_bihar_candidates.parquet | Dated replay. train_number, source_file, start_date, seq, station_code, status, run_quality, scheduled_arrival, scheduled_departure, actual_arrival, actual_departure, arrival_reported, departure_reported, arrival_delay_min, departure_delay_min. Verify run uniqueness, offsets, flags and nullability | pjay-in/indian-railways-delays NTES 2026-10-10_, CC-BY-4.0, 01–03. Prefer over reconstructed Kaggle runs lacking report flags |
| rstgcn/IRN_edges.csv and rstgcn/train_routes_Sep2024.csv | Optional distance and topology check. from, to, distance and ordered route pairs. Confirm edition and mapping before use | KoyenaChowdhury/RSTGCN, 01–02. Citation requested, no SPDX licence established. Resolve rights first |
| india_geodata/IR_Tracks.parquet and india_geodata/IR_Stations.parquet | Optional GIS research. Geometry and sttncode, no reliable track endpoint keys | india-geodata infra/railways CC0 1.0, 01 and 04 |
| noaa_ghcnh/ghcnh-station-list.csv, noaa_ghcnh/by_year_2026/* and noaa_ghcnh/noaa_oct_dec_2026_cleaned.parquet | Retrospective QC only. Station, coordinates, UTC DATE, temperature, humidity, wind, visibility and pres_wx_MW1. Validate units and cadence | NOAA GHCNh open data, WMO caveats, 04 and 08 |
| era5_grid/era5_north_india_oct_dec_2026.parquet | Optional collector grid_lat/grid_lon list, hourly reanalysis only. Script 15 can derive cells from stations and NTES instead | Open-Meteo ERA5 archive CC-BY-4.0, 07. Direct CDS template requires separate credentials |
| ../improved_joined_dataset.csv, task3_causal_dataset.parquet and task4_multihorizon_dataset.parquet | Optional research references. Check segment keys, issue, horizon where applicable and separate targets. Supervised tables exclude missing outcomes and cannot supply full timelines | Derived NTES/NOAA/ERA5, confirm combined rights. Scripts 09, 11 and 14 respectively after prerequisites |

The first three inputs support dated routes and replay. Member 1 owns their loading. The excluded hf_delays/kaggle_winter_up_bihar_candidates.parquet and hf_delays/samples/ extracts are also absent. Reconstructed Kaggle delays do not establish observed outcomes. The audited extract lacks publication timestamps.

### Tracked, locally present and not ignored

- candidate_trains_up_bihar.csv and ../route_coverage.csv (02–03) supply train_number and selection context. ../sample_joined_dataset.csv (05) supplies journey_date, segment_sequence, endpoints, arrival and observation fields. Check headers and scope. No complete departure stream.
- forecast_snapshots/forecast_snapshot_20261218T043402Z.parquet (13, five hubs) and forecast_snapshots/forecast_snapshot_20261218T044447Z.parquet (15, 124 requested cells) are Open-Meteo samples. DATA_SETUP §7 records CC-BY-4.0 for non-commercial use. Confirm redistribution and service terms before further use. See [source fields](TEAM_COORDINATION_CHECKLIST.md) and [normalization](TECHNICAL_DESIGN.md).
- Within a prototype capture check point_id and valid time. Script 15 checks capture, requested grid_lat/grid_lon and valid time together. Confirm this version distinction against DATA_SETUP §7 before enforcing a common key. Filter for positive lead and check v2 is_future_forecast. ../task4_forecast_collection_health.csv records raw units for the v2 capture only. Neither capture start nor a success count proves completion time.
- ../task4_metrics_by_horizon.csv (16) supplies aggregate comparison by horizon, no per-run oracle. Derived reports have no separate redistribution grant established here. Confirm approved fixture subset and upstream attribution with lead.

The tracked snapshots start December 18, 2026. None overlap the October 8–December 12 benchmark. Return explicit missing forecast information there. No paid historical archive is available per DATA_SETUP §9. Never substitute current forecasts or ERA5. New snapshots are not automatically ignored.

## FG-009 handoff at a911c02

### Verified compatible by source inspection

[DataSettings.from_env()](../../backend/app/core/data_config.py) (15–55) builds frozen Path fields data_cache_dir, stations_path, trains_path and ntes_delays_path. FOGGUARD_DATA_CACHE_DIR overrides the default cache root above. FOGGUARD_STATIONS_PATH, FOGGUARD_TRAINS_PATH and FOGGUARD_NTES_DELAYS_PATH override individual files. Pass the corresponding Path explicitly. [Settings](../../backend/app/core/config.py) holds app metadata and health status separately.

[Package exports](../../backend/app/repositories/__init__.py) expose three cached readers. Each provides a path property (Path) and clear_cache() → None. JSON masters must be UTF-8 lists of objects. Both master readers expose count() → int and load_count. Historical reads use PyArrow and read_count.

| Reader | Public methods and results |
|---|---|
| [StationRepository(stations_path: Path)](../../backend/app/repositories/stations.py) 21–127 | load_all() → dict[str, StationRecord], get_by_code(code: str) → StationRecord or None, list_stations(valid_coords_only: bool = False) → list[StationRecord] sorted by code. Trim and uppercase codes. Missing, nonnumeric, zero-pair or out-of-bounds coordinates become null with a reason. |
| [TrainRepository(trains_path: Path)](../../backend/app/repositories/trains.py) 45–230 | load_all() → dict[str, TrainRecord], get_by_number(train_number: str) → TrainRecord or None, search(query: str or None = None) → list[TrainRecord] sorted by number with partial case-insensitive name/number matching. Trimming preserves existing leading zeros without padding. |
| [HistoricalJourneyRepository(delays_parquet_path: Path)](../../backend/app/repositories/journeys.py) 79–308 | has_publication_timestamp_column() → bool, list_journey_dates(train_number: str) → tuple[date, ...] sorted and unique, get_journey(train_number: str, start_date: date) → HistoricalJourneyRecord or None, get_journeys_for_train(train_number: str, limit: int or None = None) → list[HistoricalJourneyRecord] in date order. |

[RepositoryError](../../backend/app/repositories/exceptions.py) extends RuntimeError. DatasetNotFoundError indicates absent data on load. DatasetMalformedError covers parse and schema failures including missing required columns or blank historical station codes. Empty lookup keys and absent records return None for single lookups, absent dates yield an empty tuple. Invalid seq conversion can raise TypeError or ValueError directly. Do not conflate lookup misses with data failures.

### Implemented internal models, proposed for shared use

[railway.py](../../backend/app/schemas/railway.py) defines frozen Pydantic records. Types below follow the source. A union with None permits null. ArrivalObservationType permits reported_actual, estimated_unreported or missing.

- **StationRecord** (line 21) — `code: str`, `name: str | None`, `state: str | None`, `zone: str | None`, `address: str | None`, `latitude: float | None`, `longitude: float | None`, `has_valid_coordinates: bool`, `coordinate_issue: str | None`.

- **RouteStopRecord** (line 37) — `sequence: int`, `station_code: str`, `station_name: str`, `arrival_time: str | None`, `departure_time: str | None`, `journey_day: int | None`, `distance_km: float | None`, `is_commercial_halt: bool`, `is_repeated_station: bool`.

- **TrainRecord** (line 53) — `train_number: str`, `train_name: str | None`, `train_type: str | None`, `source_code: str | None`, `source_name: str | None`, `destination_code: str | None`, `destination_name: str | None`, `overall_distance_km: float | None`, `running_days: dict[str, bool]`, `stops: tuple[RouteStopRecord, ...]`, `has_repeated_stations: bool`, `is_incomplete_route: bool`, `route_warnings: tuple[str, ...]`.

- **JourneyStopObservation** (line 73) — `train_number: str`, `train_name: str | None`, `category: str | None`, `start_date: date`, `status: str | None`, `sequence: int`, `station_code: str`, `scheduled_arrival: datetime | None`, `scheduled_departure: datetime | None`, `actual_arrival: datetime | None`, `estimated_arrival: datetime | None`, `actual_departure: datetime | None`, `arrival_reported: bool | None`, `departure_reported: bool | None`, `arrival_delay_min: float | None`, `estimated_arrival_delay_min: float | None`, `departure_delay_min: float | None`, `arrival_observation_type: ArrivalObservationType`, `run_quality: float | None`, `source_file: str | None`, `report_published_at: datetime | None`.

- **HistoricalJourneyRecord** (line 102) — `train_number: str`, `start_date: date`, `status: str | None`, `run_quality: float | None`, `stop_count: int`, `reported_arrival_count: int`, `estimated_arrival_count: int`, `missing_arrival_count: int`, `has_repeated_stations: bool`, `has_publication_timestamp: bool`, `source_files: tuple[str, ...]`, `observations: tuple[JourneyStopObservation, ...]`.

### Corrections and remaining decisions

- **Requires documentation correction.** journeys.py:18–41 and 101–126 require train_number and source_file even when train_number_clean is present. The clean column is preferred for filtering if present. Optional columns are train_number_clean, train_name, category and report_published_at. The internal key is (trimmed train number, start_date). All matching rows are grouped and sorted by integer seq. No additional variant key or sequence uniqueness guarantee exists.
- **Verified compatible.** journeys.py:203–294 keeps actual arrivals only for true reports. False with time or delay yields estimated fields only. Other unreported arrivals are missing. Actual departure and delay require departure_reported true. A true flag alone cannot guarantee a usable value. Datetimes pass through without UTC conversion or timezone checks. Non-datetime values become None. Validate offsets before comparing cutoffs.
- **Not implemented upstream.** No alias lookup, verified commercial reindexing, report-time projection, forecast reader or FG-010 HTTP listings in this revision. FG-018 can reuse dated retrieval and ordered observations. FG-019 still needs separate segment and progression logic.
- **Requires formal contract approval.** Resolve same-date variants, missing names, repeated occurrences, incomplete routes, display sequences and API errors with the owners. Do not expose unrestricted records to predictors.
- **Requires additional data verification.** DATA_SETUP lines 22 and 74 report blank master names, 344 trains with repeats and no publication column in the audited NTES extract. Column presence controls has_publication_timestamp even if a row has null report_published_at. Neither source_file nor event time proves availability. [Upstream fixtures](../../backend/tests/test_repositories.py) generate temporary JSON and Parquet including repeats and estimates. These fixtures and tracked audit samples do not establish coverage in this checkout.

## Shared interface register

FG-005A supplied the [team guide](../TEAM_COLLABORATION.md), [setup](../TEAM_MEMBER_SETUP.md), [API proposals](../TEAM_API_CONTRACTS.md) and dataset guide. All five API contracts are **DRAFT — NOT YET APPROVED** at a911c02. FG-008 exposes /health. The five proposed HTTP operations remain unimplemented.

| Contract and proposed operation | Status | Owners and open questions |
|---|---|---|
| 1 · Train Search · GET /api/v1/trains | DRAFT | Member 1. Confirm missing-cache metadata and separate journey listing |
| 2 · Route and Station Information · GET /api/v1/trains/{train_number}/route | DRAFT | Members 3 and 1. Confirm canonical stops, variants, occurrence mapping and geometry |
| 3 · Delay Prediction · POST /api/v1/predictions | DRAFT | Members 2 and 1. Confirm causal input allowlist, fallback, unavailable horizons and ETA owner |
| 4 · Weather Advisory · GET /api/v1/weather/advisory | DRAFT | Members 3 and 1. Confirm passage basis, coverage and partial results |
| 5 · Historical Replay · GET /api/v1/replay/{train_number}/{journey_date} | DRAFT | Members 3 and 1. Confirm unique run, cursor, missing reports and post-hoc isolation |

Member 3 co-owns Contracts 2, 4 and 5 with Member 1 handling API routing. Member 1 owns railway repositories. Confirm the future snapshot reader boundary separately. Member 3 must reuse this layer without duplicating loaders. Contract approval requires producer and consumer review, recorded sign-off and revision history.

## Questions before integration

- **Member 1** — How should FG-010 expose dated keys, variants, schedule versions, aliases and repository failures? Can you supply a small dated fixture and snapshot reader contract?
- **Member 2** — Which fields and history cutoff are enforced per issue? Who computes ETA, how are unavailable horizons and fallback reported, and can you provide frozen reference outputs?
- **Member 4** — Can every replay view retain the banner, distinguish schedule, prediction and observation, show both forecast times in IST and render nulls and partial results?
- **Integration lead** — Confirm fixture rights, simulation assumptions, forecast completion evidence, operational freshness, tolerance, retention and advisory review. Which detailed acceptance checks apply?

Wait for relevant owner approval before integrated services. No independent shared contract edits.
