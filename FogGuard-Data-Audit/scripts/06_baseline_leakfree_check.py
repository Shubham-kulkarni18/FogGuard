"""Step 6 (Tasks I, J, K): Data quality checks, leakage audit, and simple baseline comparison."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, root_mean_squared_error
from sklearn.preprocessing import StandardScaler

from common import DATA_CACHE, PROJECT_ROOT, save_json


def audit_ntes_quality_details() -> dict:
    """Inspect observed vs estimated delays, negatives, and extremes in NTES candidate extract."""
    ntes = pd.read_parquet(DATA_CACHE / "hf_delays" / "ntes_up_bihar_candidates.parquet")
    obs = ntes[ntes["arrival_reported"] == True]  # noqa: E712
    est = ntes[ntes["arrival_reported"] == False]  # noqa: E712
    est_with_delay = est[est["arrival_delay_min"].notna()]
    obs_with_delay = obs[obs["arrival_delay_min"].notna()]

    return {
        "ntes_candidate_rows": len(ntes),
        "observed_arrival_rows": len(obs),
        "observed_with_numeric_delay": len(obs_with_delay),
        "observed_delay_mean_min": round(float(obs_with_delay["arrival_delay_min"].mean()), 2),
        "observed_delay_median_min": round(float(obs_with_delay["arrival_delay_min"].median()), 2),
        "observed_negative_early_count": int((obs_with_delay["arrival_delay_min"] < 0).sum()),
        "observed_gt_12h_count": int((obs_with_delay["arrival_delay_min"] > 720).sum()),
        "estimated_arrival_rows": len(est),
        "estimated_with_numeric_delay": len(est_with_delay),
        "estimated_delay_mean_min": round(float(est_with_delay["arrival_delay_min"].mean()), 2) if len(est_with_delay) else None,
        "estimated_delay_median_min": round(float(est_with_delay["arrival_delay_min"].median()), 2) if len(est_with_delay) else None,
    }


def build_causal_historical_features(df: pd.DataFrame) -> pd.DataFrame:
    """Compute strictly causal expanding historical delay stats per to_station (prior dates only)."""
    out = df.sort_values(["journey_date", "segment_sequence"]).copy()
    out["sched_dt"] = pd.to_datetime(out["scheduled_arrival"], utc=True).dt.tz_convert("Asia/Kolkata")
    out["sched_hour"] = out["sched_dt"].dt.hour + out["sched_dt"].dt.minute / 60.0
    out["day_of_week"] = out["sched_dt"].dt.dayofweek
    out["is_weekend"] = (out["day_of_week"] >= 5).astype(int)

    # Expanding mean/std strictly shifted by 1 journey_date per to_station (no same-day or future leakage!)
    out = out.sort_values(["to_station", "journey_date", "segment_sequence"])
    grp = out.groupby("to_station")["arrival_delay_min"]
    out["hist_station_mean_delay"] = grp.transform(lambda s: s.shift(1).expanding(min_periods=3).mean())
    out["hist_station_std_delay"] = grp.transform(lambda s: s.shift(1).expanding(min_periods=3).std()).fillna(0.0)
    out["hist_station_obs_count"] = grp.transform(lambda s: s.shift(1).expanding().count())

    # Dew-point depression (T - Td) is a thermodynamic fog-proximity proxy
    out["dew_point_depression"] = out["temperature"] - out["dew_point"]
    return out.sort_values(["journey_date", "segment_sequence"]).reset_index(drop=True)


def run_baseline_comparison(df: pd.DataFrame) -> dict:
    """Compare historical-only vs historical+weather Ridge baseline on chronological split."""
    # Restrict to overlap window with GHCNh (<= 2026-12-12) and reported (observed) arrivals only
    ov = df[(df["journey_date"] <= "2026-12-12") & (df["arrival_reported"] == True) & df["arrival_delay_min"].notna()].copy()  # noqa: E712
    ov = build_causal_historical_features(ov)

    hist_cols = ["segment_sequence", "sched_hour", "is_weekend", "hist_station_mean_delay", "hist_station_std_delay"]
    wx_cols = ["temperature", "humidity", "dew_point", "dew_point_depression", "weather_station_distance_km"]

    # Coverage stats across overlap observed rows
    hist_ready = ov[hist_cols].notna().all(axis=1)
    wx_thermo_ready = hist_ready & ov[wx_cols].notna().all(axis=1)
    wx_vis_ready = wx_thermo_ready & ov["visibility"].notna()

    coverage = {
        "overlap_observed_rows": int(len(ov)),
        "historical_only_ready_rows": int(hist_ready.sum()),
        "historical_only_coverage_pct": round(100.0 * hist_ready.mean(), 1),
        "historical_plus_thermo_weather_ready_rows": int(wx_thermo_ready.sum()),
        "historical_plus_thermo_weather_coverage_pct": round(100.0 * wx_thermo_ready.mean(), 1),
        "historical_plus_visibility_ready_rows": int(wx_vis_ready.sum()),
        "historical_plus_visibility_coverage_pct": round(100.0 * wx_vis_ready.mean(), 1),
    }

    # Chronological split: train < 2026-11-25, test >= 2026-11-25 (winter holdout)
    split_date = "2026-11-25"
    train_all = ov[(ov["journey_date"] < split_date) & hist_ready].copy()
    test_all = ov[(ov["journey_date"] >= split_date) & hist_ready].copy()

    # Evaluate historical-only on ALL test rows
    scaler_all = StandardScaler()
    X_tr_all = scaler_all.fit_transform(train_all[hist_cols])
    X_te_all = scaler_all.transform(test_all[hist_cols])
    model_all = Ridge(alpha=10.0).fit(X_tr_all, train_all["arrival_delay_min"])
    pred_te_all = model_all.predict(X_te_all)

    # Evaluate historical-only vs historical+weather on the weather-matched subset
    train_wx = ov[(ov["journey_date"] < split_date) & wx_thermo_ready].copy()
    test_wx = ov[(ov["journey_date"] >= split_date) & wx_thermo_ready].copy()

    results = {
        "split_date": split_date,
        "coverage": coverage,
        "full_test_historical_only": {
            "train_rows": int(len(train_all)),
            "test_rows": int(len(test_all)),
            "naive_station_mean_mae_min": round(float(mean_absolute_error(test_all["arrival_delay_min"], test_all["hist_station_mean_delay"])), 2),
            "ridge_hist_mae_min": round(float(mean_absolute_error(test_all["arrival_delay_min"], pred_te_all)), 2),
            "ridge_hist_rmse_min": round(float(root_mean_squared_error(test_all["arrival_delay_min"], pred_te_all)), 2),
        },
    }

    if len(train_wx) >= 50 and len(test_wx) >= 30:
        sc_h = StandardScaler()
        m_h = Ridge(alpha=10.0).fit(sc_h.fit_transform(train_wx[hist_cols]), train_wx["arrival_delay_min"])
        p_h = m_h.predict(sc_h.transform(test_wx[hist_cols]))

        feat_hw = hist_cols + wx_cols
        sc_hw = StandardScaler()
        m_hw = Ridge(alpha=10.0).fit(sc_hw.fit_transform(train_wx[feat_hw]), train_wx["arrival_delay_min"])
        p_hw = m_hw.predict(sc_hw.transform(test_wx[feat_hw]))

        results["weather_matched_subset_comparison"] = {
            "train_rows": int(len(train_wx)),
            "test_rows": int(len(test_wx)),
            "naive_station_mean_mae_min": round(float(mean_absolute_error(test_wx["arrival_delay_min"], test_wx["hist_station_mean_delay"])), 2),
            "ridge_hist_only_mae_min": round(float(mean_absolute_error(test_wx["arrival_delay_min"], p_h)), 2),
            "ridge_hist_only_rmse_min": round(float(root_mean_squared_error(test_wx["arrival_delay_min"], p_h)), 2),
            "ridge_hist_plus_weather_mae_min": round(float(mean_absolute_error(test_wx["arrival_delay_min"], p_hw)), 2),
            "ridge_hist_plus_weather_rmse_min": round(float(root_mean_squared_error(test_wx["arrival_delay_min"], p_hw)), 2),
            "note": (
                "Visibility omitted because only ~2% of Oct-Dec 2026 rows have numeric GHCNh visibility. "
                "Weather features used: temperature, humidity, dew_point, dew_point_depression, distance."
            ),
        }
    else:
        results["weather_matched_subset_comparison"] = {"status": "insufficient_matched_rows"}

    return results


def main() -> None:
    ntes_quality = audit_ntes_quality_details()
    joined_df = pd.read_csv(PROJECT_ROOT / "sample_joined_dataset.csv")
    baseline = run_baseline_comparison(joined_df)

    out = {"ntes_candidate_quality": ntes_quality, "baseline_audit": baseline}
    save_json(out, DATA_CACHE / "audit_baseline_quality.json")
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
