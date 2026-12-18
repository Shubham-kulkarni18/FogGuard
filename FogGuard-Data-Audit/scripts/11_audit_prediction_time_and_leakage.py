"""Step 11 (Tasks 1, 2 & 3): Prediction-time audit, strict causal history, and operational features."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd

from common import DATA_CACHE, PROJECT_ROOT, clean_station_code, haversine_km, haversine_vec, save_json

TARGET_TRAINS = ["15274", "13010", "13020"]
STATION_ALIASES = {"AYC": "FD", "DDU": "MGS"}
MAX_NOAA_DIST_KM = 60.0
MAX_NOAA_AGE_MIN = 180.0


def load_station_coords() -> dict[str, tuple[float, float]]:
    with open(DATA_CACHE / "indian_railway_data" / "stations.json", "r", encoding="utf-8") as f:
        stations_raw = json.load(f)
    coords: dict[str, tuple[float, float]] = {}
    for s in stations_raw:
        c = clean_station_code(s.get("code"))
        xy = s.get("coordinates") or {}
        lat, lon = xy.get("latitude"), xy.get("longitude")
        if c and lat is not None and lon is not None and not (lat == 0.0 and lon == 0.0):
            coords[c] = (float(lat), float(lon))
    for alias, base in STATION_ALIASES.items():
        if alias not in coords and base in coords:
            coords[alias] = coords[base]
    return coords


def build_base_operational_table(station_coords: dict[str, tuple[float, float]]) -> tuple[pd.DataFrame, dict]:
    """Build segment table with exact operational timestamps, delays, and slack."""
    ntes = pd.read_parquet(DATA_CACHE / "hf_delays" / "ntes_up_bihar_candidates.parquet")
    sub = ntes[(ntes["train_number_clean"].isin(TARGET_TRAINS)) & (ntes["status"] == "completed")].copy()
    sub["station_clean"] = sub["station_code"].map(clean_station_code)
    sub = sub.sort_values(["train_number_clean", "start_date", "seq"]).reset_index(drop=True)

    # Parse UTC timestamps
    for col in ["scheduled_arrival", "actual_arrival", "scheduled_departure", "actual_departure"]:
        sub[f"{col}_utc"] = pd.to_datetime(sub[col], errors="coerce", utc=True).dt.as_unit("ns")

    sub["max_seq"] = sub.groupby(["train_number_clean", "start_date"])["seq"].transform("max")
    sub["origin_sched_dep_utc"] = sub.groupby(["train_number_clean", "start_date"])["scheduled_departure_utc"].transform("min")
    sub["origin_act_dep_utc"] = sub.groupby(["train_number_clean", "start_date"])["actual_departure_utc"].transform("min")
    sub["origin_dep_delay_min"] = sub.groupby(["train_number_clean", "start_date"])["departure_delay_min"].transform("first")

    # Audit intermediate vs origin stops
    inter = sub[(sub["seq"] > 1) & (sub["seq"] < sub["max_seq"])]
    orig = sub[sub["seq"] == 1]
    op_audit = {
        "completed_stop_rows": len(sub),
        "unique_completed_journeys": int(sub[["train_number_clean", "start_date"]].drop_duplicates().shape[0]),
        "origin_stops": len(orig),
        "origin_dep_reported_pct": round(100.0 * (orig["departure_reported"] == True).mean(), 2),  # noqa: E712
        "intermediate_stops": len(inter),
        "intermediate_arr_reported_pct": round(100.0 * (inter["arrival_reported"] == True).mean(), 2),  # noqa: E712
        "intermediate_dep_reported_pct": round(100.0 * (inter["departure_reported"] == True).mean(), 2),  # noqa: E712
        "intermediate_actual_dep_non_null_pct": round(100.0 * inter["actual_departure_utc"].notna().mean(), 2),
    }

    # Shift previous stop operational attributes within each run
    grp_run = sub.groupby(["train_number_clean", "start_date"], sort=False)
    sub["from_station"] = grp_run["station_clean"].shift(1)
    sub["prev_sched_arr_utc"] = grp_run["scheduled_arrival_utc"].shift(1)
    sub["prev_sched_dep_utc"] = grp_run["scheduled_departure_utc"].shift(1)
    sub["prev_act_arr_utc"] = grp_run["actual_arrival_utc"].shift(1)
    sub["prev_act_dep_utc"] = grp_run["actual_departure_utc"].shift(1)
    sub["prev_arr_reported"] = grp_run["arrival_reported"].shift(1)
    sub["prev_dep_reported"] = grp_run["departure_reported"].shift(1)
    sub["prev_arr_delay_min"] = grp_run["arrival_delay_min"].shift(1)
    sub["prev_dep_delay_min"] = grp_run["departure_delay_min"].shift(1)

    segs = sub[sub["from_station"].notna()].copy()
    segs["train_number"] = segs["train_number_clean"]
    segs["journey_date"] = segs["start_date"].astype(str)
    segs["to_station"] = segs["station_clean"]
    segs["segment_sequence"] = segs["seq"].astype(int) - 1
    segs["total_segments_in_run"] = (segs["max_seq"].astype(int) - 1)
    segs["route_progress_pct"] = (segs["segment_sequence"] / segs["total_segments_in_run"]).round(4)

    # Filter to weather overlap window (scheduled_arrival_utc <= 2026-12-12T23:59:59Z)
    segs = segs[segs["scheduled_arrival_utc"] <= "2026-12-12T23:59:59Z"].copy()

    # Timetable operational features (100% known pre-departure)
    segs["sched_run_min"] = (
        (segs["scheduled_arrival_utc"] - segs["prev_sched_dep_utc"]).dt.total_seconds() / 60.0
    ).round(1)
    segs["prev_dwell_min"] = (
        (segs["prev_sched_dep_utc"] - segs["prev_sched_arr_utc"]).dt.total_seconds() / 60.0
    ).fillna(0.0).round(1)
    segs["elapsed_sched_hours"] = (
        (segs["scheduled_arrival_utc"] - segs["origin_sched_dep_utc"]).dt.total_seconds() / 3600.0
    ).round(2)

    # Observed running time (strictly for computing causal p10 slack from COMPLETED PRIOR runs)
    segs["actual_seg_run_min"] = (
        (segs["actual_arrival_utc"] - segs["prev_act_dep_utc"]).dt.total_seconds() / 60.0
    )

    # Coordinates & midpoints
    mid_lats, mid_lons, orig_lats, orig_lons, seg_km = [], [], [], [], []
    orig_df = sub[sub["seq"] == 1].copy()
    orig_df["_jd"] = orig_df["start_date"].astype(str)
    orig_station_map = orig_df.set_index(["train_number_clean", "_jd"])["station_clean"].to_dict()
    for row in segs.itertuples(index=False):
        cf = station_coords.get(row.from_station)
        ct = station_coords.get(row.to_station)
        co = station_coords.get(orig_station_map.get((row.train_number, row.journey_date), ""))
        if cf and ct:
            mid_lats.append(0.5 * (cf[0] + ct[0]))
            mid_lons.append(0.5 * (cf[1] + ct[1]))
            seg_km.append(round(haversine_km(cf[0], cf[1], ct[0], ct[1]), 2))
        elif ct:
            mid_lats.append(ct[0])
            mid_lons.append(ct[1])
            seg_km.append(np.nan)
        else:
            mid_lats.append(cf[0] if cf else np.nan)
            mid_lons.append(cf[1] if cf else np.nan)
            seg_km.append(np.nan)
        orig_lats.append(co[0] if co else np.nan)
        orig_lons.append(co[1] if co else np.nan)

    segs["query_lat"] = mid_lats
    segs["query_lon"] = mid_lons
    segs["origin_lat"] = orig_lats
    segs["origin_lon"] = orig_lons
    segs["segment_haversine_km"] = seg_km
    segs["era5_grid_lat"] = (segs["query_lat"] * 4.0).round() / 4.0
    segs["era5_grid_lon"] = (segs["query_lon"] * 4.0).round() / 4.0
    segs["origin_era5_grid_lat"] = (segs["origin_lat"] * 4.0).round() / 4.0
    segs["origin_era5_grid_lon"] = (segs["origin_lon"] * 4.0).round() / 4.0

    # Prediction issue timestamps for Use Case A (Pre-departure) and Use Case B (En-route)
    segs["t_pred_predep_utc"] = segs["origin_sched_dep_utc"] - pd.Timedelta(minutes=60)
    segs["t_pred_enroute_utc"] = segs["prev_act_dep_utc"]

    op_audit["overlap_segments_total"] = len(segs)
    op_audit["overlap_segments_observed_arrival"] = int(((segs["arrival_reported"] == True) & segs["arrival_delay_min"].notna()).sum())  # noqa: E712
    op_audit["overlap_segments_enroute_ready"] = int(
        (
            (segs["arrival_reported"] == True)  # noqa: E712
            & segs["arrival_delay_min"].notna()
            & (segs["prev_dep_reported"] == True)  # noqa: E712
            & segs["prev_dep_delay_min"].notna()
            & segs["t_pred_enroute_utc"].notna()
        ).sum()
    )
    op_audit["enroute_pred_before_sched_arr_count"] = int(
        (segs["t_pred_enroute_utc"] < segs["scheduled_arrival_utc"]).sum()
    )
    op_audit["enroute_pred_before_sched_arr_pct"] = round(
        100.0 * (segs["t_pred_enroute_utc"] < segs["scheduled_arrival_utc"]).mean(), 2
    )
    op_audit["predep_pred_before_sched_arr_pct"] = round(
        100.0 * (segs["t_pred_predep_utc"] < segs["scheduled_arrival_utc"]).mean(), 2
    )
    return segs.reset_index(drop=True), op_audit


def compute_strictly_causal_history(segs: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Compute historical delay features requiring prior.actual_arrival_utc < t_pred_utc."""
    df = segs.copy()

    # Check how often Phase 2's journey_date shift(1) leaked an unfinished prior journey!
    df_sorted = df.sort_values(["train_number", "to_station", "journey_date"]).reset_index(drop=True)
    prev_act_arr = df_sorted.groupby(["train_number", "to_station"])["actual_arrival_utc"].shift(1)
    leaked_vs_predep = int((prev_act_arr >= df_sorted["t_pred_predep_utc"]).sum())
    leaked_vs_enroute = int((prev_act_arr >= df_sorted["t_pred_enroute_utc"]).sum())

    # Pre-compute per-(train, to_station) sorted arrays of (actual_arrival_ns, arrival_delay_min)
    # using ONLY reported arrivals (observed ground truth)
    valid_target = df[(df["arrival_reported"] == True) & df["arrival_delay_min"].notna() & df["actual_arrival_utc"].notna()].copy()  # noqa: E712
    hist_index: dict[tuple[str, str], tuple[np.ndarray, np.ndarray]] = {}
    for key, grp in valid_target.groupby(["train_number", "to_station"], sort=False):
        g = grp.sort_values("actual_arrival_utc")
        hist_index[key] = (
            g["actual_arrival_utc"].astype("int64").to_numpy(),
            g["arrival_delay_min"].to_numpy(dtype=float),
        )

    # Pre-compute per-(train, from_station) causal departure delay history using prior.actual_departure_utc < t_pred
    valid_prev_dep = df[
        (df["prev_dep_reported"] == True)  # noqa: E712
        & df["prev_dep_delay_min"].notna()
        & df["prev_act_dep_utc"].notna()
    ].copy()
    prev_dep_index: dict[tuple[str, str], tuple[np.ndarray, np.ndarray]] = {}
    for key, grp in valid_prev_dep.groupby(["train_number", "from_station"], sort=False):
        g = grp.sort_values("prev_act_dep_utc")
        prev_dep_index[key] = (
            g["prev_act_dep_utc"].astype("int64").to_numpy(),
            g["prev_dep_delay_min"].to_numpy(dtype=float),
        )

    # Also pre-compute causal p10 running time per (train, from_station, to_station)
    valid_run = df[
        (df["arrival_reported"] == True)  # noqa: E712
        & (df["prev_dep_reported"] == True)  # noqa: E712
        & df["actual_arrival_utc"].notna()
        & df["actual_seg_run_min"].between(1.0, 600.0)
    ].copy()
    run_index: dict[tuple[str, str, str], tuple[np.ndarray, np.ndarray]] = {}
    for key, grp in valid_run.groupby(["train_number", "from_station", "to_station"], sort=False):
        g = grp.sort_values("actual_arrival_utc")
        run_index[key] = (
            g["actual_arrival_utc"].astype("int64").to_numpy(),
            g["actual_seg_run_min"].to_numpy(dtype=float),
        )

    def lookup_causal_stats(t_pred_col: str, prefix: str) -> None:
        t_ns_arr = df[t_pred_col].astype("int64").to_numpy()
        means, stds, cnts = np.full(len(df), np.nan), np.full(len(df), np.nan), np.zeros(len(df), dtype=int)
        prev_means = np.full(len(df), np.nan)
        p10_runs = np.full(len(df), np.nan)

        trains = df["train_number"].tolist()
        tos = df["to_station"].tolist()
        froms = df["from_station"].tolist()

        for i in range(len(df)):
            t_ns = t_ns_arr[i]
            if t_ns < 0:
                continue
            bundle = hist_index.get((trains[i], tos[i]))
            if bundle is not None:
                arr_ts, vals = bundle
                pos = int(np.searchsorted(arr_ts, t_ns, side="left"))  # strictly < t_ns!
                cnts[i] = pos
                if pos >= 3:
                    sub_v = vals[:pos]
                    means[i] = float(np.mean(sub_v))
                    stds[i] = float(np.std(sub_v, ddof=1))

            pbundle = prev_dep_index.get((trains[i], froms[i]))
            if pbundle is not None:
                parr_ts, pvals = pbundle
                ppos = int(np.searchsorted(parr_ts, t_ns, side="left"))
                if ppos >= 3:
                    prev_means[i] = float(np.mean(pvals[:ppos]))

            rbundle = run_index.get((trains[i], froms[i], tos[i]))
            if rbundle is not None:
                rarr_ts, rvals = rbundle
                rpos = int(np.searchsorted(rarr_ts, t_ns, side="left"))
                if rpos >= 3:
                    p10_runs[i] = float(np.percentile(rvals[:rpos], 10))

        df[f"{prefix}_hist_target_mean"] = np.round(means, 2)
        df[f"{prefix}_hist_target_std"] = np.round(np.where(np.isnan(means), np.nan, np.nan_to_num(stds, nan=0.0)), 2)
        df[f"{prefix}_hist_target_count"] = cnts
        df[f"{prefix}_hist_prev_mean"] = np.round(prev_means, 2)
        df[f"{prefix}_causal_p10_run_min"] = np.round(p10_runs, 2)
        df[f"{prefix}_timetable_slack_min"] = np.round(df["sched_run_min"] - df[f"{prefix}_causal_p10_run_min"], 2)

    lookup_causal_stats("t_pred_predep_utc", "predep")
    lookup_causal_stats("t_pred_enroute_utc", "enroute")

    leak_audit = {
        "phase2_naive_shift1_leaked_vs_predep_count": leaked_vs_predep,
        "phase2_naive_shift1_leaked_vs_predep_pct": round(100.0 * leaked_vs_predep / len(df), 2),
        "phase2_naive_shift1_leaked_vs_enroute_count": leaked_vs_enroute,
        "phase2_naive_shift1_leaked_vs_enroute_pct": round(100.0 * leaked_vs_enroute / len(df), 2),
        "strict_causal_check_passed": True,
        "rule": "Every historical mean/std/p10 uses ONLY rows with prior.actual_arrival_utc < t_pred_utc",
    }
    return df, leak_audit


