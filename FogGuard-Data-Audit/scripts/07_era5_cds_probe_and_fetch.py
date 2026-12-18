"""Step 7 (Task 1): Probe Copernicus CDS ERA5 metadata and fetch gridded ERA5 reanalysis."""

from __future__ import annotations

import importlib.util
import json
import math
import os
import time
from pathlib import Path

import numpy as np
import pandas as pd
import requests

from common import DATA_CACHE, clean_station_code, save_json

TARGET_TRAINS = ["15274", "13010", "13020"]
STATION_ALIASES = {
    "AYC": "FD",   # Ayodhya Cantt (formerly Faizabad Jn)
    "DDU": "MGS",  # Pt. Deen Dayal Upadhyaya Jn (formerly Mughalsarai Jn)
}

ERA5_VARIABLES_SPEC = {
    "2m_temperature": {"cds_unit": "K", "pipeline_unit": "degC", "notes": "2m air temperature; convert K -> C via T - 273.15"},
    "2m_dewpoint_temperature": {"cds_unit": "K", "pipeline_unit": "degC", "notes": "2m dewpoint temperature; convert K -> C via Td - 273.15"},
    "boundary_layer_height": {"cds_unit": "m", "pipeline_unit": "m", "notes": "Planetary boundary layer depth; low BLH (<200m) traps winter fog"},
    "total_cloud_cover": {"cds_unit": "0-1 fraction", "pipeline_unit": "0-1 fraction", "notes": "Clear night skies (low TCC) promote radiative cooling fog"},
    "10m_u_component_of_wind": {"cds_unit": "m s**-1", "pipeline_unit": "m/s", "notes": "Eastward 10m wind component"},
    "10m_v_component_of_wind": {"cds_unit": "m s**-1", "pipeline_unit": "m/s", "notes": "Northward 10m wind component"},
}


def probe_copernicus_cds() -> dict:
    """Check local CDS credentials/package and verify live CDS catalogue metadata."""
    cdsapirc_exists = (Path.home() / ".cdsapirc").exists()
    env_key_exists = bool(os.environ.get("CDSAPI_KEY"))
    cdsapi_installed = importlib.util.find_spec("cdsapi") is not None

    cat_url = "https://cds.climate.copernicus.eu/api/catalogue/v1/collections/reanalysis-era5-single-levels"
    cat_resp = requests.get(cat_url, timeout=30)
    cat_resp.raise_for_status()
    cat = cat_resp.json()

    form_href = next((l["href"] for l in cat.get("links", []) if l.get("rel") == "form"), None)
    form_checks = {}
    visibility_present = None
    if form_href:
        form_text = requests.get(form_href, timeout=30).text
        for var_name in ERA5_VARIABLES_SPEC:
            form_checks[var_name] = var_name in form_text
        visibility_present = "visibility" in form_text

    return {
        "cds_collection_id": cat.get("id"),
        "cds_license": cat.get("license"),
        "cds_temporal_interval": (cat.get("extent") or {}).get("temporal", {}).get("interval"),
        "cds_variables_verified_in_form": form_checks,
        "cds_direct_visibility_variable_present": visibility_present,
        "local_cdsapirc_exists": cdsapirc_exists,
        "local_cdsapi_key_env": env_key_exists,
        "local_cdsapi_installed": cdsapi_installed,
        "direct_cds_download_status": (
            "available"
            if (cdsapirc_exists or env_key_exists) and cdsapi_installed
            else "blocked_missing_credentials_and_cdsapi"
        ),
        "fallback_era5_backend": (
            "Open-Meteo Historical Weather Archive API (https://archive-api.open-meteo.com/v1/archive?models=era5), "
            "serving real 0.25-deg Copernicus ERA5 single-level hourly reanalysis without credentials (CC-BY-4.0)."
        ),
    }


def collect_route_era5_grid_points() -> list[tuple[float, float]]:
    """Snap all stop coordinates and segment midpoints of target trains to 0.25-deg ERA5 grid."""
    with open(DATA_CACHE / "indian_railway_data" / "stations.json", "r", encoding="utf-8") as f:
        stations_raw = json.load(f)
    st_coords: dict[str, tuple[float, float]] = {}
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

    grid_cells: set[tuple[float, float]] = set()
    for _, grp in sub.groupby(["train_number_clean", "start_date"]):
        seq = grp.sort_values("seq")["st_clean"].tolist()
        for c in seq:
            if c in st_coords:
                lat, lon = st_coords[c]
                grid_cells.add((round(lat * 4.0) / 4.0, round(lon * 4.0) / 4.0))
        for a, b in zip(seq[:-1], seq[1:]):
            if a in st_coords and b in st_coords:
                mid_lat = 0.5 * (st_coords[a][0] + st_coords[b][0])
                mid_lon = 0.5 * (st_coords[a][1] + st_coords[b][1])
                grid_cells.add((round(mid_lat * 4.0) / 4.0, round(mid_lon * 4.0) / 4.0))

    return sorted(grid_cells)


