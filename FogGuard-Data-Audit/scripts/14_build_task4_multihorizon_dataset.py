"""Step 14 (Task 4 Parts B, C, D): Build leak-free multi-horizon (H1/H3/H6/H12) dataset with origin fix."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd

from common import DATA_CACHE, PROJECT_ROOT, clean_station_code, haversine_km, haversine_vec, save_json

TARGET_TRAINS = ["15274", "13010", "13020"]
STATION_ALIASES = {"AYC": "FD", "DDU": "MGS"}
HORIZONS = [1, 3, 6, 12]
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


def build_multihorizon_rows(station_coords: dict[str, tuple[float, float]]) -> tuple[pd.DataFrame, dict]:
    """Generate H1, H3, H6, H12 prediction rows anchored at current station's actual departure."""
    ntes = pd.read_parquet(DATA_CACHE / "hf_delays" / "ntes_up_bihar_candidates.parquet")
    sub = ntes[(ntes["train_number_clean"].isin(TARGET_TRAINS)) & (ntes["status"] == "completed")].copy()
    sub["station_clean"] = sub["station_code"].map(clean_station_code)
    sub = sub.sort_values(["train_number_clean", "start_date", "seq"]).reset_index(drop=True)

    for col in ["scheduled_arrival", "actual_arrival", "scheduled_departure", "actual_departure"]:
        sub[f"{col}_utc"] = pd.to_datetime(sub[col], errors="coerce", utc=True).dt.as_unit("ns")

    rows = []
    exclusion_stats = {f"H{h}": {"total_pairs": 0, "excluded_missing_curr_dep": 0, "excluded_unreported_target_arr": 0, "excluded_outside_overlap": 0, "kept_supervised": 0} for h in HORIZONS}

    for (train_no, start_dt), grp in sub.groupby(["train_number_clean", "start_date"], sort=False):
        g = grp.sort_values("seq").reset_index(drop=True)
        n = len(g)
        if n < 2:
            continue
        jd = str(start_dt)
        origin_sched_dep = g.loc[0, "scheduled_departure_utc"]
        origin_dep_delay = g.loc[0, "departure_delay_min"]
        origin_dep_rep = bool(g.loc[0, "departure_reported"] == True)  # noqa: E712
        max_seq = int(g["seq"].max())

        # Pre-compute cumulative scheduled dwell & segment haversine along this run
        cum_dwell = np.zeros(n, dtype=float)
        cum_haversine = np.zeros(n, dtype=float)
        for k in range(1, n):
            # dwell at stop k (only meaningful if k < n-1)
            d_k = 0.0
            if pd.notna(g.loc[k, "scheduled_departure_utc"]) and pd.notna(g.loc[k, "scheduled_arrival_utc"]):
                d_k = max(0.0, (g.loc[k, "scheduled_departure_utc"] - g.loc[k, "scheduled_arrival_utc"]).total_seconds() / 60.0)
            cum_dwell[k] = cum_dwell[k - 1] + d_k

            c1 = station_coords.get(g.loc[k - 1, "station_clean"])
            c2 = station_coords.get(g.loc[k, "station_clean"])
            dist_seg = haversine_km(c1[0], c1[1], c2[0], c2[1]) if (c1 and c2) else 0.0
            cum_haversine[k] = cum_haversine[k - 1] + dist_seg

        for h in HORIZONS:
            st_key = f"H{h}"
            for i in range(0, n - h):
                j = i + h
                exclusion_stats[st_key]["total_pairs"] += 1

                # Target outside weather overlap window (scheduled_arrival_utc > 2026-12-12T23:59:59Z)
                tgt_sched_arr = g.loc[j, "scheduled_arrival_utc"]
                if pd.isna(tgt_sched_arr) or tgt_sched_arr > pd.Timestamp("2026-12-12T23:59:59Z"):
                    exclusion_stats[st_key]["excluded_outside_overlap"] += 1
                    continue

                # Must have reported actual departure at current station i (prediction issue time)
                curr_dep_rep = bool(g.loc[i, "departure_reported"] == True)  # noqa: E712
                curr_act_dep = g.loc[i, "actual_departure_utc"]
                curr_dep_delay = g.loc[i, "departure_delay_min"]
                if not curr_dep_rep or pd.isna(curr_act_dep) or pd.isna(curr_dep_delay):
                    exclusion_stats[st_key]["excluded_missing_curr_dep"] += 1
                    continue

                # Target arrival must be reported for supervised evaluation
                tgt_arr_rep = bool(g.loc[j, "arrival_reported"] == True)  # noqa: E712
                tgt_act_arr = g.loc[j, "actual_arrival_utc"]
                tgt_arr_delay = g.loc[j, "arrival_delay_min"]
                if not tgt_arr_rep or pd.isna(tgt_act_arr) or pd.isna(tgt_arr_delay):
                    exclusion_stats[st_key]["excluded_unreported_target_arr"] += 1
                    continue

                exclusion_stats[st_key]["kept_supervised"] += 1

                # Origin segment naturally has NaN arrival delay; preserve missingness cleanly!
                is_origin = int(i == 0)
                curr_arr_rep = bool(g.loc[i, "arrival_reported"] == True)  # noqa: E712
                curr_arr_delay = float(g.loc[i, "arrival_delay_min"]) if (not is_origin and curr_arr_rep and pd.notna(g.loc[i, "arrival_delay_min"])) else np.nan

                curr_sched_dep = g.loc[i, "scheduled_departure_utc"]
                curr_sched_arr = g.loc[i, "scheduled_arrival_utc"]
                curr_dwell = (
                    max(0.0, (curr_sched_dep - curr_sched_arr).total_seconds() / 60.0)
                    if (not is_origin and pd.notna(curr_sched_dep) and pd.notna(curr_sched_arr))
                    else 0.0
                )

                future_sched_run_min = (tgt_sched_arr - curr_sched_dep).total_seconds() / 60.0
                # Sum of scheduled dwells at strictly intermediate stops i+1 .. j-1
                future_inter_dwell = float(cum_dwell[j - 1] - cum_dwell[i]) if j - 1 > i else 0.0
                actual_horizon_run_min = (tgt_act_arr - curr_act_dep).total_seconds() / 60.0

                ci = station_coords.get(g.loc[i, "station_clean"])
                cj = station_coords.get(g.loc[j, "station_clean"])
                # Corridor midpoint between current stop i and target stop j (fallback to valid endpoint)
                if ci and cj:
                    mid_lat, mid_lon = 0.5 * (ci[0] + cj[0]), 0.5 * (ci[1] + cj[1])
                elif cj:
                    mid_lat, mid_lon = cj[0], cj[1]
                elif ci:
                    mid_lat, mid_lon = ci[0], ci[1]
                else:
                    mid_lat, mid_lon = np.nan, np.nan

                rows.append(
                    {
                        "horizon": st_key,
                        "horizon_stops": h,
                        "train_number": train_no,
                        "journey_date": jd,
                        "curr_station": g.loc[i, "station_clean"],
                        "target_station": g.loc[j, "station_clean"],
                        "curr_seq": int(g.loc[i, "seq"]),
                        "target_seq": int(g.loc[j, "seq"]),
                        "total_stops_in_run": n,
                        "is_origin_segment": is_origin,
                        "t_pred_utc": curr_act_dep,
                        "curr_sched_dep_utc": curr_sched_dep,
                        "target_sched_arr_utc": tgt_sched_arr,
                        "target_actual_arr_utc": tgt_act_arr,
                        "curr_dep_delay_min": float(curr_dep_delay),
                        "curr_arr_delay_min": curr_arr_delay,
                        "origin_dep_delay_min": float(origin_dep_delay) if (origin_dep_rep and pd.notna(origin_dep_delay)) else np.nan,
                        "target_arr_delay_min": float(tgt_arr_delay),
                        "future_sched_run_min": round(float(future_sched_run_min), 1),
                        "future_inter_dwell_min": round(float(future_inter_dwell), 1),
                        "curr_dwell_min": round(float(curr_dwell), 1),
                        "elapsed_sched_hours": round(float((tgt_sched_arr - origin_sched_dep).total_seconds() / 3600.0), 2),
                        "route_progress_curr_pct": round(float(i / max(1, max_seq - 1)), 4),
                        "route_progress_target_pct": round(float(j / max(1, max_seq - 1)), 4),
                        "horizon_route_km": round(float(cum_haversine[j] - cum_haversine[i]), 2),
                        "actual_horizon_run_min": float(actual_horizon_run_min),
                        "query_lat": mid_lat,
                        "query_lon": mid_lon,
                        "target_lat": cj[0] if cj else np.nan,
                        "target_lon": cj[1] if cj else np.nan,
                    }
                )

    df = pd.DataFrame(rows)
    df["era5_grid_lat"] = (df["query_lat"] * 4.0).round() / 4.0
    df["era5_grid_lon"] = (df["query_lon"] * 4.0).round() / 4.0
    return df, exclusion_stats


