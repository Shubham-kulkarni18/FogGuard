"""Step 12 (Task 4): Rolling-origin Task 3 ML experiments separated by Use Case A (Pre-dep) and B (En-route)."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
from catboost import CatBoostRegressor
from sklearn.metrics import mean_absolute_error, median_absolute_error, root_mean_squared_error
from xgboost import XGBRegressor

from common import DATA_CACHE, PROJECT_ROOT, save_json

ROLLING_FOLDS = [
    {"fold": "Fold1_Nov16_23", "train_lt": "2026-11-08", "val_lt": "2026-11-16", "test_lt": "2026-11-24"},
    {"fold": "Fold2_Nov24_Dec02", "train_lt": "2026-11-16", "val_lt": "2026-11-24", "test_lt": "2026-12-03"},
    {"fold": "Fold3_Dec03_12", "train_lt": "2026-11-24", "val_lt": "2026-12-03", "test_lt": "2026-12-13"},
]


def add_calendar_and_id_features(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    sched_ist = pd.to_datetime(out["scheduled_arrival_utc"], utc=True).dt.tz_convert("Asia/Kolkata")
    out["sched_hour"] = sched_ist.dt.hour + sched_ist.dt.minute / 60.0
    out["journey_month_num"] = sched_ist.dt.month
    out["day_of_week"] = sched_ist.dt.dayofweek
    out["is_weekend"] = (out["day_of_week"] >= 5).astype(int)
    out["journey_month_str"] = pd.to_datetime(out["journey_date"]).dt.strftime("%Y-%m")

    # Deterministic ID encoding (no target info)
    train_map = {"13010": 0.0, "13020": 1.0, "15274": 2.0}
    out["train_id_num"] = out["train_number"].map(train_map).fillna(-1.0)
    all_stations = sorted(set(out["from_station"].unique()) | set(out["to_station"].unique()))
    st_map = {s: float(i) for i, s in enumerate(all_stations)}
    out["from_station_id"] = out["from_station"].map(st_map)
    out["to_station_id"] = out["to_station"].map(st_map)
    return out


def journey_cluster_bootstrap_ci(
    df_pred: pd.DataFrame, y_col: str, p_col: str, n_boot: int = 500, seed: int = 42
) -> tuple[float, float, float, float]:
    """Bootstrap 95% CI for MAE and RMSE by resampling complete train journeys."""
    rng = np.random.default_rng(seed)
    groups = [
        (g[y_col].to_numpy(dtype=float), g[p_col].to_numpy(dtype=float))
        for _, g in df_pred.groupby(["train_number", "journey_date"], sort=False)
    ]
    n_g = len(groups)
    if n_g < 2:
        return (np.nan, np.nan, np.nan, np.nan)

    maes = np.empty(n_boot, dtype=float)
    rmses = np.empty(n_boot, dtype=float)
    for b in range(n_boot):
        idxs = rng.integers(0, n_g, size=n_g)
        ys = np.concatenate([groups[i][0] for i in idxs])
        ps = np.concatenate([groups[i][1] for i in idxs])
        err = ps - ys
        maes[b] = np.mean(np.abs(err))
        rmses[b] = np.sqrt(np.mean(err ** 2))

    return (
        round(float(np.percentile(maes, 2.5)), 2),
        round(float(np.percentile(maes, 97.5)), 2),
        round(float(np.percentile(rmses, 2.5)), 2),
        round(float(np.percentile(rmses, 97.5)), 2),
    )


def compute_full_metrics(df_eval: pd.DataFrame, p_col: str = "y_pred") -> dict:
    y = df_eval["arrival_delay_min"].to_numpy(dtype=float)
    p = df_eval[p_col].to_numpy(dtype=float)
    mae = float(mean_absolute_error(y, p))
    rmse = float(root_mean_squared_error(y, p))
    medae = float(median_absolute_error(y, p))
    bias = float(np.mean(p - y))

    # Complete-journey performance: per-journey MAE and final destination stop MAE
    j_maes = df_eval.groupby(["train_number", "journey_date"]).apply(
        lambda g: float(np.mean(np.abs(g[p_col] - g["arrival_delay_min"]))), include_groups=False
    )
    last_stops = df_eval.sort_values("segment_sequence").groupby(["train_number", "journey_date"], as_index=False).tail(1)
    dest_mae = float(mean_absolute_error(last_stops["arrival_delay_min"], last_stops[p_col]))

    mae_lo, mae_hi, rmse_lo, rmse_hi = journey_cluster_bootstrap_ci(df_eval, "arrival_delay_min", p_col)

    return {
        "test_segments": len(df_eval),
        "unique_journeys": int(df_eval[["train_number", "journey_date"]].drop_duplicates().shape[0]),
        "unique_trains": int(df_eval["train_number"].nunique()),
        "unique_stations": int(df_eval["to_station"].nunique()),
        "unique_dates": int(df_eval["journey_date"].nunique()),
        "mae_min": round(mae, 2),
        "mae_ci95_low": mae_lo,
        "mae_ci95_high": mae_hi,
        "rmse_min": round(rmse, 2),
        "rmse_ci95_low": rmse_lo,
        "rmse_ci95_high": rmse_hi,
        "medae_min": round(medae, 2),
        "bias_min": round(bias, 2),
        "journey_mean_mae_min": round(float(j_maes.mean()), 2),
        "final_dest_mae_min": round(dest_mae, 2),
    }


def fit_predict_xgb_val_selected(
    tr: pd.DataFrame, va: pd.DataFrame, te: pd.DataFrame, cols: list[str]
) -> tuple[np.ndarray, np.ndarray, float]:
    y_tr, y_va = tr["arrival_delay_min"].to_numpy(), va["arrival_delay_min"].to_numpy()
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
    return best_model.predict(va[cols]), best_model.predict(te[cols]), best_v_mae


def fit_predict_cb_val_selected(
    tr: pd.DataFrame, va: pd.DataFrame, te: pd.DataFrame, cols: list[str]
) -> tuple[np.ndarray, np.ndarray, float]:
    y_tr, y_va = tr["arrival_delay_min"].to_numpy(), va["arrival_delay_min"].to_numpy()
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
    return best_model.predict(va[cols]), best_model.predict(te[cols]), best_v_mae


def run_rolling_suite(
    df_suite: pd.DataFrame,
    use_case: str,
    suite_label: str,
    naive_col: str,
    model_specs: list[tuple[str, str, list[str]]],
) -> tuple[list[dict], list[dict], list[dict]]:
    """Run all 3 rolling-origin folds on identical records and pool out-of-sample test predictions."""
    comp_rows, by_train_rows, by_month_rows = [], [], []

    # Pre-split folds once so every model sees identical train/val/test rows
    fold_slices = []
    for f in ROLLING_FOLDS:
        tr = df_suite[df_suite["journey_date"] < f["train_lt"]].copy()
        va = df_suite[(df_suite["journey_date"] >= f["train_lt"]) & (df_suite["journey_date"] < f["val_lt"])].copy()
        te = df_suite[(df_suite["journey_date"] >= f["val_lt"]) & (df_suite["journey_date"] < f["test_lt"])].copy()
        fold_slices.append((f["fold"], tr, va, te))

    for model_name, algo, cols in model_specs:
        val_maes = []
        test_frames = []
        for fold_name, tr, va, te in fold_slices:
            te_out = te[["train_number", "journey_date", "journey_month_str", "to_station", "segment_sequence", "arrival_delay_min"]].copy()
            te_out["fold"] = fold_name
            if algo == "naive":
                p_va = va[naive_col].to_numpy()
                p_te = te[naive_col].to_numpy()
                v_mae = float(mean_absolute_error(va["arrival_delay_min"], p_va))
            elif algo == "xgb":
                p_va, p_te, v_mae = fit_predict_xgb_val_selected(tr, va, te, cols)
            elif algo == "catboost":
                p_va, p_te, v_mae = fit_predict_cb_val_selected(tr, va, te, cols)
            else:
                raise ValueError(algo)

            val_maes.append(v_mae)
            te_out["y_pred"] = p_te
            test_frames.append(te_out)

        pooled_te = pd.concat(test_frames, ignore_index=True)
        m_all = compute_full_metrics(pooled_te, "y_pred")
        comp_rows.append(
            {
                "use_case": use_case,
                "suite": suite_label,
                "model_name": model_name,
                "algorithm": algo,
                "mean_val_mae_min": round(float(np.mean(val_maes)), 2),
                **m_all,
            }
        )

        # Metrics by train
        for t_no, grp in pooled_te.groupby("train_number"):
            mt = compute_full_metrics(grp, "y_pred")
            by_train_rows.append({"use_case": use_case, "suite": suite_label, "model_name": model_name, "train_number": t_no, **mt})

        # Metrics by month
        for mo, grp in pooled_te.groupby("journey_month_str"):
            mm = compute_full_metrics(grp, "y_pred")
            by_month_rows.append({"use_case": use_case, "suite": suite_label, "model_name": model_name, "journey_month": mo, **mm})

    return comp_rows, by_train_rows, by_month_rows


def main() -> None:
    raw = pd.read_parquet(DATA_CACHE / "task3_causal_dataset.parquet")
    df = add_calendar_and_id_features(raw)

    # Filter to observed target arrivals inside overlap window
    obs = df[(df["arrival_reported"] == True) & df["arrival_delay_min"].notna()].copy()  # noqa: E712

    # --- USE CASE A: PRE-DEPARTURE (prediction made 1h before origin departure) ---
    base_hist_predep = [
        "train_id_num",
        "from_station_id",
        "to_station_id",
        "segment_sequence",
        "route_progress_pct",
        "elapsed_sched_hours",
        "sched_run_min",
        "prev_dwell_min",
        "sched_hour",
        "journey_month_num",
        "day_of_week",
        "is_weekend",
        "query_lat",
        "query_lon",
        "predep_hist_target_mean",
        "predep_hist_target_std",
        "predep_hist_target_count",
        "predep_hist_prev_mean",
    ]
    predep_origin_era5 = [
        "predep_era5_temp_c",
        "predep_era5_dewpoint_c",
        "predep_era5_dewpoint_dep_c",
        "predep_era5_rh_pct",
        "predep_era5_blh_m",
        "predep_era5_cloud_cover",
        "predep_era5_u10_ms",
        "predep_era5_v10_ms",
        "predep_era5_wind_speed_ms",
    ]
    retro_sched_era5 = [
        "retro_sched_era5_temp_c",
        "retro_sched_era5_dewpoint_c",
        "retro_sched_era5_dewpoint_dep_c",
        "retro_sched_era5_rh_pct",
        "retro_sched_era5_blh_m",
        "retro_sched_era5_cloud_cover",
        "retro_sched_era5_u10_ms",
        "retro_sched_era5_v10_ms",
        "retro_sched_era5_wind_speed_ms",
    ]

    # Require historical + retro ERA5 across all 3 trains (origin_predep_era5 is NaN only for 13010 YNRK, handled natively by XGB)
    predep_ready = obs[base_hist_predep + retro_sched_era5].notna().all(axis=1)
    df_predep = obs[predep_ready].copy()

    specs_predep = [
        ("1_naive_historical_avg", "naive", ["predep_hist_target_mean"]),
        ("2_historical_only_xgb", "xgb", base_hist_predep),
        ("3_historical_only_catboost", "catboost", base_hist_predep),
        ("3b_hist_plus_origin_predep_era5_xgb", "xgb", base_hist_predep + predep_origin_era5),
        ("4_hist_plus_retro_sched_era5_xgb", "xgb", base_hist_predep + retro_sched_era5),
        ("5_hist_plus_retro_sched_era5_catboost", "catboost", base_hist_predep + retro_sched_era5),
    ]
    comp_a, tr_a, mo_a = run_rolling_suite(
        df_predep,
        use_case="A_PreDeparture",
        suite_label="A_PreDeparture_FullReady",
        naive_col="predep_hist_target_mean",
        model_specs=specs_predep,
    )

    # --- USE CASE B: EN-ROUTE (prediction made at prev_act_dep_utc) ---
    base_hist_enroute = [
        "train_id_num",
        "from_station_id",
        "to_station_id",
        "segment_sequence",
        "route_progress_pct",
        "elapsed_sched_hours",
        "sched_run_min",
        "prev_dwell_min",
        "sched_hour",
        "journey_month_num",
        "day_of_week",
        "is_weekend",
        "query_lat",
        "query_lon",
        "enroute_hist_target_mean",
        "enroute_hist_target_std",
        "enroute_hist_target_count",
        "enroute_hist_prev_mean",
    ]
    enroute_era5 = [
        "enroute_era5_temp_c",
        "enroute_era5_dewpoint_c",
        "enroute_era5_dewpoint_dep_c",
        "enroute_era5_rh_pct",
        "enroute_era5_blh_m",
        "enroute_era5_cloud_cover",
        "enroute_era5_u10_ms",
        "enroute_era5_v10_ms",
        "enroute_era5_wind_speed_ms",
    ]
    enroute_operational = [
        "prev_dep_delay_min",
        "prev_arr_delay_min",
        "origin_dep_delay_min",
        "enroute_timetable_slack_min",
        "enroute_causal_p10_run_min",
    ]
    enroute_noaa = [
        "enroute_noaa_dist_km",
        "enroute_noaa_age_min",
        "enroute_noaa_temp_c",
        "enroute_noaa_dew_point_c",
        "enroute_noaa_dew_point_dep_c",
        "enroute_noaa_humidity_pct",
        "enroute_noaa_fog_flag",
        "enroute_noaa_mist_flag",
        "enroute_noaa_haze_flag",
    ]

    enroute_ready = (
        (obs["prev_dep_reported"] == True)  # noqa: E712
        & obs[base_hist_enroute + enroute_era5 + enroute_operational].notna().all(axis=1)
    )
    df_enroute = obs[enroute_ready].copy()

    specs_enroute = [
        ("1_naive_historical_avg", "naive", ["enroute_hist_target_mean"]),
        ("2_historical_only_xgb", "xgb", base_hist_enroute),
        ("3_historical_only_catboost", "catboost", base_hist_enroute),
        ("4_historical_plus_era5_xgb", "xgb", base_hist_enroute + enroute_era5),
        ("5_historical_plus_era5_catboost", "catboost", base_hist_enroute + enroute_era5),
        ("6_historical_plus_operational_xgb", "xgb", base_hist_enroute + enroute_operational),
        ("6b_historical_plus_operational_catboost", "catboost", base_hist_enroute + enroute_operational),
        ("7_historical_plus_era5_plus_operational_xgb", "xgb", base_hist_enroute + enroute_era5 + enroute_operational),
        ("7b_historical_plus_era5_plus_operational_catboost", "catboost", base_hist_enroute + enroute_era5 + enroute_operational),
        ("8_historical_plus_noaa_native_nan_xgb", "xgb", base_hist_enroute + enroute_noaa),
        ("9_historical_plus_op_plus_noaa_native_nan_xgb", "xgb", base_hist_enroute + enroute_operational + enroute_noaa),
    ]
    comp_b1, tr_b1, mo_b1 = run_rolling_suite(
        df_enroute,
        use_case="B_EnRoute",
        suite_label="B1_EnRoute_FullReady_NativeNaN_NOAA",
        naive_col="enroute_hist_target_mean",
        model_specs=specs_enroute,
    )

    # Complete-case NOAA subset in Use Case B
    df_enroute_noaa_cc = df_enroute[df_enroute[enroute_noaa].notna().all(axis=1)].copy()
    specs_enroute_cc = [
        ("1_naive_historical_avg", "naive", ["enroute_hist_target_mean"]),
        ("2_historical_only_xgb", "xgb", base_hist_enroute),
        ("4_historical_plus_era5_xgb", "xgb", base_hist_enroute + enroute_era5),
        ("6_historical_plus_operational_xgb", "xgb", base_hist_enroute + enroute_operational),
        ("7_historical_plus_era5_plus_operational_xgb", "xgb", base_hist_enroute + enroute_era5 + enroute_operational),
        ("8_historical_plus_noaa_complete_xgb", "xgb", base_hist_enroute + enroute_noaa),
        ("9_historical_plus_op_plus_noaa_complete_xgb", "xgb", base_hist_enroute + enroute_operational + enroute_noaa),
    ]
    comp_b2, tr_b2, mo_b2 = run_rolling_suite(
        df_enroute_noaa_cc,
        use_case="B_EnRoute",
        suite_label="B2_EnRoute_NOAA_CompleteCase",
        naive_col="enroute_hist_target_mean",
        model_specs=specs_enroute_cc,
    )

    comp_df = pd.DataFrame(comp_a + comp_b1 + comp_b2)
    by_train_df = pd.DataFrame(tr_a + tr_b1 + tr_b2)
    by_month_df = pd.DataFrame(mo_a + mo_b1 + mo_b2)

    comp_df.to_csv(PROJECT_ROOT / "task3_model_comparison.csv", index=False)
    by_train_df.to_csv(PROJECT_ROOT / "task3_metrics_by_train.csv", index=False)
    by_month_df.to_csv(PROJECT_ROOT / "task3_metrics_by_month.csv", index=False)

    print("=== TASK 3 ROLLING-ORIGIN MODEL COMPARISON ===")
    cols_show = [
        "suite",
        "model_name",
        "test_segments",
        "unique_journeys",
        "mean_val_mae_min",
        "mae_min",
        "mae_ci95_low",
        "mae_ci95_high",
        "rmse_min",
        "medae_min",
        "bias_min",
        "journey_mean_mae_min",
        "final_dest_mae_min",
    ]
    print(comp_df[cols_show].to_string(index=False))


if __name__ == "__main__":
    main()
