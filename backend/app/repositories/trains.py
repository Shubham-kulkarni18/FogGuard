"""Read-only train and route repository backed by trains.json (FG-009)."""

from collections import Counter
import json
from pathlib import Path
from typing import Any

from app.repositories.exceptions import DatasetMalformedError, DatasetNotFoundError
from app.schemas.railway import RouteStopRecord, TrainRecord


def _clean_optional_str(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _clean_optional_float(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _clean_optional_int(value: Any) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _extract_endpoint(raw_endpoint: Any) -> tuple[str | None, str | None]:
    if not isinstance(raw_endpoint, dict):
        return None, None
    code = _clean_optional_str(raw_endpoint.get("code"))
    name = _clean_optional_str(raw_endpoint.get("name"))
    return (code.upper() if code else None), name


def _parse_route_stops(raw_route: Any) -> tuple[tuple[RouteStopRecord, ...], bool, bool, tuple[str, ...]]:
    warnings: list[str] = []
    if not isinstance(raw_route, list):
        return (), False, True, ("missing_or_invalid_route_list",)

    parsed_entries: list[dict[str, Any]] = []
    for idx, stop in enumerate(raw_route):
        if not isinstance(stop, dict):
            warnings.append(f"non_object_stop_at_index_{idx}")
            continue
        code = _clean_optional_str(stop.get("stationCode"))
        if not code:
            warnings.append(f"missing_station_code_at_index_{idx}")
            continue
        seq = _clean_optional_int(stop.get("sequence"))
        if seq is None:
            warnings.append(f"missing_sequence_at_index_{idx}")
            seq = idx + 1
        parsed_entries.append(
            {
                "sequence": seq,
                "station_code": code.upper(),
                "station_name": _clean_optional_str(stop.get("stationName")) or code.upper(),
                "arrival_time": _clean_optional_str(stop.get("arrivalTime")),
                "departure_time": _clean_optional_str(stop.get("departureTime")),
                "journey_day": _clean_optional_int(stop.get("journeyDay")),
                "distance_km": _clean_optional_float(stop.get("distance")),
            }
        )

    code_counts = Counter(entry["station_code"] for entry in parsed_entries)
    has_repeated = any(count > 1 for count in code_counts.values())
    if has_repeated:
        warnings.append("repeated_station_in_route")

    total = len(parsed_entries)
    stops: list[RouteStopRecord] = []
    for idx, entry in enumerate(parsed_entries):
        is_origin_or_dest = idx == 0 or idx == total - 1
        arr = entry["arrival_time"]
        dep = entry["departure_time"]
        is_commercial = is_origin_or_dest or (arr is not None and dep is not None and arr != dep)
        stops.append(
            RouteStopRecord(
                sequence=entry["sequence"],
                station_code=entry["station_code"],
                station_name=entry["station_name"],
                arrival_time=arr,
                departure_time=dep,
                journey_day=entry["journey_day"],
                distance_km=entry["distance_km"],
                is_commercial_halt=is_commercial,
                is_repeated_station=code_counts[entry["station_code"]] > 1,
            )
        )

    sequences = [s.sequence for s in stops]
    if total < 2:
        warnings.append("fewer_than_two_valid_stops")
    elif sequences != sorted(sequences):
        warnings.append("non_monotonic_stop_sequence")

    is_incomplete = any(
        w in warnings
        for w in (
            "fewer_than_two_valid_stops",
            "missing_station_code_at_index",
            "non_object_stop_at_index",
            "missing_or_invalid_route_list",
        )
    ) or any(w.startswith(("missing_station_code_", "non_object_stop_")) for w in warnings)

    return tuple(stops), has_repeated, is_incomplete, tuple(warnings)


class TrainRepository:
    """Read-only, cached repository over Indian-Railway-Data trains.json."""

    def __init__(self, trains_path: Path) -> None:
        self._path = Path(trains_path)
        self._cache: dict[str, TrainRecord] | None = None
        self.load_count: int = 0

    @property
    def path(self) -> Path:
        return self._path

    def clear_cache(self) -> None:
        """Clear the in-memory train cache."""
        self._cache = None

    def load_all(self) -> dict[str, TrainRecord]:
        """Load and cache all trains keyed by normalized train number string."""
        if self._cache is not None:
            return dict(self._cache)

        if not self._path.exists():
            raise DatasetNotFoundError(f"Trains dataset not found: {self._path}")

        try:
            raw_data = json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise DatasetMalformedError(
                f"Failed to read or parse trains dataset at {self._path}: {exc}"
            ) from exc

        if not isinstance(raw_data, list):
            raise DatasetMalformedError(
                f"Trains dataset at {self._path} must be a JSON list of train objects."
            )

        records: dict[str, TrainRecord] = {}
        for idx, item in enumerate(raw_data):
            if not isinstance(item, dict):
                raise DatasetMalformedError(
                    f"Train entry at index {idx} in {self._path} must be an object."
                )
            train_number = _clean_optional_str(item.get("trainNumber"))
            train_name = _clean_optional_str(item.get("trainName"))
            if not train_number:
                raise DatasetMalformedError(
                    f"Train entry at index {idx} in {self._path} is missing required 'trainNumber'."
                )

            src_code, src_name = _extract_endpoint(item.get("source"))
            dst_code, dst_name = _extract_endpoint(item.get("destination"))
            stops, has_repeated, is_incomplete, route_warnings = _parse_route_stops(
                item.get("completeOrderedRoute")
            )

            extra_warnings = list(route_warnings)
            if not src_code or not dst_code:
                is_incomplete = True
                extra_warnings.append("missing_source_or_destination")

            raw_days = item.get("runningDays")
            running_days = (
                {str(k).upper(): bool(v) for k, v in raw_days.items()}
                if isinstance(raw_days, dict)
                else {}
            )

            records[train_number] = TrainRecord(
                train_number=train_number,
                train_name=train_name,
                train_type=_clean_optional_str(item.get("type")),
                source_code=src_code,
                source_name=src_name,
                destination_code=dst_code,
                destination_name=dst_name,
                overall_distance_km=_clean_optional_float(item.get("overallDistanceKm")),
                running_days=running_days,
                stops=stops,
                has_repeated_stations=has_repeated,
                is_incomplete_route=is_incomplete,
                route_warnings=tuple(extra_warnings),
            )

        self._cache = records
        self.load_count += 1
        return dict(self._cache)

    def get_by_number(self, train_number: str) -> TrainRecord | None:
        """Return a train by normalized train number or None if absent."""
        key = str(train_number).strip()
        if not key:
            return None
        return self.load_all().get(key)

    def search(self, query: str | None = None) -> list[TrainRecord]:
        """Search trains by partial train number or case-insensitive train name."""
        trains = self.load_all().values()
        if query:
            needle = query.strip().lower()
            if needle:
                trains = (
                    t
                    for t in trains
                    if needle in t.train_number.lower()
                    or (t.train_name is not None and needle in t.train_name.lower())
                )
        return sorted(trains, key=lambda t: t.train_number)

    def count(self) -> int:
        """Return total number of loaded trains."""
        return len(self.load_all())
