"""Step 3 (Tasks C & I): Audit both Hugging Face delay configurations and output route_coverage.csv."""

from __future__ import annotations

import io
import json
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed

import pandas as pd
import pyarrow.parquet as pq
import requests

from common import DATA_CACHE, PROJECT_ROOT, clean_train_number, save_json

HF_RAW_BASE = "https://huggingface.co/datasets/pjay-in/indian-railways-delays/resolve/main"
NEEDED_COLS = [
    "train_number",
    "train_name",
    "category",
    "start_date",
    "status",
    "seq",
    "station_code",
    "scheduled_arrival",
    "scheduled_departure",
    "actual_arrival",
    "actual_departure",
    "arrival_reported",
    "departure_reported",
    "arrival_delay_min",
    "departure_delay_min",
    "run_quality",
]


def fetch_and_filter_partition(
    rel_path: str, candidate_trains: set[str], session: requests.Session
) -> tuple[str, dict, pd.DataFrame]:
    """Stream one Parquet partition over HTTP, collect global stats, and filter to candidates."""
    url = f"{HF_RAW_BASE}/{rel_path}"
    resp = session.get(url, timeout=60)
    resp.raise_for_status()
    table = pq.read_table(io.BytesIO(resp.content), columns=NEEDED_COLS)
    df = table.to_pandas()
    df["train_number_clean"] = df["train_number"].astype(str).str.strip()

    # Global stats for this partition
    run_ids = df[["train_number_clean", "start_date"]].drop_duplicates()
    status_counts = df.drop_duplicates(["train_number_clean", "start_date"])["status"].value_counts(dropna=False).to_dict()
    arr_rep_counts = df["arrival_reported"].value_counts(dropna=False).to_dict()

    stats = {
        "file": rel_path,
        "rows": len(df),
        "runs": len(run_ids),
        "status_run_counts": {str(k): int(v) for k, v in status_counts.items()},
        "arrival_reported_counts": {str(k): int(v) for k, v in arr_rep_counts.items()},
        "departure_reported_true": int((df["departure_reported"] == True).sum()),  # noqa: E712
        "run_quality_nulls": int(df["run_quality"].isna().sum()),
        "arrival_delay_nulls": int(df["arrival_delay_min"].isna().sum()),
    }

    filtered = df[df["train_number_clean"].isin(candidate_trains)].copy()
    filtered["source_file"] = rel_path
    return rel_path, stats, filtered


def stream_partitions(
    rel_paths: list[str], candidate_trains: set[str], label: str, max_workers: int = 6
) -> tuple[dict, pd.DataFrame]:
    """Stream a list of Parquet partitions concurrently and aggregate stats + filtered rows."""
    session = requests.Session()
    all_stats = []
    frames = []

    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futures = {
            pool.submit(fetch_and_filter_partition, rel_path, candidate_trains, session): rel_path
            for rel_path in rel_paths
        }
        for idx, fut in enumerate(as_completed(futures), 1):
            rel_path, stats, filtered = fut.result()
            all_stats.append(stats)
            if not filtered.empty:
                frames.append(filtered)
            if idx % 20 == 0 or idx == len(rel_paths):
                print(f"[{label}] Processed {idx}/{len(rel_paths)} partitions...")

    combined = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=NEEDED_COLS + ["train_number_clean", "source_file"])

    total_rows = sum(s["rows"] for s in all_stats)
    total_runs = sum(s["runs"] for s in all_stats)
    status_agg: Counter[str] = Counter()
    arr_rep_agg: Counter[str] = Counter()
    for s in all_stats:
        for k, v in s["status_run_counts"].items():
            status_agg[k] += v
        for k, v in s["arrival_reported_counts"].items():
            arr_rep_agg[k] += v

    summary = {
        "config_label": label,
        "partitions_inspected": len(all_stats),
        "total_rows": total_rows,
        "total_runs_across_partitions": total_runs,
        "run_status_counts": dict(status_agg),
        "arrival_reported_counts": dict(arr_rep_agg),
        "departure_reported_true": sum(s["departure_reported_true"] for s in all_stats),
        "run_quality_nulls": sum(s["run_quality_nulls"] for s in all_stats),
        "arrival_delay_nulls": sum(s["arrival_delay_nulls"] for s in all_stats),
        "candidate_filtered_rows": len(combined),
    }
    return summary, combined