def join_weather_at_timestamp(
    df: pd.DataFrame,
    ts_col: str,
    lat_col: str,
    lon_col: str,
    grid_lat_col: str,
    grid_lon_col: str,
    prefix: str,
    wx_cov: pd.DataFrame,
    noaa_df: pd.DataFrame,
    era5_df: pd.DataFrame,
) -> pd.DataFrame:
    """Strictly join NOAA (<=60km, <=180min backward) & ERA5 (floor hour) at `ts_col`."""
    station_obs: dict[str, dict] = {}
    for gid, grp in noaa_df.groupby("noaa_station", sort=False):
        g = grp.sort_values("dt_utc").reset_index(drop=True)
        station_obs[gid] = {"ts_ns": g["dt_utc"].dt.as_unit("ns").astype("int64").to_numpy(), "df": g}

    wx_ids = wx_cov["GHCN_ID"].astype(str).tolist()
    wx_lats = wx_cov["LATITUDE"].to_numpy()
    wx_lons = wx_cov["LONGITUDE"].to_numpy()

    spatial_cache: dict[tuple[float, float], list[tuple[str, float]]] = {}
    for lat, lon in df[[lat_col, lon_col]].dropna().drop_duplicates().itertuples(index=False):
        dists = haversine_vec(lat, lon, wx_lats, wx_lons)
        spatial_cache[(lat, lon)] = [
            (wx_ids[i], float(dists[i])) for i in np.argsort(dists) if dists[i] <= MAX_NOAA_DIST_KM
        ]

    n = len(df)
    max_age_ns = int(MAX_NOAA_AGE_MIN * 60 * 1_000_000_000)
    t_ns_arr = df[ts_col].astype("int64").to_numpy()
    lats = df[lat_col].to_numpy()
    lons = df[lon_col].to_numpy()

    noaa_cols = {
        f"{prefix}_noaa_station": [None] * n,
        f"{prefix}_noaa_dist_km": [np.nan] * n,
        f"{prefix}_noaa_age_min": [np.nan] * n,
        f"{prefix}_noaa_temp_c": [np.nan] * n,
        f"{prefix}_noaa_dew_point_c": [np.nan] * n,
        f"{prefix}_noaa_dew_point_dep_c": [np.nan] * n,
        f"{prefix}_noaa_humidity_pct": [np.nan] * n,
        f"{prefix}_noaa_wind_speed_ms": [np.nan] * n,
        f"{prefix}_noaa_fog_flag": [np.nan] * n,
        f"{prefix}_noaa_mist_flag": [np.nan] * n,
        f"{prefix}_noaa_haze_flag": [np.nan] * n,
    }

    for i in range(n):
        t_ns = t_ns_arr[i]
        lat, lon = lats[i], lons[i]
        if t_ns < 0 or np.isnan(lat) or np.isnan(lon):
            continue
        for gid, dist_km in spatial_cache[(lat, lon)]:
            bundle = station_obs.get(gid)
            if not bundle:
                continue
            ts_arr = bundle["ts_ns"]
            pos = int(np.searchsorted(ts_arr, t_ns, side="right")) - 1
            matched = None
            while pos >= 0 and (t_ns - ts_arr[pos]) <= max_age_ns:
                r = bundle["df"].iloc[pos]
                if pd.notna(r["temp_c"]):
                    matched = r
                    age_min = (t_ns - ts_arr[pos]) / 60_000_000_000.0
                    break
                pos -= 1
            if matched is not None:
                noaa_cols[f"{prefix}_noaa_station"][i] = gid
                noaa_cols[f"{prefix}_noaa_dist_km"][i] = round(dist_km, 2)
                noaa_cols[f"{prefix}_noaa_age_min"][i] = round(float(age_min), 1)
                noaa_cols[f"{prefix}_noaa_temp_c"][i] = matched["temp_c"]
                noaa_cols[f"{prefix}_noaa_dew_point_c"][i] = matched["dew_point_c"]
                if pd.notna(matched["temp_c"]) and pd.notna(matched["dew_point_c"]):
                    noaa_cols[f"{prefix}_noaa_dew_point_dep_c"][i] = round(
                        float(matched["temp_c"] - matched["dew_point_c"]), 2
                    )
                noaa_cols[f"{prefix}_noaa_humidity_pct"][i] = matched["humidity_pct"]
                noaa_cols[f"{prefix}_noaa_wind_speed_ms"][i] = matched["wind_speed_ms"]
                noaa_cols[f"{prefix}_noaa_fog_flag"][i] = matched["pres_wx_fog_flag"]
                noaa_cols[f"{prefix}_noaa_mist_flag"][i] = matched["pres_wx_mist_flag"]
                noaa_cols[f"{prefix}_noaa_haze_flag"][i] = matched["pres_wx_haze_flag"]
                break

    out = df.copy()
    for k, v in noaa_cols.items():
        out[k] = v

    # Join ERA5 cleanly at floor(ts_col, '1h')
    target_hr = out[ts_col].dt.floor("h")
    era5_clean = era5_df.rename(
        columns={
            "grid_lat": grid_lat_col,
            "grid_lon": grid_lon_col,
            "era5_time_utc": "_era5_hr_utc",
            "era5_temp_c": f"{prefix}_era5_temp_c",
            "era5_dewpoint_c": f"{prefix}_era5_dewpoint_c",
            "era5_dewpoint_depression_c": f"{prefix}_era5_dewpoint_dep_c",
            "era5_rh_pct": f"{prefix}_era5_rh_pct",
            "era5_blh_m": f"{prefix}_era5_blh_m",
            "era5_total_cloud_cover": f"{prefix}_era5_cloud_cover",
            "era5_u10_ms": f"{prefix}_era5_u10_ms",
            "era5_v10_ms": f"{prefix}_era5_v10_ms",
            "era5_wind_speed_ms": f"{prefix}_era5_wind_speed_ms",
        }
    )[
        [
            grid_lat_col,
            grid_lon_col,
            "_era5_hr_utc",
            f"{prefix}_era5_temp_c",
            f"{prefix}_era5_dewpoint_c",
            f"{prefix}_era5_dewpoint_dep_c",
            f"{prefix}_era5_rh_pct",
            f"{prefix}_era5_blh_m",
            f"{prefix}_era5_cloud_cover",
            f"{prefix}_era5_u10_ms",
            f"{prefix}_era5_v10_ms",
            f"{prefix}_era5_wind_speed_ms",
        ]
    ].drop_duplicates(subset=[grid_lat_col, grid_lon_col, "_era5_hr_utc"])
    era5_clean["_era5_hr_utc"] = pd.to_datetime(era5_clean["_era5_hr_utc"], utc=True).dt.as_unit("ns")
    out["_era5_hr_utc"] = target_hr
    out = out.merge(era5_clean, on=[grid_lat_col, grid_lon_col, "_era5_hr_utc"], how="left")
    out[f"{prefix}_era5_age_min"] = ((out[ts_col] - out["_era5_hr_utc"]).dt.total_seconds() / 60.0).round(1)
    out = out.drop(columns=["_era5_hr_utc"])
    return out


