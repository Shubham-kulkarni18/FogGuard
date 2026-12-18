"""Step 13 (Task 5): Collect an immutable NWP weather forecast snapshot for FogGuard winter runs.

Stores forecast records separately from historical observations (NOAA GHCNh) and
historical reanalysis (ERA5), preserving forecast_issue_time_utc and forecast_valid_time_utc.
"""

from __future__ import annotations

from datetime import datetime, timezone

import pandas as pd
import requests

from common import DATA_CACHE

CORRIDOR_POINTS = [
    {"point_id": "DLI_hub", "grid_lat": 28.66, "grid_lon": 77.23},
    {"point_id": "MB_hub", "grid_lat": 28.83, "grid_lon": 78.77},
    {"point_id": "LKO_hub", "grid_lat": 26.83, "grid_lon": 80.93},
    {"point_id": "GKP_hub", "grid_lat": 26.76, "grid_lon": 83.38},
    {"point_id": "PNBE_hub", "grid_lat": 25.60, "grid_lon": 85.14},
]


def collect_snapshot() -> pd.DataFrame:
    issue_utc = datetime.now(timezone.utc).replace(microsecond=0)
    lats = ",".join(str(p["grid_lat"]) for p in CORRIDOR_POINTS)
    lons = ",".join(str(p["grid_lon"]) for p in CORRIDOR_POINTS)

    resp = requests.get(
        "https://api.open-meteo.com/v1/forecast",
        params={
            "latitude": lats,
            "longitude": lons,
            "hourly": "temperature_2m,dew_point_2m,relative_humidity_2m,wind_speed_10m,visibility,weather_code",
            "forecast_days": 2,
            "timezone": "UTC",
        },
        timeout=30,
    )
    resp.raise_for_status()
    payload = resp.json()
    if isinstance(payload, dict):
        payload = [payload]

    frames = []
    for pt, item in zip(CORRIDOR_POINTS, payload):
        h = item.get("hourly") or {}
        n = len(h.get("time", []))
        valid_utc = pd.to_datetime(h.get("time", []), utc=True)
        frames.append(
            pd.DataFrame(
                {
                    "forecast_issue_time_utc": issue_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "forecast_valid_time_utc": valid_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "forecast_valid_time_ist": valid_utc.tz_convert("Asia/Kolkata").strftime("%Y-%m-%dT%H:%M:%S%z"),
                    "lead_hours": ((valid_utc - issue_utc).total_seconds() / 3600.0).round(2),
                    "point_id": pt["point_id"],
                    "grid_lat": item.get("latitude", pt["grid_lat"]),
                    "grid_lon": item.get("longitude", pt["grid_lon"]),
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

    out = pd.concat(frames, ignore_index=True)
    snap_dir = DATA_CACHE / "forecast_snapshots"
    snap_dir.mkdir(parents=True, exist_ok=True)
    fname = f"forecast_snapshot_{issue_utc.strftime('%Y%m%dT%H%M%SZ')}.parquet"
    out.to_parquet(snap_dir / fname, index=False)
    return out


if __name__ == "__main__":
    df = collect_snapshot()
    print(f"Saved {len(df)} forecast rows across {df['point_id'].nunique()} hubs.")
    print(df.head(5).to_string(index=False))
