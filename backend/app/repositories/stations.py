"""Read-only station repository backed by stations.json (FG-009)."""

import json
from pathlib import Path
from typing import Any

from app.repositories.exceptions import DatasetMalformedError, DatasetNotFoundError
from app.schemas.railway import StationRecord

INDIA_LAT_MIN, INDIA_LAT_MAX = 6.0, 38.0
INDIA_LON_MIN, INDIA_LON_MAX = 68.0, 98.0


def _clean_optional_str(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _normalize_coordinates(raw_coords: Any) -> tuple[float | None, float | None, bool, str | None]:
    if not isinstance(raw_coords, dict):
        return None, None, False, "missing_coordinates"

    raw_lat = raw_coords.get("latitude")
    raw_lon = raw_coords.get("longitude")
    if raw_lat is None or raw_lon is None:
        return None, None, False, "missing_coordinates"

    try:
        lat = float(raw_lat)
        lon = float(raw_lon)
    except (TypeError, ValueError):
        return None, None, False, "non_numeric_coordinates"

    if lat == 0.0 and lon == 0.0:
        return None, None, False, "placeholder_zero_coordinates"

    if not (INDIA_LAT_MIN <= lat <= INDIA_LAT_MAX and INDIA_LON_MIN <= lon <= INDIA_LON_MAX):
        return None, None, False, "outside_india_bbox"

    return lat, lon, True, None


class StationRepository:
    """Read-only, cached repository over Indian-Railway-Data stations.json."""

    def __init__(self, stations_path: Path) -> None:
        self._path = Path(stations_path)
        self._cache: dict[str, StationRecord] | None = None
        self.load_count: int = 0

    @property
    def path(self) -> Path:
        return self._path

    def clear_cache(self) -> None:
        """Clear the in-memory station cache."""
        self._cache = None

    def load_all(self) -> dict[str, StationRecord]:
        """Load and cache all stations keyed by normalized uppercase station code."""
        if self._cache is not None:
            return dict(self._cache)

        if not self._path.exists():
            raise DatasetNotFoundError(f"Stations dataset not found: {self._path}")

        try:
            raw_data = json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise DatasetMalformedError(
                f"Failed to read or parse stations dataset at {self._path}: {exc}"
            ) from exc

        if not isinstance(raw_data, list):
            raise DatasetMalformedError(
                f"Stations dataset at {self._path} must be a JSON list of station objects."
            )

        records: dict[str, StationRecord] = {}
        for idx, item in enumerate(raw_data):
            if not isinstance(item, dict):
                raise DatasetMalformedError(
                    f"Station entry at index {idx} in {self._path} must be an object."
                )
            code = _clean_optional_str(item.get("code"))
            name = _clean_optional_str(item.get("name"))
            if not code:
                raise DatasetMalformedError(
                    f"Station entry at index {idx} in {self._path} is missing required 'code'."
                )
            norm_code = code.upper()
            lat, lon, has_valid, issue = _normalize_coordinates(item.get("coordinates"))
            records[norm_code] = StationRecord(
                code=norm_code,
                name=name,
                state=_clean_optional_str(item.get("state")),
                zone=_clean_optional_str(item.get("zone")),
                address=_clean_optional_str(item.get("address")),
                latitude=lat,
                longitude=lon,
                has_valid_coordinates=has_valid,
                coordinate_issue=issue,
            )

        self._cache = records
        self.load_count += 1
        return dict(self._cache)

    def get_by_code(self, code: str) -> StationRecord | None:
        """Return a station by code (case-insensitive) or None if absent."""
        norm_code = code.strip().upper()
        if not norm_code:
            return None
        return self.load_all().get(norm_code)

    def list_stations(self, valid_coords_only: bool = False) -> list[StationRecord]:
        """Return stations sorted by code, optionally restricted to valid coordinates."""
        stations = self.load_all().values()
        if valid_coords_only:
            stations = (st for st in stations if st.has_valid_coordinates)
        return sorted(stations, key=lambda st: st.code)

    def count(self) -> int:
        """Return total number of loaded stations."""
        return len(self.load_all())
