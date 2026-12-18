"""Step 8 (Task 2): Audit NOAA GHCNh pres_wx_MW1 codes, QC anomalies, and UTC/IST alignment."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import pandas as pd

from common import DATA_CACHE, PROJECT_ROOT, save_json


def classify_pres_wx_code(val: object) -> tuple[str, bool, bool, bool]:
    """Parse GHCNh present-weather string (e.g. 'FG:45', 'BR:10', 'HZ:05') cleanly."""
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return ("", False, False, False)
    s = str(val).strip().upper()
    if not s or s == "NONE":
        return ("", False, False, False)
    prefix = s.split(":")[0].strip()
    # FG = Fog, FZFG = Freezing fog, MIFG/BCFG/PRFG/VCFG = shallow/patchy/vicinity fog
    is_fog = "FG" in prefix
    is_mist = prefix == "BR" or "BR" in prefix.split()
    is_haze = prefix == "HZ" or "HZ" in prefix.split()
    return (s, is_fog, is_mist, is_haze)


def main() -> None:
    wx_cov = pd.read_csv(PROJECT_ROOT / "weather_station_coverage.csv")
    base_dir = DATA_CACHE / "noaa_ghcnh" / "by_year_2026"

    pres_wx_cols = ["pres_wx_MW1", "pres_wx_MW2", "pres_wx_MW3", "pres_wx_AU1", "pres_wx_AW1"]
    needed_cols = [
        "STATION",
        "Station_name",
        "DATE",
        "temperature",
        "dew_point_temperature",
        "relative_humidity",
        "wind_speed",
        "visibility",
        "visibility_Quality_Code",
        "temperature_Source_Code",
        "visibility_Source_Code",
        *pres_wx_cols,
    ]

    mw1_counter_all: Counter[str] = Counter()
    mw1_counter_oct_dec: Counter[str] = Counter()
    other_wx_non_null: Counter[str] = Counter()

    qc_totals = {
        "total_rows_44_stations": 0,
        "oct_dec_rows_44_stations": 0,
        "dup_station_timestamp_rows": 0,
        "temp_out_of_range": 0,
        "dew_point_out_of_range": 0,
        "dew_point_gt_temp_by_0_5c": 0,
        "rh_out_of_range": 0,
        "wind_speed_out_of_range": 0,
        "visibility_out_of_range": 0,
    }

    station_rows = []
    cleaned_frames = []

    for meta in wx_cov.itertuples(index=False):
        gid = str(meta.GHCN_ID)
        p = base_dir / f"GHCNh_{gid}_2026.parquet"
        if not p.exists():
            continue

        df = pd.read_parquet(p, columns=needed_cols)
        df["dt_utc"] = pd.to_datetime(df["DATE"], errors="coerce", utc=True)
        df["dt_ist"] = df["dt_utc"].dt.tz_convert("Asia/Kolkata")
        oct_dec_mask = (df["dt_utc"] >= "2026-10-08T00:00:00Z") & (df["dt_utc"] <= "2026-12-16T23:59:59Z")

        qc_totals["total_rows_44_stations"] += len(df)
        qc_totals["oct_dec_rows_44_stations"] += int(oct_dec_mask.sum())
        qc_totals["dup_station_timestamp_rows"] += int(df.duplicated(subset=["dt_utc"]).sum())

        # Present-weather inspection across columns
        for col in pres_wx_cols:
            other_wx_non_null[col] += int(df.loc[oct_dec_mask, col].notna().sum())

        for val in df["pres_wx_MW1"].dropna().astype(str):
            mw1_counter_all[val.strip()] += 1
        for val in df.loc[oct_dec_mask, "pres_wx_MW1"].dropna().astype(str):
            mw1_counter_oct_dec[val.strip()] += 1

        # Parse numeric fields and enforce physical QC limits
        temp_raw = pd.to_numeric(df["temperature"], errors="coerce")
        td_raw = pd.to_numeric(df["dew_point_temperature"], errors="coerce")
        rh_raw = pd.to_numeric(df["relative_humidity"], errors="coerce")
        ws_raw = pd.to_numeric(df["wind_speed"], errors="coerce")
        vis_raw = pd.to_numeric(df["visibility"], errors="coerce")

        bad_temp = temp_raw.notna() & (~temp_raw.between(-10.0, 55.0))
        bad_td = td_raw.notna() & (~td_raw.between(-20.0, 45.0))
        bad_td_gt_t = temp_raw.notna() & td_raw.notna() & (td_raw > temp_raw + 0.5)
        bad_rh = rh_raw.notna() & (~rh_raw.between(0.0, 100.0))
        bad_ws = ws_raw.notna() & (~ws_raw.between(0.0, 60.0))
        bad_vis = vis_raw.notna() & (~vis_raw.between(0.0, 100.0))

        qc_totals["temp_out_of_range"] += int(bad_temp.sum())
        qc_totals["dew_point_out_of_range"] += int(bad_td.sum())
        qc_totals["dew_point_gt_temp_by_0_5c"] += int(bad_td_gt_t.sum())
        qc_totals["rh_out_of_range"] += int(bad_rh.sum())
        qc_totals["wind_speed_out_of_range"] += int(bad_ws.sum())
        qc_totals["visibility_out_of_range"] += int(bad_vis.sum())

        df["temp_c"] = temp_raw.where(temp_raw.between(-10.0, 55.0))
        df["dew_point_c"] = td_raw.where(td_raw.between(-20.0, 45.0) & (~bad_td_gt_t))
        df["humidity_pct"] = rh_raw.where(rh_raw.between(0.0, 100.0))
        df["wind_speed_ms"] = ws_raw.where(ws_raw.between(0.0, 60.0))
        df["visibility_km"] = vis_raw.where(vis_raw.between(0.0, 100.0))

        # Keep direct numeric visibility separate from pres_wx fog/mist/haze codes!
        parsed_mw1 = df["pres_wx_MW1"].map(classify_pres_wx_code)
        df["pres_wx_mw1_code"] = [x[0] for x in parsed_mw1]
        df["pres_wx_fog_flag"] = [int(x[1]) for x in parsed_mw1]
        df["pres_wx_mist_flag"] = [int(x[2]) for x in parsed_mw1]
        df["pres_wx_haze_flag"] = [int(x[3]) for x in parsed_mw1]
        df["pres_wx_reported"] = df["pres_wx_mw1_code"] != ""

        # Check AU1/AW1 fallback only if MW1 empty (separate audit flag)
        sub_od = df[oct_dec_mask]
        n_od = len(sub_od)
        station_type = "airport_icao" if pd.notna(meta.ICAO) and str(meta.ICAO).strip() != "" else "synop_wmo"
        station_rows.append(
            {
                "ghcn_id": gid,
                "name": meta.NAME,
                "station_type": station_type,
                "icao": meta.ICAO if pd.notna(meta.ICAO) else "",
                "min_dist_km": meta.min_dist_to_top3_routes_km,
                "obs_oct_dec": n_od,
                "median_cadence_min": meta.median_cadence_min,
                "temp_qc_pct": round(100.0 * sub_od["temp_c"].notna().mean(), 1) if n_od else 0.0,
                "humidity_qc_pct": round(100.0 * sub_od["humidity_pct"].notna().mean(), 1) if n_od else 0.0,
                "dew_point_qc_pct": round(100.0 * sub_od["dew_point_c"].notna().mean(), 1) if n_od else 0.0,
                "wind_qc_pct": round(100.0 * sub_od["wind_speed_ms"].notna().mean(), 1) if n_od else 0.0,
                "visibility_km_pct": round(100.0 * sub_od["visibility_km"].notna().mean(), 1) if n_od else 0.0,
                "pres_wx_mw1_pct": round(100.0 * sub_od["pres_wx_reported"].mean(), 1) if n_od else 0.0,
                "fog_events_oct_dec": int(sub_od["pres_wx_fog_flag"].sum()),
                "mist_events_oct_dec": int(sub_od["pres_wx_mist_flag"].sum()),
                "haze_events_oct_dec": int(sub_od["pres_wx_haze_flag"].sum()),
            }
        )

        keep_df = df.loc[
            oct_dec_mask & df["dt_utc"].notna(),
            [
                "dt_utc",
                "dt_ist",
                "temp_c",
                "dew_point_c",
                "humidity_pct",
                "wind_speed_ms",
                "visibility_km",
                "pres_wx_mw1_code",
                "pres_wx_reported",
                "pres_wx_fog_flag",
                "pres_wx_mist_flag",
                "pres_wx_haze_flag",
            ],
        ].copy()
        keep_df["noaa_station"] = gid
        keep_df["noaa_station_type"] = station_type
        keep_df = keep_df.sort_values("dt_utc").drop_duplicates(subset=["dt_utc"], keep="last")
        cleaned_frames.append(keep_df)

    cleaned_all = pd.concat(cleaned_frames, ignore_index=True)
    cleaned_path = DATA_CACHE / "noaa_ghcnh" / "noaa_oct_dec_2026_cleaned.parquet"
    cleaned_all.to_parquet(cleaned_path, index=False)

    st_df = pd.DataFrame(station_rows).sort_values(["obs_oct_dec", "pres_wx_mw1_pct"], ascending=[False, False])
    st_df.to_csv(DATA_CACHE / "noaa_ghcnh" / "noaa_pres_wx_station_summary.csv", index=False)

    audit = {
        "qc_totals": qc_totals,
        "pres_wx_columns_non_null_oct_dec": dict(other_wx_non_null),
        "top_20_pres_wx_MW1_codes_2026": mw1_counter_all.most_common(20),
        "top_20_pres_wx_MW1_codes_oct_dec_2026": mw1_counter_oct_dec.most_common(20),
        "cleaned_oct_dec_rows": len(cleaned_all),
        "stations_with_pres_wx_oct_dec": int((st_df["pres_wx_mw1_pct"] > 0).sum()),
        "stations_with_fog_events_oct_dec": int((st_df["fog_events_oct_dec"] > 0).sum()),
    }
    save_json(audit, DATA_CACHE / "audit_noaa_pres_wx.json")
    print(json.dumps(audit, indent=2))
    print("\nTop 15 stations by Oct-Dec observations & pres_wx_MW1 availability:")
    print(
        st_df.head(15)[
            [
                "ghcn_id",
                "name",
                "station_type",
                "obs_oct_dec",
                "temp_qc_pct",
                "visibility_km_pct",
                "pres_wx_mw1_pct",
                "fog_events_oct_dec",
                "mist_events_oct_dec",
                "haze_events_oct_dec",
            ]
        ].to_string(index=False)
    )


if __name__ == "__main__":
    main()
