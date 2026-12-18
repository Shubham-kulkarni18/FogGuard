"""Step 1: Fetch metadata, licenses, and compact reference datasets into data_cache/."""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

import pyarrow.parquet as pq
import requests

from common import DATA_CACHE, download_file, fetch_json, save_json


def fetch_github_repo_metadata(repo: str) -> dict:
    """Fetch repository license and default branch from GitHub API."""
    url = f"https://api.github.com/repos/{repo}"
    resp = requests.get(url, timeout=30)
    resp.raise_for_status()
    data = resp.json()
    lic = data.get("license") or {}
    return {
        "repo": repo,
        "html_url": data.get("html_url"),
        "default_branch": data.get("default_branch"),
        "license_spdx": lic.get("spdx_id"),
        "license_name": lic.get("name"),
        "description": data.get("description"),
        "pushed_at": data.get("pushed_at"),
    }


def fetch_indian_railway_data() -> dict:
    """Download stations.json and trains.json from prasenjit-27/Indian-Railway-Data."""
    meta = fetch_github_repo_metadata("prasenjit-27/Indian-Railway-Data")
    base = f"https://raw.githubusercontent.com/prasenjit-27/Indian-Railway-Data/{meta['default_branch']}"
    out_dir = DATA_CACHE / "indian_railway_data"
    stations_path = download_file(f"{base}/stations.json", out_dir / "stations.json")
    trains_path = download_file(f"{base}/trains.json", out_dir / "trains.json", timeout=180)
    meta["files"] = {
        "stations.json": stations_path.stat().st_size,
        "trains.json": trains_path.stat().st_size,
    }
    return meta


def fetch_rstgcn_data() -> dict:
    """Download and extract required RSTGCN files from Indian-Railway-Network-and-Delays.zip."""
    meta = fetch_github_repo_metadata("KoyenaChowdhury/RSTGCN")
    base = f"https://raw.githubusercontent.com/KoyenaChowdhury/RSTGCN/{meta['default_branch']}"
    out_dir = DATA_CACHE / "rstgcn"
    zip_path = download_file(
        f"{base}/Indian-Railway-Network-and-Delays.zip",
        out_dir / "Indian-Railway-Network-and-Delays.zip",
        timeout=180,
    )
    target_names = {
        "IRN_edges.csv",
        "stations_zones_mapping.json",
        "train_routes_delays_Sep2024.csv",
        "train_routes_Sep2024.csv",
    }
    extracted = {}
    with zipfile.ZipFile(zip_path, "r") as zf:
        for member in zf.namelist():
            fname = Path(member).name
            if fname in target_names:
                dest = out_dir / fname
                if not dest.exists() or dest.stat().st_size == 0:
                    with zf.open(member) as src, open(dest, "wb") as dst:
                        dst.write(src.read())
                extracted[fname] = dest.stat().st_size
    meta["files"] = extracted
    return meta


def fetch_india_geodata_railways() -> dict:
    """Download IR_Stations.parquet and IR_Tracks.parquet from india-geodata."""
    meta = fetch_github_repo_metadata("yashveeeeeeer/india-geodata")
    rail_meta = fetch_json(
        "https://raw.githubusercontent.com/yashveeeeeeer/india-geodata/main/data/infrastructure/railways/metadata.json",
        DATA_CACHE / "india_geodata" / "railways_metadata.json",
    )
    out_dir = DATA_CACHE / "india_geodata"
    release_base = "https://github.com/yashveeeeeeer/india-geodata/releases/download/infra/railways"
    ir_stations = download_file(f"{release_base}/IR_Stations.parquet", out_dir / "IR_Stations.parquet")
    ir_tracks = download_file(f"{release_base}/IR_Tracks.parquet", out_dir / "IR_Tracks.parquet", timeout=180)
    meta["railways_metadata"] = rail_meta
    meta["files"] = {
        "IR_Stations.parquet": ir_stations.stat().st_size,
        "IR_Tracks.parquet": ir_tracks.stat().st_size,
    }
    return meta