def add_strictly_causal_horizon_history(df: pd.DataFrame) -> pd.DataFrame:
    """Compute strictly causal historical target, delta, and p10 running-time stats (prior.actual_arrival < t_pred)."""
    out = df.copy()
    out["delay_delta_min"] = out["target_arr_delay_min"] - out["curr_dep_delay_min"]

    # Index 1: target station arrival delay history per (train, target_station)
    tgt_index: dict[tuple[str, str], tuple[np.ndarray, np.ndarray]] = {}
    for key, grp in out[out["horizon"] == "H1"].groupby(["train_number", "target_station"], sort=False):
        g = grp.sort_values("target_actual_arr_utc")
        tgt_index[key] = (
            g["target_actual_arr_utc"].astype("int64").to_numpy(),
            g["target_arr_delay_min"].to_numpy(dtype=float),
        )
    # Include stops reached only via multi-horizon if any
    for key, grp in out.groupby(["train_number", "target_station"], sort=False):
        if key not in tgt_index:
            g = grp.drop_duplicates(subset=["journey_date"]).sort_values("target_actual_arr_utc")
            tgt_index[key] = (
                g["target_actual_arr_utc"].astype("int64").to_numpy(),
                g["target_arr_delay_min"].to_numpy(dtype=float),
            )

    # Index 2: horizon-specific segment delay change (target_arr_delay - curr_dep_delay) & run time
    # Keyed by (horizon, train_number, curr_station, target_station) sorted by prior target_actual_arr_utc
    delta_index: dict[tuple[str, str, str, str], tuple[np.ndarray, np.ndarray, np.ndarray]] = {}
    for key, grp in out.groupby(["horizon", "train_number", "curr_station", "target_station"], sort=False):
        g = grp.sort_values("target_actual_arr_utc")
        delta_index[key] = (
            g["target_actual_arr_utc"].astype("int64").to_numpy(),
            g["delay_delta_min"].to_numpy(dtype=float),
            g["actual_horizon_run_min"].to_numpy(dtype=float),
        )

    n = len(out)
    hist_tgt_mean = np.full(n, np.nan)
    hist_tgt_std = np.full(n, np.nan)
    hist_delta_med = np.full(n, np.nan)
    hist_delta_mean = np.full(n, np.nan)
    hist_delta_cnt = np.zeros(n, dtype=int)
    causal_p10_run = np.full(n, np.nan)

    t_ns_arr = out["t_pred_utc"].astype("int64").to_numpy()
    horizons = out["horizon"].tolist()
    trains = out["train_number"].tolist()
    currs = out["curr_station"].tolist()
    tgts = out["target_station"].tolist()

    for i in range(n):
        t_ns = t_ns_arr[i]
        tb = tgt_index.get((trains[i], tgts[i]))
        if tb is not None:
            ts_arr, vals = tb
            pos = int(np.searchsorted(ts_arr, t_ns, side="left"))  # strictly prior.actual_arr < t_pred
            if pos >= 3:
                hist_tgt_mean[i] = float(np.mean(vals[:pos]))
                hist_tgt_std[i] = float(np.std(vals[:pos], ddof=1))

        db = delta_index.get((horizons[i], trains[i], currs[i], tgts[i]))
        if db is not None:
            dts, dvals, rvals = db
            dpos = int(np.searchsorted(dts, t_ns, side="left"))
            hist_delta_cnt[i] = dpos
            if dpos >= 3:
                hist_delta_med[i] = float(np.median(dvals[:dpos]))
                hist_delta_mean[i] = float(np.mean(dvals[:dpos]))
                valid_r = rvals[:dpos]
                valid_r = valid_r[(valid_r >= 1.0) & (valid_r <= 2400.0)]
                if len(valid_r) >= 3:
                    causal_p10_run[i] = float(np.percentile(valid_r, 10))

    out["hist_target_arr_mean"] = np.round(hist_tgt_mean, 2)
    out["hist_target_arr_std"] = np.round(hist_tgt_std, 2)
    out["hist_horizon_delta_median"] = np.round(hist_delta_med, 2)
    out["hist_horizon_delta_mean"] = np.round(hist_delta_mean, 2)
    out["hist_horizon_delta_count"] = hist_delta_cnt
    out["causal_horizon_p10_run_min"] = np.round(causal_p10_run, 2)
    out["horizon_timetable_slack_min"] = np.round(out["future_sched_run_min"] - out["causal_horizon_p10_run_min"], 2)
    return out