def summarize_candidate_coverage(
    cand_df: pd.DataFrame, ntes_df: pd.DataFrame, kaggle_df: pd.DataFrame
) -> pd.DataFrame:
    """Compute per-train route coverage across NTES (primary) and Kaggle (secondary)."""
    import json

    with open(DATA_CACHE / "indian_railway_data" / "stations.json", "r", encoding="utf-8") as f:
        stations_raw = json.load(f)
    st_coords = {}
    for s in stations_raw:
        c = str(s.get("code") or "").strip().upper()
        coords = s.get("coordinates") or {}
        lat, lon = coords.get("latitude"), coords.get("longitude")
        if c and lat is not None and lon is not None and not (lat == 0.0 and lon == 0.0):
            st_coords[c] = (float(lat), float(lon))

    ntes = ntes_df.copy()
    ntes["start_dt"] = pd.to_datetime(ntes["start_date"], errors="coerce")
    ntes["is_winter"] = ntes["start_dt"].dt.month.isin([11, 12, 1, 2])
    ntes["has_observed_arr"] = (ntes["arrival_reported"] == True) & ntes["arrival_delay_min"].notna()  # noqa: E712
    ntes["has_any_arr_delay"] = ntes["arrival_delay_min"].notna()
    ntes["station_clean"] = ntes["station_code"].astype(str).str.strip().str.upper()

    # Compute distinct NTES stops in core UP (25.0-30.0N, 77.2-84.2E) & Bihar (24.5-27.5N, 83.8-88.0E)
    train_geo = {}
    for t_no, grp in ntes.groupby("train_number_clean", sort=False):
        codes = grp["station_clean"].unique()
        up_core = sum(
            1 for c in codes if c in st_coords and 25.0 <= st_coords[c][0] <= 30.0 and 77.2 <= st_coords[c][1] <= 84.2
        )
        br_core = sum(
            1 for c in codes if c in st_coords and 24.5 <= st_coords[c][0] <= 27.5 and 83.8 <= st_coords[c][1] <= 88.0
        )
        obs = grp.loc[grp["has_observed_arr"], "arrival_delay_min"]
        train_geo[t_no] = {
            "ntes_unique_stops": len(codes),
            "up_core_stops": up_core,
            "bihar_core_stops": br_core,
            "ntes_mean_obs_arr_delay_min": round(float(obs.mean()), 1) if len(obs) else None,
            "ntes_p90_obs_arr_delay_min": round(float(obs.quantile(0.9)), 1) if len(obs) else None,
        }
    geo_df = pd.DataFrame.from_dict(train_geo, orient="index").reset_index().rename(columns={"index": "train_number"})

    # Run-level table in NTES
    ntes_runs = (
        ntes.groupby(["train_number_clean", "start_date"], as_index=False)
        .agg(
            status=("status", "first"),
            run_quality=("run_quality", "first"),
            is_winter=("is_winter", "first"),
            total_stops=("seq", "count"),
            obs_arr_stops=("has_observed_arr", "sum"),
            any_arr_stops=("has_any_arr_delay", "sum"),
        )
    )
    ntes_runs["usable_run"] = (
        (ntes_runs["status"] == "completed")
        & (ntes_runs["run_quality"].fillna(0) >= 0.5)
        & (ntes_runs["obs_arr_stops"] >= 3)
    )

    ntes_agg = (
        ntes_runs.groupby("train_number_clean", as_index=False)
        .agg(
            ntes_total_runs=("start_date", "count"),
            ntes_completed_runs=("status", lambda s: int((s == "completed").sum())),
            ntes_usable_runs=("usable_run", "sum"),
            ntes_winter_runs=("is_winter", "sum"),
            ntes_winter_usable_runs=("usable_run", lambda s: int(s[ntes_runs.loc[s.index, "is_winter"]].sum())),
            ntes_mean_run_quality=("run_quality", "mean"),
            ntes_total_stop_rows=("total_stops", "sum"),
            ntes_reported_arrival_rows=("obs_arr_stops", "sum"),
            ntes_any_arrival_delay_rows=("any_arr_stops", "sum"),
            ntes_first_start_date=("start_date", "min"),
            ntes_last_start_date=("start_date", "max"),
        )
    )
    ntes_agg["ntes_mean_run_quality"] = ntes_agg["ntes_mean_run_quality"].round(3)
    ntes_agg["ntes_reported_arrival_pct"] = (
        100.0 * ntes_agg["ntes_reported_arrival_rows"] / ntes_agg["ntes_total_stop_rows"].clip(lower=1)
    ).round(1)

    # Kaggle winter coverage (kept strictly separate!)
    kag = kaggle_df.copy()
    kag["start_dt"] = pd.to_datetime(kag["start_date"], errors="coerce")
    kag["is_winter"] = kag["start_dt"].dt.month.isin([11, 12, 1, 2])
    kag_runs = (
        kag[kag["is_winter"]]
        .groupby(["train_number_clean", "start_date"], as_index=False)
        .agg(kag_stops=("seq", "count"))
    )
    kag_agg = (
        kag_runs.groupby("train_number_clean", as_index=False)
        .agg(
            kaggle_winter_runs_reconstructed=("start_date", "count"),
            kaggle_winter_stops_reconstructed=("kag_stops", "sum"),
        )
    )

    merged = cand_df.merge(geo_df, on="train_number", how="left")
    merged = merged.merge(
        ntes_agg, left_on="train_number", right_on="train_number_clean", how="left"
    ).drop(columns=["train_number_clean"], errors="ignore")
    merged = merged.merge(
        kag_agg, left_on="train_number", right_on="train_number_clean", how="left"
    ).drop(columns=["train_number_clean"], errors="ignore")

    fill_zero_cols = [
        "ntes_unique_stops",
        "up_core_stops",
        "bihar_core_stops",
        "ntes_total_runs",
        "ntes_completed_runs",
        "ntes_usable_runs",
        "ntes_winter_runs",
        "ntes_winter_usable_runs",
        "ntes_total_stop_rows",
        "ntes_reported_arrival_rows",
        "ntes_any_arrival_delay_rows",
        "kaggle_winter_runs_reconstructed",
        "kaggle_winter_stops_reconstructed",
    ]
    for col in fill_zero_cols:
        merged[col] = merged[col].fillna(0).astype(int)

    merged["covers_both_up_and_bihar"] = (merged["up_core_stops"] >= 4) & (merged["bihar_core_stops"] >= 4)
    merged["selection_score"] = (
        merged["ntes_winter_usable_runs"] * 8
        + merged["ntes_usable_runs"] * 2
        + merged["ntes_reported_arrival_pct"] * 1.5
        + merged["covers_both_up_and_bihar"].astype(int) * 200
        + (merged["up_core_stops"] + merged["bihar_core_stops"]) * 3
    ).round(1)

    merged = merged.sort_values(
        ["selection_score", "ntes_winter_usable_runs", "ntes_reported_arrival_pct"],
        ascending=[False, False, False],
    )
    return merged


