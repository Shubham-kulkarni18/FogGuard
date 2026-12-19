# Data and contract requirements — DRAFT

## Local inventory at integration revision 316c55b

[DATA_SETUP.md](../DATA_SETUP.md) is authoritative for setup. The inventory below reflects this checkout, not the original authoring machine. File presence was checked locally. Source fields come from the [audit](../../FogGuard-Data-Audit/data_audit_report.md) and [scripts](../../FogGuard-Data-Audit/scripts/), with numeric references identifying scripts. Raw types and Parquet contents were not independently verified. Paths are relative to FogGuard-Data-Audit/data_cache/ unless prefixed by ../.

The guide permits local regeneration following the [audit README](../../FogGuard-Data-Audit/README.md) and prerequisites for scripts 01–14, or a verified offline archive outside Git. Neither was obtained here. Request versions, checksums, permissions and canonical fixtures. Keep excluded data outside Git per [workflow §5](../GITHUB_WORKFLOW.md) and [ignore rules](../../.gitignore). FG-007 defines [backend requirements](../../backend/requirements.txt) separately. Data libraries and repository access are still pending FG-009.

### Untracked, ignored and locally absent

| Path | Purpose and minimum fields to verify | Source, licence per audit and regeneration |
|---|---|---|
| indian_railway_data/trains.json | Metadata and timetable. trainNumber, trainName, runningDays, completeOrderedRoute with stationCode, arrivalTime, departureTime. Check variants and endpoint clocks | prasenjit-27/Indian-Railway-Data, MIT, 01 then audit 02 |
| indian_railway_data/stations.json | Unique code, name, coordinates.latitude and longitude. Reject 293 audited placeholder pairs | Same MIT master, 01 then 02 |
| hf_delays/ntes_up_bihar_candidates.parquet | Dated replay. train_number_clean, start_date, seq, station_code, status, run_quality, scheduled_arrival, scheduled_departure, actual_arrival, actual_departure, arrival_reported, departure_reported, arrival_delay_min, departure_delay_min. Verify run uniqueness, offsets, flags and nullability | pjay-in/indian-railways-delays NTES 2026-10-10_, CC-BY-4.0, 01–03. Prefer over reconstructed Kaggle runs lacking report flags |
| rstgcn/IRN_edges.csv and rstgcn/train_routes_Sep2024.csv | Optional distance and topology check. from, to, distance and ordered route pairs. Confirm edition and mapping before use | KoyenaChowdhury/RSTGCN, 01–02. Citation requested, no SPDX licence established. Resolve rights first |
| india_geodata/IR_Tracks.parquet and india_geodata/IR_Stations.parquet | Optional GIS research. Geometry and sttncode, no reliable track endpoint keys | india-geodata infra/railways CC0 1.0, 01 and 04 |
| noaa_ghcnh/ghcnh-station-list.csv, noaa_ghcnh/by_year_2026/* and noaa_ghcnh/noaa_oct_dec_2026_cleaned.parquet | Retrospective QC only. Station, coordinates, UTC DATE, temperature, humidity, wind, visibility and pres_wx_MW1. Validate units and cadence | NOAA GHCNh open data, WMO caveats, 04 and 08 |
| era5_grid/era5_north_india_oct_dec_2026.parquet | Optional collector grid_lat/grid_lon list, hourly reanalysis only. Script 15 can derive cells from stations and NTES instead | Open-Meteo ERA5 archive CC-BY-4.0, 07. Direct CDS template requires separate credentials |
| ../improved_joined_dataset.csv, task3_causal_dataset.parquet and task4_multihorizon_dataset.parquet | Optional research references. Check segment keys, issue, horizon where applicable and separate targets. Supervised tables exclude missing outcomes and cannot supply full timelines | Derived NTES/NOAA/ERA5, confirm combined rights. Scripts 09, 11 and 14 respectively after prerequisites |

The first three inputs support dated routes and replay. Member 1 owns their loading. The excluded hf_delays/kaggle_winter_up_bihar_candidates.parquet and hf_delays/samples/ extracts are also absent. Reconstructed Kaggle delays do not establish observed outcomes. Historical publication timestamps remain NOT VERIFIED.

### Tracked, locally present and not ignored

- candidate_trains_up_bihar.csv and ../route_coverage.csv (02–03) supply train_number and selection context. ../sample_joined_dataset.csv (05) supplies journey_date, segment_sequence, endpoints, arrival and observation fields. Check headers and scope. No complete departure stream.
- forecast_snapshots/forecast_snapshot_20261218T043402Z.parquet (13, five hubs) and forecast_snapshots/forecast_snapshot_20261218T044447Z.parquet (15, 124 requested cells) are Open-Meteo samples. DATA_SETUP §7 records CC-BY-4.0 for non-commercial use. Confirm redistribution and service terms before further use. See [source fields](TEAM_COORDINATION_CHECKLIST.md) and [normalization](TECHNICAL_DESIGN.md).
- Within a prototype capture check point_id and valid time. Script 15 checks capture, requested grid_lat/grid_lon and valid time together. Confirm this version distinction against DATA_SETUP §7 before enforcing a common key. Filter for positive lead and check v2 is_future_forecast. ../task4_forecast_collection_health.csv records raw units for the v2 capture only. Neither capture start nor a success count proves completion time.
- ../task4_metrics_by_horizon.csv (16) supplies aggregate comparison by horizon, no per-run oracle. Derived reports have no separate redistribution grant established here. Confirm approved fixture subset and upstream attribution with lead.

The tracked snapshots start December 18, 2026. None overlap the October 8–December 12 benchmark. Return explicit missing forecast information there. No paid historical archive is available per DATA_SETUP §9. Never substitute current forecasts or ERA5. New snapshots are not automatically ignored.

## Shared interface register

FG-005A supplied the [team guide](../TEAM_COLLABORATION.md), [setup](../TEAM_MEMBER_SETUP.md), [API proposals](../TEAM_API_CONTRACTS.md) and dataset guide. All five API contracts are **DRAFT — NOT YET APPROVED** at 316c55b. No endpoints are implemented through FG-007. Fields above are source fields only.

| Contract and proposed operation | Status | Owners and open questions |
|---|---|---|
| 1 · Train Search · GET /api/v1/trains | DRAFT | Member 1. Confirm missing-cache metadata and separate journey listing |
| 2 · Route and Station Information · GET /api/v1/trains/{train_number}/route | DRAFT | Members 3 and 1. Confirm canonical stops, variants, occurrence mapping and geometry |
| 3 · Delay Prediction · POST /api/v1/predictions | DRAFT | Members 2 and 1. Confirm causal input allowlist, fallback, unavailable horizons and ETA owner |
| 4 · Weather Advisory · GET /api/v1/weather/advisory | DRAFT | Members 3 and 1. Confirm passage basis, coverage and partial results |
| 5 · Historical Replay · GET /api/v1/replay/{train_number}/{journey_date} | DRAFT | Members 3 and 1. Confirm unique run, cursor, missing reports and post-hoc isolation |

Member 3 co-owns Contracts 2, 4 and 5 with Member 1 handling API routing. Member 1 owns read-only repositories including snapshot access under FG-009. Internal method signatures, errors and availability metadata remain unapproved. Member 3 must reuse this layer without duplicating loaders. Contract approval requires producer and consumer review, recorded sign-off and revision history.

## Questions before integration

- **Member 1** — Which repository calls, run keys, schedule versions, aliases, timestamp provenance and error types will be available? Can you supply a small dated fixture and snapshot reader contract?
- **Member 2** — Which fields and history cutoff are enforced per issue? Who computes ETA, how are unavailable horizons and fallback reported, and can you provide frozen reference outputs?
- **Member 4** — Can every replay view retain the banner, distinguish schedule, prediction and observation, show both forecast times in IST and render nulls and partial results?
- **Integration lead** — Confirm fixture rights, simulation assumptions, forecast completion evidence, operational freshness, tolerance, retention and advisory review. Which detailed acceptance checks apply?

Wait for relevant owner approval before integrated services. No independent shared contract edits.
