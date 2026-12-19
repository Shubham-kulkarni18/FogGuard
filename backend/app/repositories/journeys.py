"""Read-only historical NTES journey repository backed by Parquet (FG-009)."""

from collections import Counter
from datetime import date, datetime
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq

from app.repositories.exceptions import DatasetMalformedError, DatasetNotFoundError
from app.schemas.railway import (
    ArrivalObservationType,
    HistoricalJourneyRecord,
    JourneyStopObservation,
)

REQUIRED_COLUMNS = (
    "train_number",
    "start_date",
    "seq",
    "station_code",
    "scheduled_arrival",
    "scheduled_departure",
    "actual_arrival",
    "actual_departure",
    "arrival_reported",
    "departure_reported",
    "arrival_delay_min",
    "departure_delay_min",
    "status",
    "run_quality",
    "source_file",
)

OPTIONAL_COLUMNS = (
    "train_number_clean",
    "train_name",
    "category",
    "report_published_at",
)


def _normalize_train_number(value: Any) -> str:
    text = str(value).strip()
    return text


def _as_optional_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _as_optional_str(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _as_optional_datetime(value: Any) -> datetime | None:
    if isinstance(value, datetime):
        return value
    return None


def _as_date(value: Any) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    raise DatasetMalformedError(f"Expected date value for start_date, got: {value!r}")


class HistoricalJourneyRepository:
    """Read-only, cached Parquet repository for NTES historical train journeys."""

    def __init__(self, delays_parquet_path: Path) -> None:
        self._path = Path(delays_parquet_path)
        self._schema_names: tuple[str, ...] | None = None
        self._train_col: str | None = None
        self._journey_cache: dict[tuple[str, date], HistoricalJourneyRecord | None] = {}
        self._dates_cache: dict[str, tuple[date, ...]] = {}
        self.read_count: int = 0

    @property
    def path(self) -> Path:
        return self._path

    def clear_cache(self) -> None:
        """Clear cached schema metadata, journey dates, and journey records."""
        self._schema_names = None
        self._train_col = None
        self._journey_cache.clear()
        self._dates_cache.clear()

    def _validate_schema(self) -> tuple[str, list[str]]:
        if not self._path.exists():
            raise DatasetNotFoundError(f"NTES delays dataset not found: {self._path}")

        if self._schema_names is None or self._train_col is None:
            try:
                parquet_file = pq.ParquetFile(self._path)
                schema_names = tuple(parquet_file.schema_arrow.names)
            except (OSError, pa.ArrowException) as exc:
                raise DatasetMalformedError(
                    f"Failed to read Parquet schema at {self._path}: {exc}"
                ) from exc

            missing = [col for col in REQUIRED_COLUMNS if col not in schema_names]
            if missing:
                raise DatasetMalformedError(
                    f"NTES delays dataset at {self._path} is missing required columns: {missing}"
                )

            self._schema_names = schema_names
            self._train_col = (
                "train_number_clean" if "train_number_clean" in schema_names else "train_number"
            )

        selected = [c for c in (*REQUIRED_COLUMNS, *OPTIONAL_COLUMNS) if c in self._schema_names]
        return self._train_col, selected

    def has_publication_timestamp_column(self) -> bool:
        """Return True only if the source Parquet genuinely contains report_published_at."""
        self._validate_schema()
        return self._schema_names is not None and "report_published_at" in self._schema_names

    def list_journey_dates(self, train_number: str) -> tuple[date, ...]:
        """Return sorted unique journey start dates available for a train number."""
        key = _normalize_train_number(train_number)
        if not key:
            return ()
        if key in self._dates_cache:
            return self._dates_cache[key]

        train_col, _ = self._validate_schema()
        try:
            table = pq.read_table(
                self._path,
                columns=[train_col, "start_date"],
                filters=[(train_col, "=", key)],
            )
            self.read_count += 1
        except (OSError, pa.ArrowException) as exc:
            raise DatasetMalformedError(
                f"Failed reading journey dates for train {key} from {self._path}: {exc}"
            ) from exc

        dates = sorted({_as_date(val) for val in table["start_date"].to_pylist() if val is not None})
        result = tuple(dates)
        self._dates_cache[key] = result
        return result

    def get_journey(self, train_number: str, start_date: date) -> HistoricalJourneyRecord | None:
        """Load one historical journey strictly separating actual vs estimated arrivals."""
        key = (_normalize_train_number(train_number), start_date)
        if not key[0]:
            return None
        if key in self._journey_cache:
            return self._journey_cache[key]

        train_col, selected_cols = self._validate_schema()
        has_pub_ts = "report_published_at" in selected_cols
        try:
            table = pq.read_table(
                self._path,
                columns=selected_cols,
                filters=[(train_col, "=", key[0]), ("start_date", "=", start_date)],
            )
            self.read_count += 1
        except (OSError, pa.ArrowException) as exc:
            raise DatasetMalformedError(
                f"Failed reading journey {key[0]} ({start_date}) from {self._path}: {exc}"
            ) from exc

        if table.num_rows == 0:
            self._journey_cache[key] = None
            return None

        rows = table.to_pylist()
        rows.sort(key=lambda r: (int(r["seq"]) if r["seq"] is not None else -1))

        station_counts = Counter(
            _as_optional_str(r.get("station_code")).upper()
            for r in rows
            if _as_optional_str(r.get("station_code"))
        )
        has_repeated = any(cnt > 1 for cnt in station_counts.values())

        observations: list[JourneyStopObservation] = []
        reported_arr_count = 0
        estimated_arr_count = 0
        missing_arr_count = 0
        source_files: set[str] = set()
        run_status: str | None = None
        run_quality: float | None = None

        for row in rows:
            station_code = (_as_optional_str(row.get("station_code")) or "").upper()
            if not station_code:
                raise DatasetMalformedError(
                    f"Encountered blank station_code in journey {key[0]} ({start_date})."
                )

            arr_reported = row.get("arrival_reported")
            dep_reported = row.get("departure_reported")
            raw_arr_dt = _as_optional_datetime(row.get("actual_arrival"))
            raw_arr_delay = _as_optional_float(row.get("arrival_delay_min"))
            raw_dep_dt = _as_optional_datetime(row.get("actual_departure"))
            raw_dep_delay = _as_optional_float(row.get("departure_delay_min"))

            # Strict separation of observed actual vs estimated/unreported arrival.
            if arr_reported is True:
                obs_type: ArrivalObservationType = "reported_actual"
                actual_arr_dt = raw_arr_dt
                actual_arr_delay = raw_arr_delay
                estimated_arr_dt = None
                estimated_arr_delay = None
                reported_arr_count += 1
            elif arr_reported is False and (raw_arr_dt is not None or raw_arr_delay is not None):
                obs_type = "estimated_unreported"
                actual_arr_dt = None
                actual_arr_delay = None
                estimated_arr_dt = raw_arr_dt
                estimated_arr_delay = raw_arr_delay
                estimated_arr_count += 1
            else:
                obs_type = "missing"
                actual_arr_dt = None
                actual_arr_delay = None
                estimated_arr_dt = None
                estimated_arr_delay = None
                missing_arr_count += 1

            actual_dep_dt = raw_dep_dt if dep_reported is True else None
            actual_dep_delay = raw_dep_delay if dep_reported is True else None

            src = _as_optional_str(row.get("source_file"))
            if src:
                source_files.add(src)
            if run_status is None:
                run_status = _as_optional_str(row.get("status"))
            if run_quality is None:
                run_quality = _as_optional_float(row.get("run_quality"))

            pub_ts = _as_optional_datetime(row.get("report_published_at")) if has_pub_ts else None

            observations.append(
                JourneyStopObservation(
                    train_number=_normalize_train_number(row.get(train_col) or key[0]),
                    train_name=_as_optional_str(row.get("train_name")),
                    category=_as_optional_str(row.get("category")),
                    start_date=_as_date(row.get("start_date")),
                    status=_as_optional_str(row.get("status")),
                    sequence=int(row["seq"]),
                    station_code=station_code,
                    scheduled_arrival=_as_optional_datetime(row.get("scheduled_arrival")),
                    scheduled_departure=_as_optional_datetime(row.get("scheduled_departure")),
                    actual_arrival=actual_arr_dt,
                    estimated_arrival=estimated_arr_dt,
                    actual_departure=actual_dep_dt,
                    arrival_reported=arr_reported,
                    departure_reported=dep_reported,
                    arrival_delay_min=actual_arr_delay,
                    estimated_arrival_delay_min=estimated_arr_delay,
                    departure_delay_min=actual_dep_delay,
                    arrival_observation_type=obs_type,
                    run_quality=_as_optional_float(row.get("run_quality")),
                    source_file=src,
                    report_published_at=pub_ts,
                )
            )

        record = HistoricalJourneyRecord(
            train_number=key[0],
            start_date=start_date,
            status=run_status,
            run_quality=run_quality,
            stop_count=len(observations),
            reported_arrival_count=reported_arr_count,
            estimated_arrival_count=estimated_arr_count,
            missing_arrival_count=missing_arr_count,
            has_repeated_stations=has_repeated,
            has_publication_timestamp=has_pub_ts,
            source_files=tuple(sorted(source_files)),
            observations=tuple(observations),
        )
        self._journey_cache[key] = record
        return record

    def get_journeys_for_train(
        self, train_number: str, limit: int | None = None
    ) -> list[HistoricalJourneyRecord]:
        """Return historical journeys for a train sorted by start_date."""
        dates = self.list_journey_dates(train_number)
        if limit is not None:
            dates = dates[:limit]
        results: list[HistoricalJourneyRecord] = []
        for d in dates:
            journey = self.get_journey(train_number, d)
            if journey is not None:
                results.append(journey)
        return results