def fetch_hf_delays_metadata() -> dict:
    """Fetch file list and inspect one sample Parquet schema from each HF config."""
    api_info = fetch_json(
        "https://huggingface.co/api/datasets/pjay-in/indian-railways-delays",
        DATA_CACHE / "hf_delays" / "dataset_info.json",
    )
    tree = fetch_json(
        "https://huggingface.co/api/datasets/pjay-in/indian-railways-delays/tree/main?recursive=1",
        DATA_CACHE / "hf_delays" / "tree.json",
    )
    ntes_files = sorted([x["path"] for x in tree if x["path"].startswith("data/") and x["path"].endswith(".parquet")])
    kaggle_files = sorted(
        [x["path"] for x in tree if x["path"].startswith("2025-02-08_2026-02-07/") and x["path"].endswith(".parquet")]
    )
    file_sizes = {x["path"]: x.get("size", 0) for x in tree}

    # Download just one sample file from each config to verify schema and column types
    sample_dir = DATA_CACHE / "hf_delays" / "samples"
    ntes_sample_rel = ntes_files[-1]  # most recent NTES day
    kaggle_sample_rel = "2025-02-08_2026-02-07/2025/12/2025-12-15.parquet"
    if kaggle_sample_rel not in file_sizes:
        kaggle_sample_rel = kaggle_files[0]

    hf_raw_base = "https://huggingface.co/datasets/pjay-in/indian-railways-delays/resolve/main"
    ntes_sample_path = download_file(f"{hf_raw_base}/{ntes_sample_rel}", sample_dir / "ntes_sample.parquet")
    kaggle_sample_path = download_file(f"{hf_raw_base}/{kaggle_sample_rel}", sample_dir / "kaggle_sample.parquet")

    ntes_schema = {f.name: str(f.type) for f in pq.read_schema(ntes_sample_path)}
    kaggle_schema = {f.name: str(f.type) for f in pq.read_schema(kaggle_sample_path)}

    index = {
        "id": api_info.get("id"),
        "license": (api_info.get("cardData") or {}).get("license"),
        "configs": (api_info.get("cardData") or {}).get("configs"),
        "ntes_file_count": len(ntes_files),
        "ntes_date_range": [Path(ntes_files[0]).stem, Path(ntes_files[-1]).stem] if ntes_files else [],
        "ntes_total_bytes": sum(file_sizes[p] for p in ntes_files),
        "ntes_files": ntes_files,
        "kaggle_file_count": len(kaggle_files),
        "kaggle_date_range": [Path(kaggle_files[0]).stem, Path(kaggle_files[-1]).stem] if kaggle_files else [],
        "kaggle_total_bytes": sum(file_sizes[p] for p in kaggle_files),
        "kaggle_files": kaggle_files,
        "ntes_sample_file": ntes_sample_rel,
        "ntes_schema": ntes_schema,
        "kaggle_sample_file": kaggle_sample_rel,
        "kaggle_schema": kaggle_schema,
    }
    save_json(index, DATA_CACHE / "hf_delays" / "hf_file_index.json")
    return {
        "license": index["license"],
        "ntes_file_count": index["ntes_file_count"],
        "ntes_date_range": index["ntes_date_range"],
        "ntes_total_mb": round(index["ntes_total_bytes"] / 1e6, 2),
        "kaggle_file_count": index["kaggle_file_count"],
        "kaggle_date_range": index["kaggle_date_range"],
        "kaggle_total_mb": round(index["kaggle_total_bytes"] / 1e6, 2),
    }


def fetch_noaa_ghcnh_metadata() -> dict:
    """Download NOAA GHCNh station list and country codes from s3://noaa-ghcnh-pds."""
    base = "https://noaa-ghcnh-pds.s3.amazonaws.com/hourly/doc"
    out_dir = DATA_CACHE / "noaa_ghcnh"
    station_csv = download_file(f"{base}/ghcnh-station-list.csv", out_dir / "ghcnh-station-list.csv")
    countries_txt = download_file(f"{base}/ghcn-countries.txt", out_dir / "ghcn-countries.txt")
    return {
        "bucket": "s3://noaa-ghcnh-pds/",
        "region": "us-east-1",
        "station_list_bytes": station_csv.stat().st_size,
        "countries_bytes": countries_txt.stat().st_size,
    }


def test_open_meteo_forecast() -> dict:
    """Run a limited 2-day forecast API test for 3 North India railway hubs."""
    hubs = [
        {"code": "NDLS", "name": "New Delhi", "lat": 28.6419, "lon": 77.2194},
        {"code": "LKO", "name": "Lucknow", "lat": 26.8317, "lon": 80.9219},
        {"code": "PNBE", "name": "Patna", "lat": 25.6036, "lon": 85.1372},
    ]
    results = {}
    for hub in hubs:
        resp = requests.get(
            "https://api.open-meteo.com/v1/forecast",
            params={
                "latitude": hub["lat"],
                "longitude": hub["lon"],
                "hourly": "temperature_2m,relative_humidity_2m,dew_point_2m,visibility,wind_speed_10m",
                "forecast_days": 2,
                "timezone": "Asia/Kolkata",
            },
            timeout=20,
        )
        resp.raise_for_status()
        payload = resp.json()
        results[hub["code"]] = {
            "name": hub["name"],
            "hourly_units": payload.get("hourly_units"),
            "hours_returned": len(payload.get("hourly", {}).get("time", [])),
            "first_timestamp": (payload.get("hourly", {}).get("time") or [None])[0],
            "min_visibility_m": min(
                [v for v in payload.get("hourly", {}).get("visibility", []) if v is not None],
                default=None,
            ),
        }
    save_json(results, DATA_CACHE / "open_meteo_test.json")
    return results


def main() -> None:
    summary = {
        "indian_railway_data": fetch_indian_railway_data(),
        "rstgcn": fetch_rstgcn_data(),
        "india_geodata_railways": fetch_india_geodata_railways(),
        "hf_delays": fetch_hf_delays_metadata(),
        "noaa_ghcnh": fetch_noaa_ghcnh_metadata(),
        "open_meteo_test": test_open_meteo_forecast(),
    }
    save_json(summary, DATA_CACHE / "source_metadata.json")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
