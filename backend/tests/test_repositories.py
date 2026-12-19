"""Fixture-based automated tests for FG-009 railway dataset repositories."""

from datetime import date, datetime, timedelta, timezone
import json
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from app.core.data_config import DataSettings
from app.repositories import (
    DatasetMalformedError,
    DatasetNotFoundError,
    HistoricalJourneyRepository,
    StationRepository,
    TrainRepository,
)

IST = timezone(timedelta(hours=5, minutes=30))


def _write_json(path: Path, payload: object) -> Path:
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def _write_sample_ntes_parquet(path: Path, include_pub_ts: bool = False) -> Path:
    rows = {
        "train_number": ["15274", "15274", "15274", "15274"],
        "train_number_clean": ["15274", "15274", "15274", "15274"],
        "train_name": ["Satyagraha Express"] * 4,
        "category": ["MEX"] * 4,
        "start_date": [date(2026, 12, 8)] * 4,
        "status": ["completed"] * 4,
        "seq": [1, 2, 3, 4],
        "station_code": ["DLI", "LKO", "GD", "LKO"],
        "scheduled_arrival": [
            None,
            datetime(2026, 12, 8, 17, 15, tzinfo=IST),
            datetime(2026, 12, 8, 20, 0, tzinfo=IST),
            datetime(2026, 12, 8, 22, 0, tzinfo=IST),
        ],
        "scheduled_departure": [
            datetime(2026, 12, 8, 10, 0, tzinfo=IST),
            datetime(2026, 12, 8, 17, 25, tzinfo=IST),
            datetime(2026, 12, 8, 20, 10, tzinfo=IST),
            None,
        ],
        "actual_arrival": [
            None,
            datetime(2026, 12, 8, 17, 45, tzinfo=IST),
            datetime(2026, 12, 8, 21, 0, tzinfo=IST),  # estimated when arrival_reported=False
            None,
        ],
        "actual_departure": [
            datetime(2026, 12, 8, 10, 5, tzinfo=IST),
            datetime(2026, 12, 8, 17, 55, tzinfo=IST),
            None,
            None,
        ],
        "arrival_reported": [False, True, False, None],
        "departure_reported": [True, True, False, None],
        "arrival_delay_min": [None, 30.0, 60.0, None],
        "departure_delay_min": [5.0, 30.0, None, None],
        "run_quality": [0.99, 0.99, 0.99, 0.99],
        "source_file": ["data/2026/12/2026-12-08.parquet"] * 4,
    }
    if include_pub_ts:
        rows["report_published_at"] = [datetime(2026, 12, 9, 1, 0, tzinfo=timezone.utc)] * 4

    table = pa.table(rows)
    pq.write_table(table, path)
    return path


