"""Step 9 (Tasks 3 & 4): Improved multi-route NOAA + ERA5 join and quality/coverage reports."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd

from common import (
    DATA_CACHE,
    PROJECT_ROOT,
    clean_station_code,
    haversine_km,
    haversine_vec,
    save_json,
)

TARGET_TRAINS = ["15274", "13010", "13020"]
STATION_ALIASES = {
    "AYC": "FD",   # Ayodhya Cantt (formerly Faizabad Jn)
    "DDU": "MGS",  # Pt. Deen Dayal Upadhyaya Jn (formerly Mughalsarai Jn)
}
MAX_NOAA_DIST_KM = 60.0
MAX_NOAA_AGE_MIN = 180.0
THRESHOLDS_KM = [10, 25, 40, 60]


def load_station_coords() -> tuple[dict[str, tuple[float, float]], dict[str, str]]:
    with open(DATA_CACHE / "indian_railway_data" / "stations.json", "r", encoding="utf-8") as f:
        stations_raw = json.load(f)
    coords: dict[str, tuple[float, float]] = {}
    coord_note: dict[str, str] = {}
    for s in stations_raw:
        c = clean_station_code(s.get("code"))
        xy = s.get("coordinates") or {}
        lat, lon = xy.get("latitude"), xy.get("longitude")
        if c and lat is not None and lon is not None and not (lat == 0.0 and lon == 0.0):
            coords[c] = (float(lat), float(lon))
            coord_note[c] = "stations.json"
    for alias, base in STATION_ALIASES.items():
        if alias not in coords and base in coords:
            coords[alias] = coords[base]
            coord_note[alias] = f"alias->{base}"
    return coords, coord_note


def build_segments(station_coords: dict[str, tuple[float, float]], coord_note: dict[str, str]) -> pd.DataFrame:
    """Extract ordered route segments and segment midpoints for trains 15274, 13010, 13020."""
    ntes = pd.read_parquet(DATA_CACHE / "hf_delays" / "ntes_up_bihar_candidates.parquet")
    sub = ntes[(ntes["train_number_clean"].isin(TARGET_TRAINS)) & (ntes["status"] == "completed")].copy()
    sub["station_clean"] = sub["station_code"].map(clean_station_code)
    sub = sub.sort_values(["train_number_clean", "start_date", "seq"]).reset_index(drop=True)

    sub["from_station"] = sub.groupby(["train_number_clean", "start_date"])["station_clean"].shift(1)
    segs = sub[sub["from_station"].notna()].copy()
    segs["to_station"] = segs["station_clean"]
    segs["segment_sequence"] = segs["seq"].astype(int) - 1
    segs["train_number"] = segs["train_number_clean"]
    segs["journey_date"] = segs["start_date"].astype(str)

    segs["sched_arr_utc"] = pd.to_datetime(segs["scheduled_arrival"], errors="coerce", utc=True).dt.as_unit("ns")
    segs["sched_arr_ist"] = segs["sched_arr_utc"].dt.tz_convert("Asia/Kolkata")
    segs["actual_arr_utc"] = pd.to_datetime(segs["actual_arrival"], errors="coerce", utc=True).dt.as_unit("ns")
    segs["actual_arr_ist"] = segs["actual_arr_utc"].dt.tz_convert("Asia/Kolkata")

    mid_lats, mid_lons, loc_modes, seg_len_km = [], [], [], []
    for row in segs.itertuples(index=False):
        c_from = station_coords.get(row.from_station)
        c_to = station_coords.get(row.to_station)
        if c_from and c_to:
            mid_lats.append(0.5 * (c_from[0] + c_to[0]))
            mid_lons.append(0.5 * (c_from[1] + c_to[1]))
            loc_modes.append("segment_midpoint")
            seg_len_km.append(round(haversine_km(c_from[0], c_from[1], c_to[0], c_to[1]), 2))
        elif c_to:
            mid_lats.append(c_to[0])
            mid_lons.append(c_to[1])
            loc_modes.append("to_station_fallback")
            seg_len_km.append(np.nan)
        elif c_from:
            mid_lats.append(c_from[0])
            mid_lons.append(c_from[1])
            loc_modes.append("from_station_fallback")
            seg_len_km.append(np.nan)
        else:
            mid_lats.append(np.nan)
            mid_lons.append(np.nan)
            loc_modes.append("missing_coords")
            seg_len_km.append(np.nan)

    segs["query_lat"] = mid_lats
    segs["query_lon"] = mid_lons
    segs["spatial_match_mode"] = loc_modes
    segs["segment_haversine_km"] = seg_len_km
    segs["era5_grid_lat"] = (segs["query_lat"] * 4.0).round() / 4.0
    segs["era5_grid_lon"] = (segs["query_lon"] * 4.0).round() / 4.0
    segs["era5_target_utc"] = segs["sched_arr_utc"].dt.floor("h")
    segs["journey_month"] = pd.to_datetime(segs["journey_date"]).dt.strftime("%Y-%m")
    return segs.reset_index(drop=True)


def match_nearest_suitable_noaa(segs: pd.DataFrame, wx_cov: pd.DataFrame, noaa_df: pd.DataFrame) -> pd.DataFrame:
    """For each segment midpoint, match nearest NOAA station <=60km with valid reading <=180min prior."""
    # Pre-index NOAA cleaned observations per station sorted by UTC nanoseconds
    station_obs: dict[str, dict] = {}
    for gid, grp in noaa_df.groupby("noaa_station", sort=False):
        g = grp.sort_values("dt_utc").reset_index(drop=True)
        station_obs[gid] = {
            "ts_ns": g["dt_utc"].dt.as_unit("ns").astype("int64").to_numpy(),
            "df": g,
        }

    wx_ids = wx_cov["GHCN_ID"].astype(str).tolist()
    wx_lats = wx_cov["LATITUDE"].to_numpy()
    wx_lons = wx_cov["LONGITUDE"].to_numpy()
    wx_types = [
        "airport_icao" if pd.notna(x) and str(x).strip() != "" else "synop_wmo"
        for x in wx_cov["ICAO"]
    ]

    # Cache sorted candidate stations (dist <= 60km) per unique (query_lat, query_lon)
    spatial_cache: dict[tuple[float, float], tuple[str, float, list[tuple[str, float, str]]]] = {}
    for lat, lon in segs[["query_lat", "query_lon"]].dropna().drop_duplicates().itertuples(index=False):
        dists = haversine_vec(lat, lon, wx_lats, wx_lons)
        nearest_idx = int(np.argmin(dists))
        nearest_any_id = wx_ids[nearest_idx]
        nearest_any_dist = float(dists[nearest_idx])
        within_60 = [
            (wx_ids[i], float(dists[i]), wx_types[i])
            for i in np.argsort(dists)
            if dists[i] <= MAX_NOAA_DIST_KM
        ]
        spatial_cache[(lat, lon)] = (nearest_any_id, nearest_any_dist, within_60)

    n = len(segs)
    out_cols = {
        "nearest_any_noaa_station": [None] * n,
        "nearest_any_noaa_distance_km": [np.nan] * n,
        "noaa_station": [None] * n,
        "noaa_station_distance_km": [np.nan] * n,
        "noaa_source_type": [None] * n,
        "noaa_obs_time_utc": [pd.NaT] * n,
        "noaa_obs_time_ist": [pd.NaT] * n,
        "noaa_weather_age_min": [np.nan] * n,
        "noaa_temp_c": [np.nan] * n,
        "noaa_dew_point_c": [np.nan] * n,
        "noaa_humidity_pct": [np.nan] * n,
        "noaa_wind_speed_ms": [np.nan] * n,
        "noaa_visibility_km": [np.nan] * n,
        "noaa_pres_wx_code": [None] * n,
        "noaa_pres_wx_fog_flag": [np.nan] * n,
        "noaa_pres_wx_mist_flag": [np.nan] * n,
        "noaa_pres_wx_haze_flag": [np.nan] * n,
    }

    max_age_ns = int(MAX_NOAA_AGE_MIN * 60 * 1_000_000_000)
    sched_ns_arr = segs["sched_arr_utc"].astype("int64").to_numpy()
    q_lats = segs["query_lat"].to_numpy()
    q_lons = segs["query_lon"].to_numpy()

    for idx in range(n):
        lat, lon = q_lats[idx], q_lons[idx]
        t_ns = sched_ns_arr[idx]
        if np.isnan(lat) or np.isnan(lon) or t_ns < 0:
            continue
        nearest_any_id, nearest_any_dist, candidates = spatial_cache[(lat, lon)]
        out_cols["nearest_any_noaa_station"][idx] = nearest_any_id
        out_cols["nearest_any_noaa_distance_km"][idx] = round(nearest_any_dist, 2)

        # Find nearest station <=60km that actually has a valid temp reading in [t - 180min, t]
        for gid, dist_km, stype in candidates:
            obs_bundle = station_obs.get(gid)
            if not obs_bundle:
                continue
            ts_arr = obs_bundle["ts_ns"]
            pos = int(np.searchsorted(ts_arr, t_ns, side="right")) - 1
            if pos < 0:
                continue
            # Walk backward within 180-min window for a row with valid temp_c
            matched_row = None
            while pos >= 0 and (t_ns - ts_arr[pos]) <= max_age_ns:
                cand_row = obs_bundle["df"].iloc[pos]
                if pd.notna(cand_row["temp_c"]):
                    matched_row = cand_row
                    matched_age = (t_ns - ts_arr[pos]) / 60_000_000_000.0
                    break
                pos -= 1

            if matched_row is not None:
                out_cols["noaa_station"][idx] = gid
                out_cols["noaa_station_distance_km"][idx] = round(dist_km, 2)
                out_cols["noaa_source_type"][idx] = f"noaa_ghcnh_observed_{stype}"
                out_cols["noaa_obs_time_utc"][idx] = matched_row["dt_utc"]
                out_cols["noaa_obs_time_ist"][idx] = matched_row["dt_ist"]
                out_cols["noaa_weather_age_min"][idx] = round(float(matched_age), 1)
                out_cols["noaa_temp_c"][idx] = matched_row["temp_c"]
                out_cols["noaa_dew_point_c"][idx] = matched_row["dew_point_c"]
                out_cols["noaa_humidity_pct"][idx] = matched_row["humidity_pct"]
                out_cols["noaa_wind_speed_ms"][idx] = matched_row["wind_speed_ms"]
                out_cols["noaa_visibility_km"][idx] = matched_row["visibility_km"]
                out_cols["noaa_pres_wx_code"][idx] = matched_row["pres_wx_mw1_code"] or None
                out_cols["noaa_pres_wx_fog_flag"][idx] = matched_row["pres_wx_fog_flag"]
                out_cols["noaa_pres_wx_mist_flag"][idx] = matched_row["pres_wx_mist_flag"]
                out_cols["noaa_pres_wx_haze_flag"][idx] = matched_row["pres_wx_haze_flag"]
                break

    res = segs.copy()
    for k, v in out_cols.items():
        res[k] = v

    res["noaa_dew_point_depression_c"] = (res["noaa_temp_c"] - res["noaa_dew_point_c"]).round(2)
    for thr in THRESHOLDS_KM:
        res[f"noaa_matched_within_{thr}km"] = res["noaa_station_distance_km"].notna() & (
            res["noaa_station_distance_km"] <= thr
        )
    return res


def join_era5_grid(df: pd.DataFrame, era5_df: pd.DataFrame) -> pd.DataFrame:
    """Join hourly 0.25-deg ERA5 reanalysis on (grid_lat, grid_lon, floor(sched_arr_utc))."""
    era5_clean = era5_df.rename(
        columns={
            "grid_lat": "era5_grid_lat",
            "grid_lon": "era5_grid_lon",
            "era5_time_utc": "era5_target_utc",
        }
    )[
        [
            "era5_grid_lat",
            "era5_grid_lon",
            "era5_target_utc",
            "era5_time_ist",
            "era5_temp_c",
            "era5_dewpoint_c",
            "era5_dewpoint_depression_c",
            "era5_rh_pct",
            "era5_blh_m",
            "era5_total_cloud_cover",
            "era5_u10_ms",
            "era5_v10_ms",
            "era5_wind_speed_ms",
        ]
    ].drop_duplicates(subset=["era5_grid_lat", "era5_grid_lon", "era5_target_utc"])

    era5_clean["era5_target_utc"] = pd.to_datetime(era5_clean["era5_target_utc"], utc=True).dt.as_unit("ns")
    merged = df.merge(era5_clean, on=["era5_grid_lat", "era5_grid_lon", "era5_target_utc"], how="left")
    merged["era5_age_min"] = (
        (merged["sched_arr_utc"] - merged["era5_target_utc"]).dt.total_seconds() / 60.0
    ).round(1)
    merged.loc[merged["era5_temp_c"].isna(), "era5_age_min"] = np.nan
    merged["era5_source_type"] = np.where(
        merged["era5_temp_c"].notna(), "era5_reanalysis_0.25deg_open_meteo_archive", None
    )
    return merged


def compute_coverage_tables(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Compute route-level and month-level coverage summaries inside <=2026-12-12 overlap."""
    ov = df[df["sched_arr_utc"] <= "2026-12-12T23:59:59Z"].copy()

    def agg_group(sub: pd.DataFrame) -> dict:
        n = len(sub)
        obs = sub[sub["arrival_reported"] == True]  # noqa: E712
        return {
            "total_segments_overlap": n,
            "observed_arrival_segments": len(obs),
            "noaa_10km_pct": round(100.0 * sub["noaa_matched_within_10km"].mean(), 1) if n else 0.0,
            "noaa_25km_pct": round(100.0 * sub["noaa_matched_within_25km"].mean(), 1) if n else 0.0,
            "noaa_40km_pct": round(100.0 * sub["noaa_matched_within_40km"].mean(), 1) if n else 0.0,
            "noaa_60km_pct": round(100.0 * sub["noaa_matched_within_60km"].mean(), 1) if n else 0.0,
            "noaa_temp_pct": round(100.0 * sub["noaa_temp_c"].notna().mean(), 1) if n else 0.0,
            "noaa_humidity_pct": round(100.0 * sub["noaa_humidity_pct"].notna().mean(), 1) if n else 0.0,
            "noaa_dew_point_pct": round(100.0 * sub["noaa_dew_point_c"].notna().mean(), 1) if n else 0.0,
            "noaa_wind_speed_pct": round(100.0 * sub["noaa_wind_speed_ms"].notna().mean(), 1) if n else 0.0,
            "noaa_direct_visibility_pct": round(100.0 * sub["noaa_visibility_km"].notna().mean(), 1) if n else 0.0,
            "noaa_pres_wx_reported_pct": round(100.0 * sub["noaa_pres_wx_code"].notna().mean(), 1) if n else 0.0,
            "noaa_fog_events": int((sub["noaa_pres_wx_fog_flag"] == 1).sum()),
            "noaa_mist_events": int((sub["noaa_pres_wx_mist_flag"] == 1).sum()),
            "noaa_median_dist_km": round(float(sub["noaa_station_distance_km"].median()), 1) if sub["noaa_station_distance_km"].notna().any() else None,
            "noaa_median_age_min": round(float(sub["noaa_weather_age_min"].median()), 1) if sub["noaa_weather_age_min"].notna().any() else None,
            "era5_temp_pct": round(100.0 * sub["era5_temp_c"].notna().mean(), 1) if n else 0.0,
            "era5_blh_pct": round(100.0 * sub["era5_blh_m"].notna().mean(), 1) if n else 0.0,
            "era5_cloud_cover_pct": round(100.0 * sub["era5_total_cloud_cover"].notna().mean(), 1) if n else 0.0,
            "era5_wind_pct": round(100.0 * sub["era5_wind_speed_ms"].notna().mean(), 1) if n else 0.0,
            "both_noaa_and_era5_pct": round(100.0 * (sub["noaa_temp_c"].notna() & sub["era5_temp_c"].notna()).mean(), 1) if n else 0.0,
        }

    route_rows = []
    for t_no, grp in ov.groupby("train_number"):
        row = {"train_number": t_no}
        row.update(agg_group(grp))
        route_rows.append(row)
    all_row = {"train_number": "ALL_3_ROUTES"}
    all_row.update(agg_group(ov))
    route_rows.append(all_row)

    month_rows = []
    for (t_no, m), grp in ov.groupby(["train_number", "journey_month"]):
        row = {"train_number": t_no, "journey_month": m}
        row.update(agg_group(grp))
        month_rows.append(row)
    for m, grp in ov.groupby("journey_month"):
        row = {"train_number": "ALL_3_ROUTES", "journey_month": m}
        row.update(agg_group(grp))
        month_rows.append(row)

    return pd.DataFrame(route_rows), pd.DataFrame(month_rows)


