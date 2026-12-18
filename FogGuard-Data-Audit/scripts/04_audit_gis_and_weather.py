"""Step 4 (Tasks E & F): Audit GIS track geometry and NOAA GHCNh weather availability."""

from __future__ import annotations

import json
import struct
import xml.etree.ElementTree as ET
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed

import numpy as np
import pandas as pd
import requests

from common import (
    DATA_CACHE,
    PROJECT_ROOT,
    clean_station_code,
    download_file,
    haversine_vec,
    save_json,
)

TOP_3_TRAINS = ["15274", "13010", "13020"]


def audit_gis_tracks(station_coords: dict[str, tuple[float, float]], route_stops: set[str]) -> dict:
    """Inspect IR_Tracks.parquet and IR_Stations.parquet for exact physical route matching."""
    tr_df = pd.read_parquet(DATA_CACHE / "india_geodata" / "IR_Tracks.parquet")
    st_df = pd.read_parquet(DATA_CACHE / "india_geodata" / "IR_Stations.parquet")

    def wkb_geom_type(b: bytes) -> int | None:
        if not isinstance(b, (bytes, bytearray)) or len(b) < 5:
            return None
        endian = "<" if b[0] == 1 else ">"
        return struct.unpack(endian + "I", b[1:5])[0] & 0xFF

    gtypes = Counter(wkb_geom_type(g) for g in tr_df["geometry"])
    attr_fill = {}
    for col in ["stationfro", "stationto", "tmssection", "ersection", "linedetail", "division", "railway", "gauge", "electrified", "state"]:
        non_empty = int((tr_df[col].fillna("").astype(str).str.strip() != "").sum())
        attr_fill[col] = {"non_empty": non_empty, "pct": round(100.0 * non_empty / len(tr_df), 2)}

    dx = tr_df["bbox"].apply(lambda b: (b["xmax"] - b["xmin"]) if isinstance(b, dict) else np.nan)
    dy = tr_df["bbox"].apply(lambda b: (b["ymax"] - b["ymin"]) if isinstance(b, dict) else np.nan)
    # Approximate degree-to-km span at ~26N
    approx_span_km = np.sqrt((dx * 100.0) ** 2 + (dy * 111.0) ** 2)

    ir_codes = set(st_df["sttncode"].dropna().astype(str).str.strip().str.upper()) - {""}
    matched_route_codes = len(route_stops & ir_codes)

    return {
        "ir_tracks_rows": len(tr_df),
        "ir_stations_rows": len(st_df),
        "ir_stations_unique_codes": len(ir_codes),
        "crs": "EPSG:4326 (GeoParquet 1.1.0)",
        "geometry_types_wkb": {str(k): v for k, v in gtypes.items()},
        "track_attribute_completeness": attr_fill,
        "median_track_fragment_span_km": round(float(approx_span_km.median()), 3),
        "p90_track_fragment_span_km": round(float(approx_span_km.quantile(0.9)), 3),
        "top3_route_stops_count": len(route_stops),
        "top3_route_stops_in_ir_stations_code": matched_route_codes,
        "exact_physical_route_matching_possible": False,
        "reason": (
            "IR_Tracks.parquet stores 35,545 short (~0.9 km median) LineString fragments with 0% populated "
            "stationfro/stationto/ersection attributes and no train or route identifiers. "
            "Meanwhile RSTGCN IRN_edges.csv contains logical station-to-station edges without track polylines. "
            "Exact track matching would require snapping stations onto a cleaned topological line network "
            "and solving shortest-path routing with ambiguity at parallel/loop junctions."
        ),
    }


def list_s3_india_parquets(year: int) -> dict[str, int]:
    """List available GHCNh_IN* Parquet files for a given year via public S3 XML API."""
    ns = {"s3": "http://s3.amazonaws.com/doc/2006-03-01/"}
    files: dict[str, int] = {}
    token = None
    while True:
        params = {
            "list-type": 2,
            "prefix": f"hourly/access/by-year/{year}/parquet/GHCNh_IN",
            "max-keys": 1000,
        }
        if token:
            params["continuation-token"] = token
        resp = requests.get("https://noaa-ghcnh-pds.s3.amazonaws.com/", params=params, timeout=30)
        resp.raise_for_status()
        root = ET.fromstring(resp.text)
        for c in root.findall("s3:Contents", ns):
            key = c.find("s3:Key", ns).text
            size = int(c.find("s3:Size", ns).text)
            parts = key.split("/")[-1].split("_")
            if len(parts) >= 3:
                files[parts[1]] = size
        trunc = root.find("s3:IsTruncated", ns)
        if trunc is not None and trunc.text == "true":
            token = root.find("s3:NextContinuationToken", ns).text
        else:
            break
    return files


