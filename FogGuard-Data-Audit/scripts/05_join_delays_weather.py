"""Step 5 (Tasks G, H, I): Join best candidate train (15274) delays with NOAA GHCNh weather."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from common import DATA_CACHE, PROJECT_ROOT, clean_station_code, haversine_vec, save_json

BEST_TRAIN = "15274"
MAX_LOOKBACK_MIN = 180  # Strict backward join: weather obs <= scheduled_arrival within 3 hours


def load_station_coords() -> dict[str, tuple[float, float]]:
    with open(DATA_CACHE / "indian_railway_data" / "stations.json", "r", encoding="utf-8") as f:
        stations_raw = json.load(f)
    coords = {}
    for s in stations_raw:
        c = clean_station_code(s.get("code"))
        xy = s.get("coordinates") or {}
        lat, lon = xy.get("latitude"), xy.get("longitude")
        if c and lat is not None and lon is not None and not (lat == 0.0 and lon == 0.0):
            coords[c] = (float(lat), float(lon))
    return coords


def load_cleaned_weather(wx_ids: list[str]) -> pd.DataFrame:
    """Load cached 2026 GHCNh Parquet files, convert UTC->IST, and QC-clean out-of-range values."""
    frames = []
    base = DATA_CACHE / "noaa_ghcnh" / "by_year_2026"
    cols = ["STATION", "DATE", "temperature", "dew_point_temperature", "relative_humidity", "wind_speed", "visibility"]
    for gid in sorted(set(wx_ids)):
        p = base / f"GHCNh_{gid}_2026.parquet"
        if not p.exists():
            continue
        w = pd.read_parquet(p, columns=cols)
        w["weather_station"] = gid
        dt_utc = pd.to_datetime(w["DATE"], errors="coerce", utc=True)
        w["weather_obs_dt_ist"] = dt_utc.dt.tz_convert("Asia/Kolkata")

        temp = pd.to_numeric(w["temperature"], errors="coerce")
        td = pd.to_numeric(w["dew_point_temperature"], errors="coerce")
        rh = pd.to_numeric(w["relative_humidity"], errors="coerce")
        ws = pd.to_numeric(w["wind_speed"], errors="coerce")
        vis = pd.to_numeric(w["visibility"], errors="coerce")

        # Null out unphysical anomalies (e.g. RH=6121, T=-29.6 in UP/Bihar)
        w["temperature"] = temp.where(temp.between(-10.0, 55.0))
        w["dew_point"] = td.where(td.between(-20.0, 45.0))
        w["humidity"] = rh.where(rh.between(0.0, 100.0))
        w["wind_speed"] = ws.where(ws.between(0.0, 100.0))
        w["visibility"] = vis.where(vis.between(0.0, 100.0))

        # Keep only rows that have at least one valid meteorological reading
        has_any = w[["temperature", "dew_point", "humidity", "wind_speed", "visibility"]].notna().any(axis=1)
        w = w.loc[has_any & w["weather_obs_dt_ist"].notna(), [
            "weather_station",
            "weather_obs_dt_ist",
            "visibility",
            "humidity",
            "dew_point",
            "temperature",
            "wind_speed",
        ]]
        frames.append(w)

    wx_all = pd.concat(frames, ignore_index=True)
    # Deduplicate same station + timestamp if any
    wx_all = wx_all.sort_values(["weather_station", "weather_obs_dt_ist"]).drop_duplicates(
        subset=["weather_station", "weather_obs_dt_ist"], keep="last"
    )
    return wx_all


def main() -> None:
    station_coords = load_station_coords()
    wx_cov = pd.read_csv(PROJECT_ROOT / "weather_station_coverage.csv")

    ntes_df = pd.read_parquet(DATA_CACHE / "hf_delays" / "ntes_up_bihar_candidates.parquet")
    tr = ntes_df[ntes_df["train_number_clean"] == BEST_TRAIN].copy()
    tr["station_clean"] = tr["station_code"].map(clean_station_code)
    tr = tr.sort_values(["start_date", "seq"]).reset_index(drop=True)

    # Audit train 15274 run statuses before filtering to usable completed runs
    run_status_counts = tr.drop_duplicates(["start_date"])["status"].value_counts(dropna=False).to_dict()
    dup_stop_rows = int(tr.duplicated(subset=["start_date", "seq", "station_clean"]).sum())

    # Build consecutive segments (from_station -> to_station) for completed runs
    completed = tr[tr["status"] == "completed"].copy()
    completed["from_station"] = completed.groupby("start_date")["station_clean"].shift(1)
    completed["from_seq"] = completed.groupby("start_date")["seq"].shift(1)
    segments = completed[completed["from_station"].notna()].copy()
    segments["segment_sequence"] = segments["seq"].astype(int) - 1
    segments["to_station"] = segments["station_clean"]

    # Map each to_station to its nearest active GHCNh weather station
    nearest_wx = {}
    for st_code in segments["to_station"].unique():
        if st_code not in station_coords:
            nearest_wx[st_code] = (None, np.nan)
            continue
        lat, lon = station_coords[st_code]
        dists = haversine_vec(lat, lon, wx_cov["LATITUDE"].values, wx_cov["LONGITUDE"].values)
        idx = int(np.argmin(dists))
        nearest_wx[st_code] = (str(wx_cov.iloc[idx]["GHCN_ID"]), round(float(dists[idx]), 2))

    segments["weather_station"] = segments["to_station"].map(lambda c: nearest_wx[c][0])
    segments["weather_station_distance_km"] = segments["to_station"].map(lambda c: nearest_wx[c][1])

    # Load cleaned weather observations for matched stations
    wx_ids = [w for w, _ in nearest_wx.values() if w is not None]
    wx_all = load_cleaned_weather(wx_ids)

    # Ensure scheduled_arrival and actual_arrival are tz-aware IST timestamps with matching ns precision
    segments["sched_arr_dt"] = pd.to_datetime(segments["scheduled_arrival"], errors="coerce", utc=True).dt.tz_convert("Asia/Kolkata").dt.as_unit("ns")
    segments["actual_arr_dt"] = pd.to_datetime(segments["actual_arrival"], errors="coerce", utc=True).dt.tz_convert("Asia/Kolkata").dt.as_unit("ns")
    wx_all["weather_obs_dt_ist"] = wx_all["weather_obs_dt_ist"].dt.as_unit("ns")

    # Strict backward asof join on (weather_station, weather_obs_dt_ist <= sched_arr_dt)
    seg_valid_ts = segments[segments["sched_arr_dt"].notna() & segments["weather_station"].notna()].sort_values("sched_arr_dt").copy()
    wx_sorted = wx_all.sort_values("weather_obs_dt_ist").copy()

    joined = pd.merge_asof(
        seg_valid_ts,
        wx_sorted,
        left_on="sched_arr_dt",
        right_on="weather_obs_dt_ist",
        by="weather_station",
        direction="backward",
        tolerance=pd.Timedelta(minutes=MAX_LOOKBACK_MIN),
    )

    joined["train_number"] = BEST_TRAIN
    joined["journey_date"] = joined["start_date"].astype(str)
    joined["scheduled_arrival"] = joined["sched_arr_dt"].dt.strftime("%Y-%m-%d %H:%M:%S%z")
    joined["actual_arrival"] = joined["actual_arr_dt"].dt.strftime("%Y-%m-%d %H:%M:%S%z")
    joined["weather_obs_time_ist"] = joined["weather_obs_dt_ist"].dt.strftime("%Y-%m-%d %H:%M:%S%z")
    joined["weather_lag_min"] = ((joined["sched_arr_dt"] - joined["weather_obs_dt_ist"]).dt.total_seconds() / 60.0).round(1)

    # Exact required columns first, plus transparent audit columns separating observed vs estimated arrivals
    required_cols = [
        "train_number",
        "journey_date",
        "from_station",
        "to_station",
        "segment_sequence",
        "scheduled_arrival",
        "actual_arrival",
        "arrival_delay_min",
        "weather_station",
        "weather_station_distance_km",
        "visibility",
        "humidity",
        "dew_point",
        "temperature",
        "wind_speed",
    ]
    audit_cols = ["arrival_reported", "run_quality", "weather_obs_time_ist", "weather_lag_min"]

    out_df = joined[required_cols + audit_cols].sort_values(["journey_date", "segment_sequence"]).reset_index(drop=True)
    out_path = PROJECT_ROOT / "sample_joined_dataset.csv"
    out_df.to_csv(out_path, index=False)

    # Compute detailed data quality and join metrics (separating observed vs estimated)
    overlap_mask = pd.to_datetime(out_df["journey_date"]) <= "2026-12-12"
    ov = out_df[overlap_mask]
    obs_mask = ov["arrival_reported"] == True  # noqa: E712

    join_summary = {
        "train_number": BEST_TRAIN,
        "total_ntes_runs": int(tr["start_date"].nunique()),
        "ntes_run_status_counts": {str(k): int(v) for k, v in run_status_counts.items()},
        "duplicate_stop_rows": dup_stop_rows,
        "total_completed_segments": len(out_df),
        "date_range_all_segments": [str(out_df["journey_date"].min()), str(out_df["journey_date"].max())],
        "overlap_segments_up_to_2026_12_12": int(len(ov)),
        "overlap_reported_observed_arrivals": int(obs_mask.sum()),
        "overlap_estimated_arrivals": int((~obs_mask).sum()),
        "overlap_weather_matched_any_field": int((ov["temperature"].notna() | ov["visibility"].notna()).sum()),
        "overlap_weather_matched_temp_pct": round(100.0 * ov["temperature"].notna().mean(), 1),
        "overlap_weather_matched_humidity_pct": round(100.0 * ov["humidity"].notna().mean(), 1),
        "overlap_weather_matched_dew_point_pct": round(100.0 * ov["dew_point"].notna().mean(), 1),
        "overlap_weather_matched_wind_speed_pct": round(100.0 * ov["wind_speed"].notna().mean(), 1),
        "overlap_weather_matched_visibility_pct": round(100.0 * ov["visibility"].notna().mean(), 1),
        "median_weather_station_distance_km": round(float(ov["weather_station_distance_km"].median()), 1),
        "max_weather_station_distance_km": round(float(ov["weather_station_distance_km"].max()), 1),
        "median_weather_lag_min": round(float(ov["weather_lag_min"].dropna().median()), 1) if ov["weather_lag_min"].notna().any() else None,
        "observed_delay_mean_min": round(float(ov.loc[obs_mask, "arrival_delay_min"].mean()), 2),
        "observed_delay_median_min": round(float(ov.loc[obs_mask, "arrival_delay_min"].median()), 2),
        "estimated_delay_mean_min": round(float(ov.loc[~obs_mask, "arrival_delay_min"].mean()), 2) if (~obs_mask).any() else None,
    }
    save_json(join_summary, DATA_CACHE / "join_summary.json")
    print(json.dumps(join_summary, indent=2))
    print(f"\nSaved {len(out_df)} rows to {out_path}")
    print("\nSample 8 rows (non-null weather):")
    sample_show = out_df[out_df["temperature"].notna()].head(8)[
        [
            "journey_date",
            "from_station",
            "to_station",
            "segment_sequence",
            "arrival_delay_min",
            "arrival_reported",
            "weather_station",
            "weather_station_distance_km",
            "visibility",
            "humidity",
            "temperature",
            "weather_lag_min",
        ]
    ]
    print(sample_show.to_string(index=False))


if __name__ == "__main__":
    main()
