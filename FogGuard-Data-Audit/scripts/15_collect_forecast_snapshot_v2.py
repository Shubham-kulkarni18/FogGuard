"""Step 15 (Task 4 Part E): Reliable immutable NWP forecast snapshot collector for all route grid cells."""

from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import requests

from common import DATA_CACHE, PROJECT_ROOT, clean_station_code

TARGET_TRAINS = ["15274", "13010", "13020"]
STATION_ALIASES = {"AYC": "FD", "DDU": "MGS"}
BATCH_SIZE = 25
MAX_RETRIES = 3


def get_unique_route_grid_cells() -> list[tuple[float, float]]:
    """Collect and deduplicate all 0.25-deg grid cells covering stops and midpoints of target routes."""
    era5_cache = DATA_CACHE / "era5_grid" / "era5_north_india_oct_dec_2026.parquet"
    if era5_cache.exists():
        grid_df = pd.read_parquet(era5_cache, columns=["grid_lat", "grid_lon"]).drop_duplicates()
        cells = sorted({(round(float(r.grid_lat), 2), round(float(r.grid_lon), 2)) for r in grid_df.itertuples(index=False)})
        return cells

    with open(DATA_CACHE / "indian_railway_data" / "stations.json", "r", encoding="utf-8") as f:
        stations_raw = json.load(f)
    st_coords = {}
    for s in stations_raw:
        c = clean_station_code(s.get("code"))
        xy = s.get("coordinates") or {}
        lat, lon = xy.get("latitude"), xy.get("longitude")
        if c and lat is not None and lon is not None and not (lat == 0.0 and lon == 0.0):
            st_coords[c] = (float(lat), float(lon))
    for alias, base in STATION_ALIASES.items():
        if alias not in st_coords and base in st_coords:
            st_coords[alias] = st_coords[base]

    ntes = pd.read_parquet(DATA_CACHE / "hf_delays" / "ntes_up_bihar_candidates.parquet")
    sub = ntes[(ntes["train_number_clean"].isin(TARGET_TRAINS)) & (ntes["status"] == "completed")].copy()
    sub["st_clean"] = sub["station_code"].map(clean_station_code)

    cells_set: set[tuple[float, float]] = set()
    for _, grp in sub.groupby(["train_number_clean", "start_date"]):
        seq = grp.sort_values("seq")["st_clean"].tolist()
        for c in seq:
            if c in st_coords:
                cells_set.add((round(st_coords[c][0] * 4.0) / 4.0, round(st_coords[c][1] * 4.0) / 4.0))
        for a, b in zip(seq[:-1], seq[1:]):
            if a in st_coords and b in st_coords:
                mlat = 0.5 * (st_coords[a][0] + st_coords[b][0])
                mlon = 0.5 * (st_coords[a][1] + st_coords[b][1])
                cells_set.add((round(mlat * 4.0) / 4.0, round(mlon * 4.0) / 4.0))
    return sorted(cells_set)


def fetch_batch_with_retry(batch: list[tuple[float, float]], session: requests.Session) -> list[dict]:
    """Query Open-Meteo /v1/forecast with exponential-backoff retry."""
    lats = ",".join(f"{lat:.2f}" for lat, _ in batch)
    lons = ",".join(f"{lon:.2f}" for _, lon in batch)
    url = "https://api.open-meteo.com/v1/forecast"
    params = {
        "latitude": lats,
        "longitude": lons,
        "hourly": "temperature_2m,dew_point_2m,relative_humidity_2m,wind_speed_10m,visibility,weather_code",
        "forecast_days": 2,
        "timezone": "UTC",
    }
    last_exc = None
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            resp = session.get(url, params=params, timeout=30)
            resp.raise_for_status()
            payload = resp.json()
            return [payload] if isinstance(payload, dict) else payload
        except Exception as exc:
            last_exc = exc
            time.sleep(1.5 * attempt)
    raise RuntimeError(f"Batch failed after {MAX_RETRIES} attempts: {last_exc}")