def inspect_station_parquet(ghcn_id: str, year: int = 2026) -> dict:
    """Download (if uncached) one GHCNh station Parquet and measure variable availability."""
    url = f"https://noaa-ghcnh-pds.s3.amazonaws.com/hourly/access/by-year/{year}/parquet/GHCNh_{ghcn_id}_{year}.parquet"
    dest = DATA_CACHE / "noaa_ghcnh" / f"by_year_{year}" / f"GHCNh_{ghcn_id}_{year}.parquet"
    download_file(url, dest, timeout=60)

    cols = [
        "DATE",
        "temperature",
        "dew_point_temperature",
        "relative_humidity",
        "wind_speed",
        "visibility",
    ]
    df = pd.read_parquet(dest, columns=cols)
    df["dt_utc"] = pd.to_datetime(df["DATE"], errors="coerce", utc=True)

    # Filter to Oct 10 - Dec 16, 2026 overlap with NTES
    win_mask = (df["dt_utc"] >= "2026-10-10T00:00:00Z") & (df["dt_utc"] <= "2026-12-16T23:59:59Z")

    def calc_avail(sub: pd.DataFrame) -> dict:
        n = len(sub)
        if n == 0:
            return {
                "obs": 0,
                "vis_pct": 0.0,
                "rh_pct": 0.0,
                "td_pct": 0.0,
                "temp_pct": 0.0,
                "ws_pct": 0.0,
                "anomalies": 0,
            }
        temp = pd.to_numeric(sub["temperature"], errors="coerce")
        td = pd.to_numeric(sub["dew_point_temperature"], errors="coerce")
        rh = pd.to_numeric(sub["relative_humidity"], errors="coerce")
        ws = pd.to_numeric(sub["wind_speed"], errors="coerce")
        vis = pd.to_numeric(sub["visibility"], errors="coerce")

        # Count physically plausible vs out-of-range anomalies
        anomalies = int(
            ((temp < -10) | (temp > 55)).sum()
            + ((td < -20) | (td > 45)).sum()
            + ((rh < 0) | (rh > 100)).sum()
            + ((ws < 0) | (ws > 100)).sum()
            + ((vis < 0) | (vis > 100)).sum()
        )
        valid_temp = temp.between(-10, 55)
        valid_td = td.between(-20, 45)
        valid_rh = rh.between(0, 100)
        valid_ws = ws.between(0, 100)
        valid_vis = vis.between(0, 100)

        return {
            "obs": n,
            "vis_pct": round(100.0 * valid_vis.sum() / n, 1),
            "rh_pct": round(100.0 * valid_rh.sum() / n, 1),
            "td_pct": round(100.0 * valid_td.sum() / n, 1),
            "temp_pct": round(100.0 * valid_temp.sum() / n, 1),
            "ws_pct": round(100.0 * valid_ws.sum() / n, 1),
            "anomalies": anomalies,
        }

    full_stats = calc_avail(df)
    oct_dec_stats = calc_avail(df[win_mask])
    # Cadence estimate in Oct-Dec (median gap in minutes)
    sub_dt = df.loc[win_mask, "dt_utc"].sort_values().dropna()
    diffs = sub_dt.diff().dt.total_seconds().dropna() / 60.0
    median_cadence_min = round(float(diffs[diffs > 0].median()), 1) if len(diffs[diffs > 0]) else None

    return {
        "ghcn_id": ghcn_id,
        "min_date_utc": str(df["dt_utc"].min()) if len(df) else None,
        "max_date_utc": str(df["dt_utc"].max()) if len(df) else None,
        "obs_2026": full_stats["obs"],
        "vis_2026_pct": full_stats["vis_pct"],
        "rh_2026_pct": full_stats["rh_pct"],
        "td_2026_pct": full_stats["td_pct"],
        "temp_2026_pct": full_stats["temp_pct"],
        "ws_2026_pct": full_stats["ws_pct"],
        "anomalies_2026": full_stats["anomalies"],
        "obs_oct_dec_2026": oct_dec_stats["obs"],
        "vis_oct_dec_pct": oct_dec_stats["vis_pct"],
        "rh_oct_dec_pct": oct_dec_stats["rh_pct"],
        "td_oct_dec_pct": oct_dec_stats["td_pct"],
        "temp_oct_dec_pct": oct_dec_stats["temp_pct"],
        "ws_oct_dec_pct": oct_dec_stats["ws_pct"],
        "median_cadence_min": median_cadence_min,
    }