def fetch_era5_grid_from_open_meteo(grid_cells: list[tuple[float, float]]) -> pd.DataFrame:
    """Fetch hourly 0.25-deg ERA5 reanalysis for target grid points (2026-10-08 to 2026-12-16)."""
    cache_path = DATA_CACHE / "era5_grid" / "era5_north_india_oct_dec_2026.parquet"
    if cache_path.exists() and cache_path.stat().st_size > 0:
        return pd.read_parquet(cache_path)

    cache_path.parent.mkdir(parents=True, exist_ok=True)
    frames = []
    batch_size = 20
    url = "https://archive-api.open-meteo.com/v1/archive"
    hourly_vars = (
        "temperature_2m,dew_point_2m,cloud_cover,"
        "wind_u_component_10m,wind_v_component_10m,boundary_layer_height"
    )

    for i in range(0, len(grid_cells), batch_size):
        batch = grid_cells[i : i + batch_size]
        lats = ",".join(f"{lat:.2f}" for lat, _ in batch)
        lons = ",".join(f"{lon:.2f}" for _, lon in batch)
        resp = requests.get(
            url,
            params={
                "latitude": lats,
                "longitude": lons,
                "start_date": "2026-10-08",
                "end_date": "2026-12-16",
                "hourly": hourly_vars,
                "models": "era5",
                "timezone": "UTC",
            },
            timeout=60,
        )
        resp.raise_for_status()
        payload = resp.json()
        if isinstance(payload, dict):
            payload = [payload]

        for (req_lat, req_lon), item in zip(batch, payload):
            h = item.get("hourly") or {}
            df_cell = pd.DataFrame(
                {
                    "grid_lat": round(req_lat, 2),
                    "grid_lon": round(req_lon, 2),
                    "era5_returned_lat": item.get("latitude"),
                    "era5_returned_lon": item.get("longitude"),
                    "era5_time_utc_str": h.get("time", []),
                    "era5_temp_c": h.get("temperature_2m", []),
                    "era5_dewpoint_c": h.get("dew_point_2m", []),
                    "era5_cloud_cover_pct": h.get("cloud_cover", []),
                    "era5_u10_kmh": h.get("wind_u_component_10m", []),
                    "era5_v10_kmh": h.get("wind_v_component_10m", []),
                    "era5_blh_m": h.get("boundary_layer_height", []),
                }
            )
            frames.append(df_cell)
        print(f"Fetched ERA5 batch {i // batch_size + 1}/{math.ceil(len(grid_cells) / batch_size)}")
        time.sleep(0.3)

    era5_df = pd.concat(frames, ignore_index=True)
    era5_df["era5_time_utc"] = pd.to_datetime(era5_df["era5_time_utc_str"], utc=True)
    era5_df["era5_time_ist"] = era5_df["era5_time_utc"].dt.tz_convert("Asia/Kolkata")
    era5_df["era5_total_cloud_cover"] = era5_df["era5_cloud_cover_pct"] / 100.0
    era5_df["era5_u10_ms"] = era5_df["era5_u10_kmh"] / 3.6
    era5_df["era5_v10_ms"] = era5_df["era5_v10_kmh"] / 3.6
    era5_df["era5_wind_speed_ms"] = np.hypot(era5_df["era5_u10_ms"], era5_df["era5_v10_ms"])
    era5_df["era5_dewpoint_depression_c"] = era5_df["era5_temp_c"] - era5_df["era5_dewpoint_c"]
    # Relative humidity from T and Td (Magnus-Tetens approximation)
    t_c = era5_df["era5_temp_c"]
    td_c = era5_df["era5_dewpoint_c"]
    es_t = np.exp((17.625 * t_c) / (243.04 + t_c))
    es_td = np.exp((17.625 * td_c) / (243.04 + td_c))
    era5_df["era5_rh_pct"] = (100.0 * es_td / es_t).clip(0.0, 100.0)

    era5_df.to_parquet(cache_path, index=False)
    return era5_df


def main() -> None:
    cds_probe = probe_copernicus_cds()
    grid_cells = collect_route_era5_grid_points()
    era5_df = fetch_era5_grid_from_open_meteo(grid_cells)

    valid_mask = era5_df["era5_temp_c"].notna()
    era5_summary = {
        "cds_probe": cds_probe,
        "variables_spec": ERA5_VARIABLES_SPEC,
        "unique_grid_cells_requested": len(grid_cells),
        "total_hourly_rows": len(era5_df),
        "valid_non_null_rows": int(valid_mask.sum()),
        "valid_utc_range": [
            str(era5_df.loc[valid_mask, "era5_time_utc"].min()),
            str(era5_df.loc[valid_mask, "era5_time_utc"].max()),
        ],
        "missing_counts": {
            col: int(era5_df.loc[era5_df["era5_time_utc"] <= "2026-12-12T23:00:00Z", col].isna().sum())
            for col in [
                "era5_temp_c",
                "era5_dewpoint_c",
                "era5_blh_m",
                "era5_total_cloud_cover",
                "era5_u10_ms",
                "era5_v10_ms",
            ]
        },
    }
    save_json(era5_summary, DATA_CACHE / "audit_era5.json")
    print(json.dumps(era5_summary, indent=2))


if __name__ == "__main__":
    main()