def main() -> None:
    with open(DATA_CACHE / "hf_delays" / "hf_file_index.json", "r", encoding="utf-8") as f:
        hf_index = json.load(f)

    cand_df = pd.read_csv(DATA_CACHE / "candidate_trains_up_bihar.csv", dtype={"train_number": str})
    cand_df["train_number"] = cand_df["train_number"].map(clean_train_number)
    candidate_trains = set(cand_df["train_number"])
    print(f"Filtering HF partitions for {len(candidate_trains)} candidate UP/Bihar trains...")

    # 1. NTES configuration (2026-10-10_ -> all 66 daily files, ~105 MB total streamed in memory)
    ntes_cache = DATA_CACHE / "hf_delays" / "ntes_up_bihar_candidates.parquet"
    ntes_stats_path = DATA_CACHE / "hf_delays" / "ntes_audit_stats.json"
    if ntes_cache.exists() and ntes_stats_path.exists():
        ntes_df = pd.read_parquet(ntes_cache)
        with open(ntes_stats_path, "r", encoding="utf-8") as f:
            ntes_summary = json.load(f)
    else:
        ntes_summary, ntes_df = stream_partitions(hf_index["ntes_files"], candidate_trains, "NTES_2026-10-10_")
        ntes_df.to_parquet(ntes_cache, index=False)
        save_json(ntes_summary, ntes_stats_path)

    # 2. Kaggle-converted configuration (2025-02-08_2026-02-07 -> winter partitions + 15th of non-winter months)
    kag_files = [
        p
        for p in hf_index["kaggle_files"]
        if any(f"/{m}/" in p for m in ["2025/02", "2025/11", "2025/12", "2026/01", "2026/02"])
        or p.endswith("-15.parquet")
    ]
    kag_cache = DATA_CACHE / "hf_delays" / "kaggle_winter_up_bihar_candidates.parquet"
    kag_stats_path = DATA_CACHE / "hf_delays" / "kaggle_audit_stats.json"
    if kag_cache.exists() and kag_stats_path.exists():
        kag_df = pd.read_parquet(kag_cache)
        with open(kag_stats_path, "r", encoding="utf-8") as f:
            kag_summary = json.load(f)
    else:
        kag_summary, kag_df = stream_partitions(kag_files, candidate_trains, "Kaggle_2025-02-08_2026-02-07")
        kag_df.to_parquet(kag_cache, index=False)
        save_json(kag_summary, kag_stats_path)

    # Check duplicates in NTES candidate extract
    ntes_dups = int(ntes_df.duplicated(subset=["train_number_clean", "start_date", "seq", "station_code"]).sum())
    kag_dups = int(kag_df.duplicated(subset=["train_number_clean", "start_date", "seq", "station_code"]).sum())

    # Check if Kaggle config really has zero completely on-time runs
    kag_max_delay = kag_df.groupby(["train_number_clean", "start_date"])["arrival_delay_min"].max()
    kag_zero_delay_runs = int((kag_max_delay <= 0).sum())

    audit_summary = {
        "ntes_config": ntes_summary,
        "ntes_candidate_duplicates": ntes_dups,
        "kaggle_config_winter_plus_sample": kag_summary,
        "kaggle_candidate_duplicates": kag_dups,
        "kaggle_runs_with_max_arrival_delay_le_0": kag_zero_delay_runs,
    }
    save_json(audit_summary, DATA_CACHE / "audit_delay_datasets.json")

    route_cov = summarize_candidate_coverage(cand_df, ntes_df, kag_df)
    out_csv = PROJECT_ROOT / "route_coverage.csv"
    route_cov.to_csv(out_csv, index=False)

    print("\n=== HF DELAY AUDIT SUMMARY ===")
    print(json.dumps(audit_summary, indent=2))
    print(f"\nSaved {len(route_cov)} rows to {out_csv}")
    print("\nTop 15 routes by NTES winter usable runs & reported arrivals:")
    cols = [
        "train_number",
        "train_name",
        "train_type",
        "source_code",
        "dest_code",
        "up_bihar_bbox_stops",
        "ntes_total_runs",
        "ntes_usable_runs",
        "ntes_winter_usable_runs",
        "ntes_reported_arrival_pct",
        "ntes_mean_run_quality",
        "kaggle_winter_runs_reconstructed",
    ]
    print(route_cov.head(15)[cols].to_string(index=False))


if __name__ == "__main__":
    main()
