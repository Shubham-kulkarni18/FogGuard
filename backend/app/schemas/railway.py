"""Canonical read-only railway and historical journey schemas (FG-009).

NOTE: These internal repository schemas are grounded in verified source files
(`stations.json`, `trains.json`, `ntes_up_bihar_candidates.parquet`). They are
PROPOSED internal representations — shared HTTP API contracts in
`docs/TEAM_API_CONTRACTS.md` remain DRAFT until formally approved by the team.
"""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

ArrivalObservationType = Literal[
    "reported_actual",
    "estimated_unreported",
    "missing",
]


class StationRecord(BaseModel):
    """Canonical station record normalized from Indian-Railway-Data stations.json."""

    model_config = ConfigDict(frozen=True)

    code: str
    name: str | None = None
    state: str | None = None
    zone: str | None = None
    address: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    has_valid_coordinates: bool
    coordinate_issue: str | None = None


class RouteStopRecord(BaseModel):
    """Single ordered stop along a train route from trains.json."""

    model_config = ConfigDict(frozen=True)

    sequence: int
    station_code: str
    station_name: str
    arrival_time: str | None = None
    departure_time: str | None = None
    journey_day: int | None = None
    distance_km: float | None = None
    is_commercial_halt: bool
    is_repeated_station: bool = False


class TrainRecord(BaseModel):
    """Canonical train and route metadata from Indian-Railway-Data trains.json."""

    model_config = ConfigDict(frozen=True)

    train_number: str
    train_name: str | None = None
    train_type: str | None = None
    source_code: str | None = None
    source_name: str | None = None
    destination_code: str | None = None
    destination_name: str | None = None
    overall_distance_km: float | None = None
    running_days: dict[str, bool] = Field(default_factory=dict)
    stops: tuple[RouteStopRecord, ...] = ()
    has_repeated_stations: bool = False
    is_incomplete_route: bool = False
    route_warnings: tuple[str, ...] = ()


class JourneyStopObservation(BaseModel):
    """Historical NTES stop observation keeping actual vs estimated arrivals separate."""

    model_config = ConfigDict(frozen=True)

    train_number: str
    train_name: str | None = None
    category: str | None = None
    start_date: date
    status: str | None = None
    sequence: int
    station_code: str
    scheduled_arrival: datetime | None = None
    scheduled_departure: datetime | None = None
    actual_arrival: datetime | None = None
    estimated_arrival: datetime | None = None
    actual_departure: datetime | None = None
    arrival_reported: bool | None = None
    departure_reported: bool | None = None
    arrival_delay_min: float | None = None
    estimated_arrival_delay_min: float | None = None
    departure_delay_min: float | None = None
    arrival_observation_type: ArrivalObservationType
    run_quality: float | None = None
    source_file: str | None = None
    # NTES Parquet does not provide a report publication / poll timestamp.
    report_published_at: datetime | None = None


class HistoricalJourneyRecord(BaseModel):
    """Grouped historical run for one (train_number, start_date)."""

    model_config = ConfigDict(frozen=True)

    train_number: str
    start_date: date
    status: str | None = None
    run_quality: float | None = None
    stop_count: int
    reported_arrival_count: int
    estimated_arrival_count: int
    missing_arrival_count: int
    has_repeated_stations: bool = False
    has_publication_timestamp: bool = False
    source_files: tuple[str, ...] = ()
    observations: tuple[JourneyStopObservation, ...] = ()