def main() -> None:
    station_coords, coord_note = load_station_coords()
    wx_cov = pd.read_csv(PROJECT_ROOT / "weather_station_coverage.csv")
    noaa_df = pd.read_parquet(DATA_CACHE / "noaa_ghcnh" / "noaa_oct_dec_2026_cleaned.parquet")
    era5_df = pd.read_parquet(DATA_CACHE / "era5_grid" / "era5_north_india_oct_dec_2026.parquet")

    segs = build_segments(station_coords, coord_note)
    segs_noaa = match_nearest_suitable_noaa(segs, wx_cov, noaa_df)
    joined = join_era5_grid(segs_noaa, era5_df)

    # Format timestamps consistently in UTC & IST ISO-8601
    joined["scheduled_arrival_utc"] = joined["sched_arr_utc"].dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    joined["scheduled_arrival_ist"] = joined["sched_arr_ist"].dt.strftime("%Y-%m-%dT%H:%M:%S%z")
    joined["actual_arrival_ist"] = joined["actual_arr_ist"].dt.strftime("%Y-%m-%dT%H:%M:%S%z")
    joined["noaa_obs_time_utc"] = pd.to_datetime(joined["noaa_obs_time_utc"], utc=True).dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    joined["noaa_obs_time_ist"] = pd.to_datetime(joined["noaa_obs_time_ist"], utc=True).dt.tz_convert("Asia/Kolkata").dt.strftime("%Y-%m-%dT%H:%M:%S%z")
    joined["era5_time_utc"] = joined["era5_target_utc"].dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    joined["era5_time_ist"] = pd.to_datetime(joined["era5_time_ist"], utc=True).dt.tz_convert("Asia/Kolkata").dt.strftime("%Y-%m-%dT%H:%M:%S%z")

    keep_cols = [
        "train_number",
        "journey_date",
        "journey_month",
        "from_station",
        "to_station",
        "segment_sequence",
        "spatial_match_mode",
        "query_lat",
        "query_lon",
        "segment_haversine_km",
        "scheduled_arrival_utc",
        "scheduled_arrival_ist",
        "actual_arrival_ist",
        "arrival_delay_min",
        "arrival_reported",
        "run_quality",
        "nearest_any_noaa_station",
        "nearest_any_noaa_distance_km",
        "noaa_station",
        "noaa_station_distance_km",
        "noaa_matched_within_10km",
        "noaa_matched_within_25km",
        "noaa_matched_within_40km",
        "noaa_matched_within_60km",
        "noaa_obs_time_utc",
        "noaa_obs_time_ist",
        "noaa_weather_age_min",
        "noaa_source_type",
        "noaa_temp_c",
        "noaa_dew_point_c",
        "noaa_dew_point_depression_c",
        "noaa_humidity_pct",
        "noaa_wind_speed_ms",
        "noaa_visibility_km",
        "noaa_pres_wx_code",
        "noaa_pres_wx_fog_flag",
        "noaa_pres_wx_mist_flag",
        "noaa_pres_wx_haze_flag",
        "era5_grid_lat",
        "era5_grid_lon",
        "era5_time_utc",
        "era5_time_ist",
        "era5_age_min",
        "era5_source_type",
        "era5_temp_c",
        "era5_dewpoint_c",
        "era5_dewpoint_depression_c",
        "era5_rh_pct",
        "era5_blh_m",
        "era5_total_cloud_cover",
        "era5_u10_ms",
        "era5_v10_ms",
        "era5_wind_speed_ms",
    ]
    out_df = joined[keep_cols].sort_values(["train_number", "journey_date", "segment_sequence"]).reset_index(drop=True)
    out_df.to_csv(PROJECT_ROOT / "improved_joined_dataset.csv", index=False)

    route_cov, month_cov = compute_coverage_tables(joined)
    route_cov.to_csv(PROJECT_ROOT / "weather_coverage_by_route.csv", index=False)
    month_cov.to_csv(PROJECT_ROOT / "weather_coverage_by_month.csv", index=False)

    # Data quality summary across the joined table (<= 2026-12-12 overlap)
    ov_mask = joined["sched_arr_utc"] <= "2026-12-12T23:59:59Z"
    ov_out = out_df[ov_mask.to_numpy()]
    dup_keys = int(out_df.duplicated(subset=["train_number", "journey_date", "segment_sequence"]).sum())
    weather_cols = [
        "noaa_temp_c",
        "noaa_dew_point_c",
        "noaa_humidity_pct",
        "noaa_wind_speed_ms",
        "noaa_visibility_km",
        "noaa_pres_wx_code",
        "era5_temp_c",
        "era5_dewpoint_c",
        "era5_rh_pct",
        "era5_blh_m",
        "era5_total_cloud_cover",
        "era5_u10_ms",
        "era5_v10_ms",
    ]
    missing_report = {
        col: {
            "missing_count": int(ov_out[col].isna().sum()),
            "missing_pct": round(100.0 * ov_out[col].isna().mean(), 2),
        }
        for col in weather_cols
    }
    quality_summary = {
        "total_rows_all_dates": len(out_df),
        "overlap_rows_up_to_2026_12_12": len(ov_out),
        "duplicate_segment_keys": dup_keys,
        "missing_coords_rows": int((out_df["spatial_match_mode"] == "missing_coords").sum()),
        "leakage_checks": {
            "noaa_negative_age_count": int((out_df["noaa_weather_age_min"].dropna() < 0).sum()),
            "era5_negative_age_count": int((out_df["era5_age_min"].dropna() < 0).sum()),
        },
        "missing_report_overlap": missing_report,
    }
    save_json(quality_summary, DATA_CACHE / "audit_improved_join_quality.json")

    print("=== ROUTE COVERAGE (OVERLAP <= 2026-12-12) ===")
    print(route_cov.to_string(index=False))
    print("\n=== MONTH COVERAGE (ALL 3 ROUTES) ===")
    print(month_cov[month_cov["train_number"] == "ALL_3_ROUTES"].to_string(index=False))
    print("\n=== QUALITY & LEAKAGE CHECKS ===")
    print(json.dumps(quality_summary, indent=2))


if __name__ == "__main__":
    main()