def test_data_settings_env_override_and_defaults(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    defaults = DataSettings.from_env()
    assert defaults.stations_path.name == "stations.json"
    assert defaults.trains_path.name == "trains.json"
    assert defaults.ntes_delays_path.name == "ntes_up_bihar_candidates.parquet"

    custom_cache = tmp_path / "custom_cache"
    monkeypatch.setenv("FOGGUARD_DATA_CACHE_DIR", str(custom_cache))
    monkeypatch.delenv("FOGGUARD_STATIONS_PATH", raising=False)
    monkeypatch.delenv("FOGGUARD_TRAINS_PATH", raising=False)
    monkeypatch.delenv("FOGGUARD_NTES_DELAYS_PATH", raising=False)

    overridden = DataSettings.from_env()
    assert overridden.data_cache_dir == custom_cache
    assert overridden.stations_path == custom_cache / "indian_railway_data" / "stations.json"


def test_station_repository_normalization_caching_and_errors(tmp_path: Path) -> None:
    stations_file = _write_json(
        tmp_path / "stations.json",
        [
            {
                "code": " lko ",
                "name": "Lucknow Charbagh",
                "state": "",
                "zone": "NR",
                "address": "Lucknow",
                "coordinates": {"latitude": 26.8318, "longitude": 80.9191},
            },
            {
                "code": "ZERO",
                "name": "Placeholder",
                "state": "",
                "zone": "",
                "address": "",
                "coordinates": {"latitude": 0.0, "longitude": 0.0},
            },
            {
                "code": "OOB",
                "name": "Outside India",
                "state": "",
                "zone": "",
                "address": "",
                "coordinates": {"latitude": 51.5, "longitude": -0.1},
            },
        ],
    )

    repo = StationRepository(stations_file)
    lko = repo.get_by_code("lko")
    assert lko is not None
    assert lko.code == "LKO"
    assert lko.state is None
    assert lko.has_valid_coordinates is True
    assert lko.coordinate_issue is None

    zero = repo.get_by_code("ZERO")
    assert zero is not None
    assert zero.latitude is None and zero.longitude is None
    assert zero.has_valid_coordinates is False
    assert zero.coordinate_issue == "placeholder_zero_coordinates"

    oob = repo.get_by_code("OOB")
    assert oob is not None
    assert oob.has_valid_coordinates is False
    assert oob.coordinate_issue == "outside_india_bbox"

    assert len(repo.list_stations(valid_coords_only=True)) == 1
    assert repo.count() == 3
    assert repo.load_count == 1
    repo.clear_cache()
    assert repo.count() == 3
    assert repo.load_count == 2

    with pytest.raises(DatasetNotFoundError):
        StationRepository(tmp_path / "missing.json").load_all()

    bad_json = tmp_path / "bad.json"
    bad_json.write_text("{not valid json", encoding="utf-8")
    with pytest.raises(DatasetMalformedError):
        StationRepository(bad_json).load_all()

    bad_shape = _write_json(tmp_path / "bad_shape.json", {"stations": []})
    with pytest.raises(DatasetMalformedError):
        StationRepository(bad_shape).load_all()


def test_train_repository_repeated_and_incomplete_routes(tmp_path: Path) -> None:
    trains_file = _write_json(
        tmp_path / "trains.json",
        [
            {
                "trainNumber": "15274",
                "trainName": "Satyagraha Express",
                "type": "EXP",
                "source": {"code": "DLI", "name": "Delhi"},
                "destination": {"code": "RXL", "name": "Raxaul"},
                "runningDays": {"MON": True, "TUE": False},
                "overallDistanceKm": 950,
                "completeOrderedRoute": [
                    {"sequence": 1, "stationCode": "DLI", "stationName": "Delhi", "arrivalTime": None, "departureTime": "17:25:00", "journeyDay": 1, "distance": 0},
                    {"sequence": 2, "stationCode": "PASS", "stationName": "Pass Pt", "arrivalTime": "18:00:00", "departureTime": "18:00:00", "journeyDay": 1, "distance": 20},
                    {"sequence": 3, "stationCode": "DLI", "stationName": "Delhi Loop", "arrivalTime": "19:00:00", "departureTime": "19:10:00", "journeyDay": 1, "distance": 50},
                ],
            },
            {
                "trainNumber": "99999",
                "trainName": "Incomplete Test Train",
                "source": {"code": "AAA", "name": "Alpha"},
                "destination": None,
                "completeOrderedRoute": [
                    {"sequence": 1, "stationCode": "AAA", "stationName": "Alpha", "arrivalTime": None, "departureTime": "08:00:00"},
                ],
            },
        ],
    )

    repo = TrainRepository(trains_file)
    satyagraha = repo.get_by_number("15274")
    assert satyagraha is not None
    assert satyagraha.has_repeated_stations is True
    assert satyagraha.is_incomplete_route is False
    assert satyagraha.stops[0].is_repeated_station is True
    assert satyagraha.stops[1].is_commercial_halt is False
    assert satyagraha.stops[2].is_commercial_halt is True
    assert "repeated_station_in_route" in satyagraha.route_warnings

    incomplete = repo.get_by_number("99999")
    assert incomplete is not None
    assert incomplete.is_incomplete_route is True
    assert "fewer_than_two_valid_stops" in incomplete.route_warnings
    assert "missing_source_or_destination" in incomplete.route_warnings

    assert [t.train_number for t in repo.search("satya")] == ["15274"]
    assert repo.load_count == 1
    repo.clear_cache()
    assert repo.count() == 2
    assert repo.load_count == 2

    with pytest.raises(DatasetNotFoundError):
        TrainRepository(tmp_path / "missing_trains.json").load_all()

    malformed = _write_json(tmp_path / "bad_trains.json", [{"trainName": "Missing Number"}])
    with pytest.raises(DatasetMalformedError):
        TrainRepository(malformed).load_all()


def test_journey_repository_actual_vs_estimated_and_pub_ts(tmp_path: Path) -> None:
    parquet_path = _write_sample_ntes_parquet(tmp_path / "ntes.parquet", include_pub_ts=False)
    repo = HistoricalJourneyRepository(parquet_path)

    assert repo.has_publication_timestamp_column() is False
    dates = repo.list_journey_dates("15274")
    assert dates == (date(2026, 12, 8),)

    journey = repo.get_journey("15274", date(2026, 12, 8))
    assert journey is not None
    assert journey.has_publication_timestamp is False
    assert journey.has_repeated_stations is True
    assert journey.reported_arrival_count == 1
    assert journey.estimated_arrival_count == 1
    assert journey.missing_arrival_count == 2

    seq1, seq2, seq3, seq4 = journey.observations
    # seq 1: origin with unreported arrival and reported departure
    assert seq1.arrival_observation_type == "missing"
    assert seq1.actual_arrival is None
    assert seq1.departure_delay_min == 5.0
    # seq 2: reported actual arrival
    assert seq2.arrival_observation_type == "reported_actual"
    assert seq2.actual_arrival is not None
    assert seq2.estimated_arrival is None
    assert seq2.arrival_delay_min == 30.0
    # seq 3: arrival_reported=False WITH numeric delay -> estimated_unreported ONLY
    assert seq3.arrival_observation_type == "estimated_unreported"
    assert seq3.actual_arrival is None
    assert seq3.arrival_delay_min is None
    assert seq3.estimated_arrival is not None
    assert seq3.estimated_arrival_delay_min == 60.0
    # seq 4: null reported flag -> missing
    assert seq4.arrival_observation_type == "missing"
    assert seq4.report_published_at is None

    # Caching check: second lookup does not increase read_count
    reads_before = repo.read_count
    assert repo.get_journey("15274", date(2026, 12, 8)) == journey
    assert repo.read_count == reads_before
    repo.clear_cache()
    assert repo.get_journey("15274", date(2026, 12, 8)) is not None
    assert repo.read_count == reads_before + 1

    # Missing file and malformed schema checks
    with pytest.raises(DatasetNotFoundError):
        HistoricalJourneyRepository(tmp_path / "missing.parquet").list_journey_dates("15274")

    bad_parquet = tmp_path / "bad.parquet"
    pq.write_table(pa.table({"train_number": ["15274"]}), bad_parquet)
    with pytest.raises(DatasetMalformedError):
        HistoricalJourneyRepository(bad_parquet).list_journey_dates("15274")