def collect_full_corridor_snapshot() -> dict:
    cells = get_unique_route_grid_cells()
    issue_utc = datetime.now(timezone.utc).replace(microsecond=0)
    issue_str = issue_utc.strftime("%Y-%m-%dT%H:%M:%SZ")

    snap_dir = DATA_CACHE / "forecast_snapshots"
    snap_dir.mkdir(parents=True, exist_ok=True)
    snap_path = snap_dir / f"forecast_snapshot_{issue_utc.strftime('%Y%m%dT%H%M%SZ')}.parquet"
    if snap_path.exists():
        raise FileExistsError(f"Refusing to overwrite immutable snapshot {snap_path}")

    session = requests.Session()
    frames = []
    succeeded_cells = 0
    failed_cells: list[str] = []
    units_recorded = None

    for i in range(0, len(cells), BATCH_SIZE):
        batch = cells[i : i + BATCH_SIZE]
        try:
            items = fetch_batch_with_retry(batch, session)
            if len(items) != len(batch):
                raise RuntimeError(f"Expected {len(batch)} items, got {len(items)}")
            for (req_lat, req_lon), item in zip(batch, items):
                h = item.get("hourly") or {}
                if units_recorded is None and item.get("hourly_units"):
                    units_recorded = json.dumps(item["hourly_units"])
                n = len(h.get("time", []))
                valid_utc = pd.to_datetime(h.get("time", []), utc=True)
                lead_hrs = ((valid_utc - issue_utc).total_seconds() / 3600.0).round(2)
                frames.append(
                    pd.DataFrame(
                        {
                            "forecast_issue_time_utc": issue_str,
                            "forecast_valid_time_utc": valid_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
                            "forecast_valid_time_ist": valid_utc.tz_convert("Asia/Kolkata").strftime("%Y-%m-%dT%H:%M:%S%z"),
                            "lead_hours": lead_hrs,
                            "is_future_forecast": lead_hrs > 0.0,
                            "grid_lat": req_lat,
                            "grid_lon": req_lon,
                            "returned_lat": item.get("latitude"),
                            "returned_lon": item.get("longitude"),
                            "weather_source": "open-meteo-forecast-api",
                            "weather_model": "open-meteo_best_match",
                            "temperature_c": h.get("temperature_2m", [None] * n),
                            "dew_point_c": h.get("dew_point_2m", [None] * n),
                            "relative_humidity_pct": h.get("relative_humidity_2m", [None] * n),
                            "wind_speed_ms": [round(w / 3.6, 2) if w is not None else None for w in h.get("wind_speed_10m", [None] * n)],
                            "visibility_m": h.get("visibility", [None] * n),
                            "weather_code_wmo": h.get("weather_code", [None] * n),
                        }
                    )
                )
                succeeded_cells += 1
        except Exception as exc:
            for lat, lon in batch:
                failed_cells.append(f"{lat:.2f},{lon:.2f} ({exc})")
        time.sleep(0.25)

    out_df = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
    dup_count = int(out_df.duplicated(subset=["forecast_issue_time_utc", "grid_lat", "grid_lon", "forecast_valid_time_utc"]).sum()) if not out_df.empty else 0
    if dup_count > 0:
        out_df = out_df.drop_duplicates(
            subset=["forecast_issue_time_utc", "grid_lat", "grid_lon", "forecast_valid_time_utc"],
            keep="last",
        ).reset_index(drop=True)

    if not out_df.empty:
        out_df.to_parquet(snap_path, index=False)

    health_row = {
        "forecast_issue_time_utc": issue_str,
        "snapshot_file": snap_path.name if not out_df.empty else "NONE_FAILED",
        "requested_grid_cells": len(cells),
        "succeeded_grid_cells": succeeded_cells,
        "failed_grid_cells": len(failed_cells),
        "total_rows_written": len(out_df),
        "future_lead_gt_0_rows": int((out_df["lead_hours"] > 0).sum()) if not out_df.empty else 0,
        "duplicate_rows_detected": dup_count,
        "visibility_non_null_pct": round(100.0 * out_df["visibility_m"].notna().mean(), 1) if not out_df.empty else 0.0,
        "temp_non_null_pct": round(100.0 * out_df["temperature_c"].notna().mean(), 1) if not out_df.empty else 0.0,
        "weather_source": "open-meteo-forecast-api",
        "units_json": units_recorded or "",
        "failed_cell_details": "; ".join(failed_cells[:5]),
    }

    health_csv = PROJECT_ROOT / "task4_forecast_collection_health.csv"
    if health_csv.exists():
        prev_h = pd.read_csv(health_csv)
        new_h = pd.concat([prev_h, pd.DataFrame([health_row])], ignore_index=True)
    else:
        new_h = pd.DataFrame([health_row])
    new_h.to_csv(health_csv, index=False)
    return health_row


if __name__ == "__main__":
    summary = collect_full_corridor_snapshot()
    print(json.dumps(summary, indent=2))