def join_causal_weather_and_check_forecasts(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Attach retrospective ERA5 & causal NOAA <= t_pred_utc, and inspect archived forecast overlap."""
    wx_cov = pd.read_csv(PROJECT_ROOT / "weather_station_coverage.csv")
    noaa_df = pd.read_parquet(DATA_CACHE / "noaa_ghcnh" / "noaa_oct_dec_2026_cleaned.parquet")
    era5_df = pd.read_parquet(DATA_CACHE / "era5_grid" / "era5_north_india_oct_dec_2026.parquet")

    # Index NOAA observations by station
    station_obs: dict[str, dict] = {}
    for gid, grp in noaa_df.groupby("noaa_station", sort=False):
        g = grp.sort_values("dt_utc").reset_index(drop=True)
        station_obs[gid] = {"ts_ns": g["dt_utc"].dt.as_unit("ns").astype("int64").to_numpy(), "df": g}

    wx_ids = wx_cov["GHCN_ID"].astype(str).tolist()
    wx_lats = wx_cov["LATITUDE"].to_numpy()
    wx_lons = wx_cov["LONGITUDE"].to_numpy()

    spatial_cache: dict[tuple[float, float], list[tuple[str, float]]] = {}
    for lat, lon in df[["query_lat", "query_lon"]].dropna().drop_duplicates().itertuples(index=False):
        dists = haversine_vec(lat, lon, wx_lats, wx_lons)
        spatial_cache[(lat, lon)] = [(wx_ids[i], float(dists[i])) for i in np.argsort(dists) if dists[i] <= MAX_NOAA_DIST_KM]

    n = len(df)
    max_age_ns = int(MAX_NOAA_AGE_MIN * 60 * 1_000_000_000)
    t_ns_arr = df["t_pred_utc"].astype("int64").to_numpy()
    lats = df["query_lat"].to_numpy()
    lons = df["query_lon"].to_numpy()

    noaa_cols = {
        "noaa_station": [None] * n,
        "noaa_dist_km": [np.nan] * n,
        "noaa_age_min": [np.nan] * n,
        "noaa_temp_c": [np.nan] * n,
        "noaa_dew_point_c": [np.nan] * n,
        "noaa_dew_point_dep_c": [np.nan] * n,
        "noaa_humidity_pct": [np.nan] * n,
        "noaa_wind_speed_ms": [np.nan] * n,
        "noaa_fog_flag": [np.nan] * n,
        "noaa_mist_flag": [np.nan] * n,
        "noaa_fog_or_mist_flag": [np.nan] * n,
        "noaa_haze_flag": [np.nan] * n,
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
                noaa_cols["noaa_station"][i] = gid
                noaa_cols["noaa_dist_km"][i] = round(dist_km, 2)
                noaa_cols["noaa_age_min"][i] = round(float(age_min), 1)
                noaa_cols["noaa_temp_c"][i] = matched["temp_c"]
                noaa_cols["noaa_dew_point_c"][i] = matched["dew_point_c"]
                if pd.notna(matched["temp_c"]) and pd.notna(matched["dew_point_c"]):
                    noaa_cols["noaa_dew_point_dep_c"][i] = round(float(matched["temp_c"] - matched["dew_point_c"]), 2)
                noaa_cols["noaa_humidity_pct"][i] = matched["humidity_pct"]
                noaa_cols["noaa_wind_speed_ms"][i] = matched["wind_speed_ms"]
                fg = int(matched["pres_wx_fog_flag"])
                br = int(matched["pres_wx_mist_flag"])
                noaa_cols["noaa_fog_flag"][i] = fg
                noaa_cols["noaa_mist_flag"][i] = br
                noaa_cols["noaa_fog_or_mist_flag"][i] = int(fg == 1 or br == 1)
                noaa_cols["noaa_haze_flag"][i] = matched["pres_wx_haze_flag"]
                break

    out = df.copy()
    for k, v in noaa_cols.items():
        out[k] = v

    # Retrospective ERA5 at floor(t_pred_utc, '1h') (research comparison only!)
    era5_clean = era5_df.rename(
        columns={
            "grid_lat": "era5_grid_lat",
            "grid_lon": "era5_grid_lon",
            "era5_time_utc": "_era5_hr_utc",
            "era5_temp_c": "retro_era5_temp_c",
            "era5_dewpoint_c": "retro_era5_dewpoint_c",
            "era5_dewpoint_depression_c": "retro_era5_dewpoint_dep_c",
            "era5_rh_pct": "retro_era5_rh_pct",
            "era5_blh_m": "retro_era5_blh_m",
            "era5_total_cloud_cover": "retro_era5_cloud_cover",
            "era5_u10_ms": "retro_era5_u10_ms",
            "era5_v10_ms": "retro_era5_v10_ms",
            "era5_wind_speed_ms": "retro_era5_wind_speed_ms",
        }
    )[
        [
            "era5_grid_lat",
            "era5_grid_lon",
            "_era5_hr_utc",
            "retro_era5_temp_c",
            "retro_era5_dewpoint_c",
            "retro_era5_dewpoint_dep_c",
            "retro_era5_rh_pct",
            "retro_era5_blh_m",
            "retro_era5_cloud_cover",
            "retro_era5_u10_ms",
            "retro_era5_v10_ms",
            "retro_era5_wind_speed_ms",
        ]
    ].drop_duplicates(subset=["era5_grid_lat", "era5_grid_lon", "_era5_hr_utc"])
    era5_clean["_era5_hr_utc"] = pd.to_datetime(era5_clean["_era5_hr_utc"], utc=True).dt.as_unit("ns")
    out["_era5_hr_utc"] = out["t_pred_utc"].dt.floor("h")
    out = out.merge(era5_clean, on=["era5_grid_lat", "era5_grid_lon", "_era5_hr_utc"], how="left")
    out = out.drop(columns=["_era5_hr_utc"])

    # Check archived forecast snapshots overlap with historical NTES rows
    snap_dir = DATA_CACHE / "forecast_snapshots"
    snap_files = sorted(snap_dir.glob("forecast_snapshot_*.parquet")) if snap_dir.exists() else []
    fc_min_issue, fc_max_valid, fc_matched = None, None, 0
    if snap_files:
        fc_all = pd.concat([pd.read_parquet(p) for p in snap_files], ignore_index=True)
        fc_issue = pd.to_datetime(fc_all["forecast_issue_time_utc"], utc=True)
        fc_valid = pd.to_datetime(fc_all["forecast_valid_time_utc"], utc=True)
        fc_min_issue = str(fc_issue.min())
        fc_max_valid = str(fc_valid.max())
        # Genuine match requires forecast_issue_time_utc <= t_pred_utc AND lead_hours > 0
        min_fc_issue = fc_issue.min()
        fc_matched = int((out["t_pred_utc"] >= min_fc_issue).sum())

    weather_audit = {
        "forecast_snapshot_files_found": len(snap_files),
        "forecast_archive_earliest_issue_utc": fc_min_issue,
        "forecast_archive_latest_valid_utc": fc_max_valid,
        "ntes_latest_pred_utc": str(out["t_pred_utc"].max()),
        "genuine_archived_forecast_matched_rows": fc_matched,
        "noaa_negative_age_count": int((out["noaa_age_min"].dropna() < 0).sum()),
    }
    return out, weather_audit


def main() -> None:
    station_coords = load_station_coords()
    df, exclusion_stats = build_multihorizon_rows(station_coords)
    df = add_strictly_causal_horizon_history(df)
    df, weather_audit = join_causal_weather_and_check_forecasts(df)

    out_path = DATA_CACHE / "task4_multihorizon_dataset.parquet"
    df.to_parquet(out_path, index=False)

    summary = {
        "total_supervised_rows_all_horizons": len(df),
        "rows_by_horizon": df["horizon"].value_counts().to_dict(),
        "origin_segments_retained_by_horizon": df.groupby("horizon")["is_origin_segment"].sum().to_dict(),
        "exclusion_stats": exclusion_stats,
        "weather_audit": weather_audit,
    }
    save_json(summary, DATA_CACHE / "audit_task4_multihorizon.json")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