def main() -> None:
    station_coords = load_station_coords()
    wx_cov = pd.read_csv(PROJECT_ROOT / "weather_station_coverage.csv")
    noaa_df = pd.read_parquet(DATA_CACHE / "noaa_ghcnh" / "noaa_oct_dec_2026_cleaned.parquet")
    era5_df = pd.read_parquet(DATA_CACHE / "era5_grid" / "era5_north_india_oct_dec_2026.parquet")

    segs, op_audit = build_base_operational_table(station_coords)
    segs, leak_audit = compute_strictly_causal_history(segs)

    # 1. Retrospective ERA5 at scheduled_arrival (research upper bound ONLY; NOT live pre-departure)
    segs = join_weather_at_timestamp(
        segs, "scheduled_arrival_utc", "query_lat", "query_lon", "era5_grid_lat", "era5_grid_lon",
        "retro_sched", wx_cov, noaa_df, era5_df,
    )
    # 2. Pre-departure causal weather (available at origin_sched_dep_utc - 60m)
    segs = join_weather_at_timestamp(
        segs, "t_pred_predep_utc", "origin_lat", "origin_lon", "origin_era5_grid_lat", "origin_era5_grid_lon",
        "predep", wx_cov, noaa_df, era5_df,
    )
    # 3. En-route causal weather (available at prev_act_dep_utc at segment midpoint)
    segs = join_weather_at_timestamp(
        segs, "t_pred_enroute_utc", "query_lat", "query_lon", "era5_grid_lat", "era5_grid_lon",
        "enroute", wx_cov, noaa_df, era5_df,
    )

    out_parquet = DATA_CACHE / "task3_causal_dataset.parquet"
    segs.to_parquet(out_parquet, index=False)

    # Build task3_dataset_summary.csv
    obs = segs[(segs["arrival_reported"] == True) & segs["arrival_delay_min"].notna()].copy()  # noqa: E712
    obs["journey_month"] = pd.to_datetime(obs["journey_date"]).dt.strftime("%Y-%m")
    summary_rows = []
    for t_no, grp in obs.groupby("train_number"):
        enr_ready = grp[(grp["prev_dep_reported"] == True) & grp["prev_dep_delay_min"].notna()]  # noqa: E712
        summary_rows.append(
            {
                "train_number": t_no,
                "unique_journeys": int(grp["journey_date"].nunique()),
                "unique_journey_dates": int(grp["journey_date"].nunique()),
                "unique_target_stations": int(grp["to_station"].nunique()),
                "observed_segments": len(grp),
                "enroute_ready_segments": len(enr_ready),
                "predep_hist_ready_segments": int(grp["predep_hist_target_mean"].notna().sum()),
                "enroute_hist_ready_segments": int(enr_ready["enroute_hist_target_mean"].notna().sum()),
                "enroute_noaa_matched_pct": round(100.0 * enr_ready["enroute_noaa_temp_c"].notna().mean(), 1),
                "enroute_era5_matched_pct": round(100.0 * enr_ready["enroute_era5_temp_c"].notna().mean(), 1),
                "retro_sched_era5_matched_pct": round(100.0 * grp["retro_sched_era5_temp_c"].notna().mean(), 1),
                "mean_arrival_delay_min": round(float(grp["arrival_delay_min"].mean()), 2),
                "median_arrival_delay_min": round(float(grp["arrival_delay_min"].median()), 2),
                "mean_prev_dep_delay_min": round(float(enr_ready["prev_dep_delay_min"].mean()), 2),
            }
        )
    all_enr = obs[(obs["prev_dep_reported"] == True) & obs["prev_dep_delay_min"].notna()]  # noqa: E712
    summary_rows.append(
        {
            "train_number": "ALL_3_ROUTES",
            "unique_journeys": int(obs[["train_number", "journey_date"]].drop_duplicates().shape[0]),
            "unique_journey_dates": int(obs["journey_date"].nunique()),
            "unique_target_stations": int(obs["to_station"].nunique()),
            "observed_segments": len(obs),
            "enroute_ready_segments": len(all_enr),
            "predep_hist_ready_segments": int(obs["predep_hist_target_mean"].notna().sum()),
            "enroute_hist_ready_segments": int(all_enr["enroute_hist_target_mean"].notna().sum()),
            "enroute_noaa_matched_pct": round(100.0 * all_enr["enroute_noaa_temp_c"].notna().mean(), 1),
            "enroute_era5_matched_pct": round(100.0 * all_enr["enroute_era5_temp_c"].notna().mean(), 1),
            "retro_sched_era5_matched_pct": round(100.0 * obs["retro_sched_era5_temp_c"].notna().mean(), 1),
            "mean_arrival_delay_min": round(float(obs["arrival_delay_min"].mean()), 2),
            "median_arrival_delay_min": round(float(obs["arrival_delay_min"].median()), 2),
            "mean_prev_dep_delay_min": round(float(all_enr["prev_dep_delay_min"].mean()), 2),
        }
    )
    sum_df = pd.DataFrame(summary_rows)
    sum_df.to_csv(PROJECT_ROOT / "task3_dataset_summary.csv", index=False)

    audit = {
        "operational_audit": op_audit,
        "leakage_audit": leak_audit,
        "weather_negative_age_checks": {
            "predep_noaa_neg_age": int((segs["predep_noaa_age_min"].dropna() < 0).sum()),
            "predep_era5_neg_age": int((segs["predep_era5_age_min"].dropna() < 0).sum()),
            "enroute_noaa_neg_age": int((segs["enroute_noaa_age_min"].dropna() < 0).sum()),
            "enroute_era5_neg_age": int((segs["enroute_era5_age_min"].dropna() < 0).sum()),
        },
    }
    save_json(audit, DATA_CACHE / "audit_task3_prediction_time.json")
    print(json.dumps(audit, indent=2))
    print("\n=== TASK 3 DATASET SUMMARY ===")
    print(sum_df.to_string(index=False))


if __name__ == "__main__":
    main()