def main() -> None:
    with open(DATA_CACHE / "indian_railway_data" / "stations.json", "r", encoding="utf-8") as f:
        stations_raw = json.load(f)
    station_coords = {}
    for s in stations_raw:
        c = clean_station_code(s.get("code"))
        coords = s.get("coordinates") or {}
        lat, lon = coords.get("latitude"), coords.get("longitude")
        if c and lat is not None and lon is not None and not (lat == 0.0 and lon == 0.0):
            station_coords[c] = (float(lat), float(lon))

    ntes_df = pd.read_parquet(DATA_CACHE / "hf_delays" / "ntes_up_bihar_candidates.parquet")
    ntes_top3 = ntes_df[ntes_df["train_number_clean"].isin(TOP_3_TRAINS)].copy()
    ntes_top3["station_clean"] = ntes_top3["station_code"].map(clean_station_code)

    route_stops_by_train: dict[str, list[str]] = {}
    all_top3_stops: set[str] = set()
    for t_no in TOP_3_TRAINS:
        sub = ntes_top3[ntes_top3["train_number_clean"] == t_no]
        # Ordered unique stops by median seq
        ordered = sub.groupby("station_clean")["seq"].median().sort_values().index.tolist()
        route_stops_by_train[t_no] = ordered
        all_top3_stops.update(ordered)

    # Task E: GIS track geometry audit
    gis_audit = audit_gis_tracks(station_coords, all_top3_stops)

    # Task F: NOAA GHCNh metadata & distance to top 3 routes
    ghcnh_st = pd.read_csv(DATA_CACHE / "noaa_ghcnh" / "ghcnh-station-list.csv")
    india_st = ghcnh_st[ghcnh_st["GHCN_ID"].astype(str).str.startswith("IN")].copy().reset_index(drop=True)

    s3_2025 = list_s3_india_parquets(2025)
    s3_2026 = list_s3_india_parquets(2026)
    india_st["has_2025_file"] = india_st["GHCN_ID"].isin(s3_2025)
    india_st["has_2026_file"] = india_st["GHCN_ID"].isin(s3_2026)

    # Compute minimum distance from each India weather station to any stop on the Top 3 routes
    valid_route_stops = [(c, *station_coords[c]) for c in sorted(all_top3_stops) if c in station_coords]
    stop_codes = [x[0] for x in valid_route_stops]
    stop_lats = np.array([x[1] for x in valid_route_stops])
    stop_lons = np.array([x[2] for x in valid_route_stops])

    min_dists = []
    nearest_rail_stops = []
    nearby_trains_list = []

    for row in india_st.itertuples(index=False):
        d_arr = haversine_vec(float(row.LATITUDE), float(row.LONGITUDE), stop_lats, stop_lons)
        best_idx = int(np.argmin(d_arr))
        min_d = float(d_arr[best_idx])
        min_dists.append(round(min_d, 2))
        nearest_rail_stops.append(stop_codes[best_idx])

        # Which of the top 3 routes come within 60 km of this weather station?
        near_trains = []
        for t_no in TOP_3_TRAINS:
            t_stops = [c for c in route_stops_by_train[t_no] if c in station_coords]
            t_lats = np.array([station_coords[c][0] for c in t_stops])
            t_lons = np.array([station_coords[c][1] for c in t_stops])
            if len(t_lats) and float(haversine_vec(float(row.LATITUDE), float(row.LONGITUDE), t_lats, t_lons).min()) <= 60.0:
                near_trains.append(t_no)
        nearby_trains_list.append(",".join(near_trains))

    india_st["min_dist_to_top3_routes_km"] = min_dists
    india_st["nearest_rail_station"] = nearest_rail_stops
    india_st["near_top3_trains_60km"] = nearby_trains_list

    # Select India stations within 60 km of Top 3 routes that have 2026 parquet data
    near_active = india_st[(india_st["min_dist_to_top3_routes_km"] <= 60.0) & india_st["has_2026_file"]].copy()
    print(f"Found {len(near_active)} active 2026 NOAA GHCNh stations within 60 km of routes {TOP_3_TRAINS}. Auditing hourly availability...")

    station_metrics = []
    with ThreadPoolExecutor(max_workers=6) as pool:
        futs = {pool.submit(inspect_station_parquet, gid, 2026): gid for gid in near_active["GHCN_ID"]}
        for fut in as_completed(futs):
            station_metrics.append(fut.result())

    metrics_df = pd.DataFrame(station_metrics)
    cov_df = near_active.merge(metrics_df, left_on="GHCN_ID", right_on="ghcn_id", how="left").drop(columns=["ghcn_id"])
    cov_df = cov_df.sort_values(["min_dist_to_top3_routes_km", "vis_oct_dec_pct"], ascending=[True, False])

    out_csv = PROJECT_ROOT / "weather_station_coverage.csv"
    cov_df.to_csv(out_csv, index=False)

    # Also evaluate stop-level nearest weather station distance for each of the Top 3 routes
    active_ids = set(cov_df["GHCN_ID"])
    active_meta = cov_df[cov_df["vis_oct_dec_pct"] > 0].copy()
    route_weather_summary = {}
    for t_no in TOP_3_TRAINS:
        t_stops = [c for c in route_stops_by_train[t_no] if c in station_coords]
        dists_any = []
        dists_vis = []
        for c in t_stops:
            lat, lon = station_coords[c]
            d_all = haversine_vec(lat, lon, cov_df["LATITUDE"].values, cov_df["LONGITUDE"].values)
            dists_any.append(float(d_all.min()))
            if len(active_meta):
                d_vis = haversine_vec(lat, lon, active_meta["LATITUDE"].values, active_meta["LONGITUDE"].values)
                dists_vis.append(float(d_vis.min()))
        route_weather_summary[t_no] = {
            "stops_with_coords": len(t_stops),
            "stops_within_30km_of_vis_station": sum(1 for d in dists_vis if d <= 30.0),
            "stops_within_60km_of_vis_station": sum(1 for d in dists_vis if d <= 60.0),
            "median_dist_to_vis_station_km": round(float(np.median(dists_vis)), 1) if dists_vis else None,
            "max_dist_to_vis_station_km": round(float(np.max(dists_vis)), 1) if dists_vis else None,
        }

    weather_audit = {
        "total_ghcnh_stations_global": len(ghcnh_st),
        "total_ghcnh_india_stations": len(india_st),
        "india_stations_with_2025_parquet": int(india_st["has_2025_file"].sum()),
        "india_stations_with_2026_parquet": int(india_st["has_2026_file"].sum()),
        "near_top3_routes_60km_total": int((india_st["min_dist_to_top3_routes_km"] <= 60.0).sum()),
        "near_top3_routes_60km_active_2026": len(cov_df),
        "stations_with_oct_dec_visibility_gt_0": int((cov_df["vis_oct_dec_pct"] > 0).sum()),
        "stations_with_hourly_or_better_cadence_le_60min": int((cov_df["median_cadence_min"].fillna(999) <= 60).sum()),
        "route_weather_proximity_summary": route_weather_summary,
    }

    save_json({"gis_audit": gis_audit, "weather_audit": weather_audit}, DATA_CACHE / "audit_gis_weather.json")
    print("\n=== GIS TRACK AUDIT ===")
    print(json.dumps(gis_audit, indent=2))
    print("\n=== NOAA GHCNh WEATHER AUDIT ===")
    print(json.dumps(weather_audit, indent=2))
    print(f"\nSaved {len(cov_df)} rows to {out_csv}")
    print("\nTop 20 nearby active 2026 weather stations:")
    show_cols = [
        "GHCN_ID",
        "NAME",
        "ICAO",
        "nearest_rail_station",
        "min_dist_to_top3_routes_km",
        "obs_oct_dec_2026",
        "median_cadence_min",
        "vis_oct_dec_pct",
        "rh_oct_dec_pct",
        "temp_oct_dec_pct",
        "anomalies_2026",
    ]
    print(cov_df.head(20)[show_cols].to_string(index=False))


if __name__ == "__main__":
    main()
