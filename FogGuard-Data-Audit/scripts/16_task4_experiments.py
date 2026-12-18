"""Step 16 (Task 4 Parts A, B, C, D, F): Fair operational baselines, multi-horizon & weather benchmarks."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
from catboost import CatBoostRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, median_absolute_error, root_mean_squared_error
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from xgboost import XGBRegressor

from common import DATA_CACHE, PROJECT_ROOT, save_json

ROLLING_FOLDS = [
    {"fold": "Fold1_Nov16_23", "train_lt": "2026-11-08", "val_lt": "2026-11-16", "test_lt": "2026-11-24"},
    {"fold": "Fold2_Nov24_Dec02", "train_lt": "2026-11-16", "val_lt": "2026-11-24", "test_lt": "2026-12-03"},
    {"fold": "Fold3_Dec03_12", "train_lt": "2026-11-24", "val_lt": "2026-12-03", "test_lt": "2026-12-13"},
]
HORIZONS = ["H1", "H3", "H6", "H12"]


def prepare_features(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    sched_ist = pd.to_datetime(out["target_sched_arr_utc"], utc=True).dt.tz_convert("Asia/Kolkata")
    pred_ist = pd.to_datetime(out["t_pred_utc"], utc=True).dt.tz_convert("Asia/Kolkata")
    out["target_sched_hour"] = sched_ist.dt.hour + sched_ist.dt.minute / 60.0
    out["pred_hour"] = pred_ist.dt.hour + pred_ist.dt.minute / 60.0
    out["journey_month_num"] = sched_ist.dt.month
    out["day_of_week"] = sched_ist.dt.dayofweek
    out["is_weekend"] = (out["day_of_week"] >= 5).astype(int)

    train_map = {"13010": 0.0, "13020": 1.0, "15274": 2.0}
    out["train_id_num"] = out["train_number"].map(train_map).fillna(-1.0)
    all_st = sorted(set(out["curr_station"].unique()) | set(out["target_station"].unique()))
    st_map = {s: float(i) for i, s in enumerate(all_st)}
    out["curr_station_id"] = out["curr_station"].map(st_map)
    out["target_station_id"] = out["target_station"].map(st_map)
    return out


def paired_journey_bootstrap(
    df_eval: pd.DataFrame,
    y_col: str,
    pred_col: str,
    ref_col: str,
    n_boot: int = 500,
    seed: int = 42,
) -> dict:
    """Compute standalone CIs plus paired journey-clustered 95% CI for MAE(model) - MAE(ref)."""
    rng = np.random.default_rng(seed)
    groups = [
        (
            g[y_col].to_numpy(dtype=float),
            g[pred_col].to_numpy(dtype=float),
            g[ref_col].to_numpy(dtype=float),
        )
        for _, g in df_eval.groupby(["train_number", "journey_date"], sort=False)
    ]
    n_g = len(groups)
    if n_g < 2:
        return {
            "mae_ci95_low": np.nan,
            "mae_ci95_high": np.nan,
            "rmse_ci95_low": np.nan,
            "rmse_ci95_high": np.nan,
            "mae_diff_ci95_low": np.nan,
            "mae_diff_ci95_high": np.nan,
        }

    maes = np.empty(n_boot, dtype=float)
    rmses = np.empty(n_boot, dtype=float)
    diffs = np.empty(n_boot, dtype=float)
    for b in range(n_boot):
        idxs = rng.integers(0, n_g, size=n_g)
        ys = np.concatenate([groups[i][0] for i in idxs])
        ps = np.concatenate([groups[i][1] for i in idxs])
        rs = np.concatenate([groups[i][2] for i in idxs])
        err_p = ps - ys
        err_r = rs - ys
        mae_p = np.mean(np.abs(err_p))
        mae_r = np.mean(np.abs(err_r))
        maes[b] = mae_p
        rmses[b] = np.sqrt(np.mean(err_p ** 2))
        diffs[b] = mae_p - mae_r

    return {
        "mae_ci95_low": round(float(np.percentile(maes, 2.5)), 2),
        "mae_ci95_high": round(float(np.percentile(maes, 97.5)), 2),
        "rmse_ci95_low": round(float(np.percentile(rmses, 2.5)), 2),
        "rmse_ci95_high": round(float(np.percentile(rmses, 97.5)), 2),
        "mae_diff_ci95_low": round(float(np.percentile(diffs, 2.5)), 2),
        "mae_diff_ci95_high": round(float(np.percentile(diffs, 97.5)), 2),
    }


def evaluate_predictions(df_eval: pd.DataFrame, pred_col: str, ref_col: str) -> dict:
    y = df_eval["target_arr_delay_min"].to_numpy(dtype=float)
    p = df_eval[pred_col].to_numpy(dtype=float)
    r = df_eval[ref_col].to_numpy(dtype=float)
    mae = float(mean_absolute_error(y, p))
    ref_mae = float(mean_absolute_error(y, r))
    rmse = float(root_mean_squared_error(y, p))
    medae = float(median_absolute_error(y, p))
    bias = float(np.mean(p - y))
    diff = mae - ref_mae
    pct_imp = 100.0 * (ref_mae - mae) / ref_mae if ref_mae > 0 else 0.0
    cis = paired_journey_bootstrap(df_eval, "target_arr_delay_min", pred_col, ref_col)

    return {
        "test_rows": len(df_eval),
        "unique_journeys": int(df_eval[["train_number", "journey_date"]].drop_duplicates().shape[0]),
        "unique_dates": int(df_eval["journey_date"].nunique()),
        "unique_trains": int(df_eval["train_number"].nunique()),
        "unique_target_stations": int(df_eval["target_station"].nunique()),
        "mae_min": round(mae, 2),
        "mae_ci95_low": cis["mae_ci95_low"],
        "mae_ci95_high": cis["mae_ci95_high"],
        "rmse_min": round(rmse, 2),
        "rmse_ci95_low": cis["rmse_ci95_low"],
        "rmse_ci95_high": cis["rmse_ci95_high"],
        "medae_min": round(medae, 2),
        "bias_min": round(bias, 2),
        "persistence_mae_min": round(ref_mae, 2),
        "mae_diff_vs_persistence": round(diff, 2),
        "mae_diff_ci95_low": cis["mae_diff_ci95_low"],
        "mae_diff_ci95_high": cis["mae_diff_ci95_high"],
        "pct_improvement_vs_persistence": round(pct_imp, 2),
    }


def fit_predict_ridge_val_selected(tr: pd.DataFrame, va: pd.DataFrame, te: pd.DataFrame, cols: list[str]) -> tuple[np.ndarray, float]:
    y_tr, y_va = tr["target_arr_delay_min"].to_numpy(), va["target_arr_delay_min"].to_numpy()
    best_pipe, best_v_mae = None, float("inf")
    for alpha in [1.0, 10.0, 100.0, 500.0]:
        pipe = Pipeline(
            [
                ("imputer", SimpleImputer(strategy="median")),
                ("scaler", StandardScaler()),
                ("ridge", Ridge(alpha=alpha)),
            ]
        )
        pipe.fit(tr[cols], y_tr)
        v_mae = float(mean_absolute_error(y_va, pipe.predict(va[cols])))
        if v_mae < best_v_mae:
            best_v_mae, best_pipe = v_mae, pipe
    return best_pipe.predict(te[cols]), best_v_mae


def fit_predict_xgb_val_selected(tr: pd.DataFrame, va: pd.DataFrame, te: pd.DataFrame, cols: list[str]) -> tuple[np.ndarray, float]:
    y_tr, y_va = tr["target_arr_delay_min"].to_numpy(), va["target_arr_delay_min"].to_numpy()
    best_model, best_v_mae = None, float("inf")
    for depth in [3, 4]:
        for reg_l in [5.0, 15.0]:
            m = XGBRegressor(
                n_estimators=500,
                max_depth=depth,
                learning_rate=0.04,
                subsample=0.8,
                colsample_bytree=0.8,
                reg_lambda=reg_l,
                early_stopping_rounds=30,
                eval_metric="mae",
                random_state=42,
                n_jobs=4,
            )
            m.fit(tr[cols], y_tr, eval_set=[(va[cols], y_va)], verbose=False)
            v_mae = float(mean_absolute_error(y_va, m.predict(va[cols])))
            if v_mae < best_v_mae:
                best_v_mae, best_model = v_mae, m
    return best_model.predict(te[cols]), best_v_mae


def fit_predict_cb_val_selected(tr: pd.DataFrame, va: pd.DataFrame, te: pd.DataFrame, cols: list[str]) -> tuple[np.ndarray, float]:
    y_tr, y_va = tr["target_arr_delay_min"].to_numpy(), va["target_arr_delay_min"].to_numpy()
    best_model, best_v_mae = None, float("inf")
    for depth in [4, 6]:
        for l2 in [5.0, 15.0]:
            m = CatBoostRegressor(
                iterations=600,
                depth=depth,
                learning_rate=0.04,
                l2_leaf_reg=l2,
                loss_function="RMSE",
                eval_metric="MAE",
                random_seed=42,
                verbose=False,
            )
            m.fit(tr[cols], y_tr, eval_set=(va[cols], y_va), early_stopping_rounds=40, verbose=False)
            v_mae = float(mean_absolute_error(y_va, m.predict(va[cols])))
            if v_mae < best_v_mae:
                best_v_mae, best_model = v_mae, m
    return best_model.predict(te[cols]), best_v_mae


def run_horizon_suite(
    df_h: pd.DataFrame,
    suite_name: str,
    horizon: str,
    model_specs: list[tuple[str, str, list[str], bool]],
) -> tuple[list[dict], pd.DataFrame]:
    """Run 3 chronological rolling-origin folds on identical records and return summary + pooled preds."""
    fold_slices = []
    for f in ROLLING_FOLDS:
        tr = df_h[df_h["journey_date"] < f["train_lt"]].copy()
        va = df_h[(df_h["journey_date"] >= f["train_lt"]) & (df_h["journey_date"] < f["val_lt"])].copy()
        te = df_h[(df_h["journey_date"] >= f["val_lt"]) & (df_h["journey_date"] < f["test_lt"])].copy()
        fold_slices.append((f["fold"], tr, va, te))

    base_te = pd.concat([te for _, _, _, te in fold_slices], ignore_index=True)
    pooled_preds = base_te[
        [
            "horizon",
            "train_number",
            "journey_date",
            "curr_station",
            "target_station",
            "is_origin_segment",
            "target_arr_delay_min",
            "curr_dep_delay_min",
            "noaa_fog_or_mist_flag",
        ]
    ].copy()
    pooled_preds["y_persistence"] = pooled_preds["curr_dep_delay_min"]

    rows = []
    for model_name, algo, cols, is_retro in model_specs:
        val_maes = []
        fold_te_preds = []
        for _, tr, va, te in fold_slices:
            if algo == "persistence":
                p_te = te["curr_dep_delay_min"].to_numpy(dtype=float)
                v_mae = float(mean_absolute_error(va["target_arr_delay_min"], va["curr_dep_delay_min"]))
            elif algo == "hist_adj_persistence":
                p_va = va["curr_dep_delay_min"] + va["hist_horizon_delta_median"]
                p_te = (te["curr_dep_delay_min"] + te["hist_horizon_delta_median"]).to_numpy(dtype=float)
                v_mae = float(mean_absolute_error(va["target_arr_delay_min"], p_va))
            elif algo == "ridge":
                p_te, v_mae = fit_predict_ridge_val_selected(tr, va, te, cols)
            elif algo == "xgb":
                p_te, v_mae = fit_predict_xgb_val_selected(tr, va, te, cols)
            elif algo == "catboost":
                p_te, v_mae = fit_predict_cb_val_selected(tr, va, te, cols)
            else:
                raise ValueError(algo)
            val_maes.append(v_mae)
            fold_te_preds.append(p_te)

        pred_col = f"pred_{model_name}"
        pooled_preds[pred_col] = np.concatenate(fold_te_preds)
        metrics = evaluate_predictions(pooled_preds, pred_col, "y_persistence")
        rows.append(
            {
                "suite": suite_name,
                "horizon": horizon,
                "model_name": model_name,
                "algorithm": algo,
                "is_retrospective_only": is_retro,
                "mean_val_mae_min": round(float(np.mean(val_maes)), 2),
                **metrics,
            }
        )

    return rows, pooled_preds


def main() -> None:
    raw = pd.read_parquet(DATA_CACHE / "task4_multihorizon_dataset.parquet")
    df = prepare_features(raw)

    op_cols = [
        "train_id_num",
        "curr_station_id",
        "target_station_id",
        "curr_seq",
        "target_seq",
        "is_origin_segment",
        "curr_dep_delay_min",
        "curr_arr_delay_min",
        "origin_dep_delay_min",
        "future_sched_run_min",
        "future_inter_dwell_min",
        "curr_dwell_min",
        "elapsed_sched_hours",
        "route_progress_curr_pct",
        "route_progress_target_pct",
        "horizon_route_km",
        "target_sched_hour",
        "pred_hour",
        "journey_month_num",
        "day_of_week",
        "is_weekend",
        "hist_target_arr_mean",
        "hist_target_arr_std",
        "hist_horizon_delta_median",
        "hist_horizon_delta_mean",
        "hist_horizon_delta_count",
        "causal_horizon_p10_run_min",
        "horizon_timetable_slack_min",
    ]
    era5_cols = [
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
    noaa_cols = [
        "noaa_dist_km",
        "noaa_age_min",
        "noaa_temp_c",
        "noaa_dew_point_c",
        "noaa_dew_point_dep_c",
        "noaa_humidity_pct",
        "noaa_fog_flag",
        "noaa_mist_flag",
        "noaa_haze_flag",
    ]

    # Required identical-record mask (allows curr_arr_delay_min to be NaN for origin segments!)
    core_req = [
        "curr_dep_delay_min",
        "origin_dep_delay_min",
        "hist_target_arr_mean",
        "hist_target_arr_std",
        "hist_horizon_delta_median",
        "horizon_timetable_slack_min",
        "retro_era5_temp_c",
    ]

    baseline_rows = []
    multihorizon_rows = []
    by_train_rows = []
    weather_rows = []

    # --- PART B: Origin-segment fix comparison on H1 ---
    h1_after = df[(df["horizon"] == "H1") & df[core_req].notna().all(axis=1)].copy()
    h1_before = h1_after[(h1_after["is_origin_segment"] == 0) & h1_after["curr_arr_delay_min"].notna()].copy()

    specs_part_a = [
        ("1_persistence", "persistence", [], False),
        ("2_hist_segment_adj_persistence", "hist_adj_persistence", [], False),
        ("3_ridge_operational", "ridge", op_cols, False),
        ("4_xgboost_operational", "xgb", op_cols, False),
        ("5_catboost_operational", "catboost", op_cols, False),
    ]
    r_before, _ = run_horizon_suite(h1_before, "H1_before_origin_fix", "H1", specs_part_a)
    r_after, _ = run_horizon_suite(h1_after, "H1_after_origin_fix", "H1", specs_part_a)
    baseline_rows.extend(r_before)
    baseline_rows.extend(r_after)

    # --- PART A, C, D, F: Multi-horizon H1, H3, H6, H12 (with origin fix active) ---
    specs_multi = [
        ("1_persistence", "persistence", [], False),
        ("2_hist_segment_adj_persistence", "hist_adj_persistence", [], False),
        ("3_ridge_operational", "ridge", op_cols, False),
        ("4_xgboost_operational", "xgb", op_cols, False),
        ("5_catboost_operational", "catboost", op_cols, False),
        ("6_xgboost_operational_plus_retro_era5", "xgb", op_cols + era5_cols, True),
        ("7_catboost_operational_plus_retro_era5", "catboost", op_cols + era5_cols, True),
    ]

    for h in HORIZONS:
        df_h = df[(df["horizon"] == h) & df[core_req].notna().all(axis=1)].copy()
        r_m, preds_m = run_horizon_suite(df_h, f"{h}_identical_full_set", h, specs_multi)
        multihorizon_rows.extend(r_m)
        if h != "H1":
            baseline_rows.extend([row for row in r_m if row["model_name"] in {s[0] for s in specs_part_a}])

        # By-train breakdown for multi-horizon models
        for t_no, grp_t in preds_m.groupby("train_number"):
            for m_name, _, _, is_retro in specs_multi:
                mt = evaluate_predictions(grp_t, f"pred_{m_name}", "y_persistence")
                by_train_rows.append(
                    {
                        "horizon": h,
                        "train_number": t_no,
                        "model_name": m_name,
                        "is_retrospective_only": is_retro,
                        **mt,
                    }
                )

        # Weather comparison on full horizon set (including NOAA native NaN)
        specs_wx_full = [
            ("1_persistence", "persistence", [], False),
            ("2_operational_only_xgb", "xgb", op_cols, False),
            ("3_operational_plus_retro_era5_xgb", "xgb", op_cols + era5_cols, True),
            ("4_operational_plus_noaa_native_nan_xgb", "xgb", op_cols + noaa_cols, False),
        ]
        r_w1, _ = run_horizon_suite(df_h, f"{h}_weather_full_set", h, specs_wx_full)
        weather_rows.extend(r_w1)

        # Weather comparison on NOAA Complete-Case subset + Fog/Mist vs Non-Fog stratification
        df_h_noaa = df_h[df_h[noaa_cols + ["noaa_fog_or_mist_flag"]].notna().all(axis=1)].copy()
        specs_wx_cc = [
            ("1_persistence", "persistence", [], False),
            ("2_operational_only_xgb", "xgb", op_cols, False),
            ("3_operational_plus_retro_era5_xgb", "xgb", op_cols + era5_cols, True),
            ("4_operational_plus_noaa_complete_xgb", "xgb", op_cols + noaa_cols, False),
        ]
        r_w2, preds_w2 = run_horizon_suite(df_h_noaa, f"{h}_weather_noaa_complete_case", h, specs_wx_cc)
        weather_rows.extend(r_w2)

        for fog_val, label in [(1, f"{h}_noaa_fog_or_mist_FG_BR"), (0, f"{h}_noaa_non_fog")]:
            sub_fog = preds_w2[preds_w2["noaa_fog_or_mist_flag"] == fog_val]
            if len(sub_fog) >= 20:
                for m_name, _, _, is_retro in specs_wx_cc:
                    mf = evaluate_predictions(sub_fog, f"pred_{m_name}", "y_persistence")
                    weather_rows.append(
                        {
                            "suite": label,
                            "horizon": h,
                            "model_name": m_name,
                            "algorithm": "stratified_eval",
                            "is_retrospective_only": is_retro,
                            "mean_val_mae_min": np.nan,
                            **mf,
                        }
                    )

        # Transparent placeholder row for missing historical forecast archive
        weather_rows.append(
            {
                "suite": f"{h}_archived_live_forecasts",
                "horizon": h,
                "model_name": "5_operational_plus_archived_forecast_unavailable",
                "algorithm": "blocked_no_overlapping_forecast_snapshots",
                "is_retrospective_only": False,
                "mean_val_mae_min": np.nan,
                "test_rows": 0,
                "unique_journeys": 0,
                "unique_dates": 0,
                "unique_trains": 0,
                "unique_target_stations": 0,
                "mae_min": np.nan,
                "mae_ci95_low": np.nan,
                "mae_ci95_high": np.nan,
                "rmse_min": np.nan,
                "rmse_ci95_low": np.nan,
                "rmse_ci95_high": np.nan,
                "medae_min": np.nan,
                "bias_min": np.nan,
                "persistence_mae_min": np.nan,
                "mae_diff_vs_persistence": np.nan,
                "mae_diff_ci95_low": np.nan,
                "mae_diff_ci95_high": np.nan,
                "pct_improvement_vs_persistence": np.nan,
            }
        )

    base_df = pd.DataFrame(baseline_rows)
    multi_df = pd.DataFrame(multihorizon_rows)
    train_df = pd.DataFrame(by_train_rows)
    wx_df = pd.DataFrame(weather_rows)

    # task4_metrics_by_horizon.csv summarizes the core operational vs persistence vs retro-ERA5 progression
    horizon_df = multi_df.copy()

    base_df.to_csv(PROJECT_ROOT / "task4_baseline_comparison.csv", index=False)
    multi_df.to_csv(PROJECT_ROOT / "task4_multihorizon_model_comparison.csv", index=False)
    train_df.to_csv(PROJECT_ROOT / "task4_metrics_by_train.csv", index=False)
    horizon_df.to_csv(PROJECT_ROOT / "task4_metrics_by_horizon.csv", index=False)
    wx_df.to_csv(PROJECT_ROOT / "task4_weather_comparison.csv", index=False)

    print("=== PART A & B: FAIR OPERATIONAL BASELINE & ORIGIN FIX ===")
    cols_show = [
        "suite",
        "horizon",
        "model_name",
        "test_rows",
        "unique_journeys",
        "mean_val_mae_min",
        "mae_min",
        "rmse_min",
        "medae_min",
        "bias_min",
        "mae_diff_vs_persistence",
        "mae_diff_ci95_low",
        "mae_diff_ci95_high",
        "pct_improvement_vs_persistence",
    ]
    print(base_df[cols_show].to_string(index=False))

    print("\n=== PART C: MULTI-HORIZON COMPARISON ===")
    print(multi_df[cols_show].to_string(index=False))

    print("\n=== PART D & F: WEATHER & FOG STRATIFIED COMPARISON (XGBoost) ===")
    print(wx_df[wx_df["test_rows"] > 0][cols_show].to_string(index=False))


if __name__ == "__main__":
    main()
