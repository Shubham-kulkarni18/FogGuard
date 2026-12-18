"""Step 10 (Task 5): Second ML experiment comparing Historical, NOAA, and ERA5 models."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
from catboost import CatBoostRegressor
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, root_mean_squared_error
from sklearn.preprocessing import StandardScaler
from xgboost import XGBRegressor

from common import DATA_CACHE, PROJECT_ROOT, save_json

TRAIN_END = "2026-11-18"   # Train: journey_date < 2026-11-18
VAL_END = "2026-11-30"     # Val: 2026-11-18 .. 2026-11-29 | Test: >= 2026-11-30


def prepare_features(df: pd.DataFrame) -> pd.DataFrame:
    """Filter to clean observed arrivals <= 2026-12-12 and engineer strictly causal features."""
    obs = df[
        (df["scheduled_arrival_utc"] <= "2026-12-12T23:59:59Z")
        & (df["arrival_reported"] == True)  # noqa: E712
        & df["arrival_delay_min"].notna()
    ].copy()

    sched_ist = pd.to_datetime(obs["scheduled_arrival_ist"], utc=True).dt.tz_convert("Asia/Kolkata")
    obs["sched_hour"] = sched_ist.dt.hour + sched_ist.dt.minute / 60.0
    obs["day_of_week"] = sched_ist.dt.dayofweek
    obs["is_weekend"] = (obs["day_of_week"] >= 5).astype(int)
    obs["train_id_num"] = obs["train_number"].astype("category").cat.codes.astype(float)

    # Strictly causal expanding historical delay per (train_number, to_station)
    obs = obs.sort_values(["train_number", "to_station", "journey_date", "segment_sequence"]).reset_index(drop=True)
    grp = obs.groupby(["train_number", "to_station"])["arrival_delay_min"]
    obs["hist_station_mean_delay"] = grp.transform(lambda s: s.shift(1).expanding(min_periods=3).mean())
    obs["hist_station_std_delay"] = grp.transform(lambda s: s.shift(1).expanding(min_periods=3).std()).fillna(0.0)
    obs["hist_station_obs_count"] = grp.transform(lambda s: s.shift(1).expanding().count()).fillna(0.0)

    return obs.sort_values(["journey_date", "train_number", "segment_sequence"]).reset_index(drop=True)


def evaluate_suite(
    train_df: pd.DataFrame,
    val_df: pd.DataFrame,
    test_df: pd.DataFrame,
    feature_sets: dict[str, list[str]],
    suite_name: str,
    include_ridge: bool,
) -> list[dict]:
    """Train and evaluate models on identical train/val/test slices."""
    rows = []
    y_tr = train_df["arrival_delay_min"].to_numpy()
    y_val = val_df["arrival_delay_min"].to_numpy()
    y_te = test_df["arrival_delay_min"].to_numpy()

    # 0. Naive historical average baseline
    naive_val_mae = float(mean_absolute_error(y_val, val_df["hist_station_mean_delay"]))
    naive_val_rmse = float(root_mean_squared_error(y_val, val_df["hist_station_mean_delay"]))
    naive_te_mae = float(mean_absolute_error(y_te, test_df["hist_station_mean_delay"]))
    naive_te_rmse = float(root_mean_squared_error(y_te, test_df["hist_station_mean_delay"]))
    rows.append(
        {
            "suite": suite_name,
            "feature_set": "naive_historical_avg",
            "model": "NaiveStationMean",
            "n_train": len(train_df),
            "n_val": len(val_df),
            "n_test": len(test_df),
            "val_mae_min": round(naive_val_mae, 2),
            "val_rmse_min": round(naive_val_rmse, 2),
            "test_mae_min": round(naive_te_mae, 2),
            "test_rmse_min": round(naive_te_rmse, 2),
        }
    )

    for fs_name, cols in feature_sets.items():
        X_tr = train_df[cols].copy()
        X_val = val_df[cols].copy()
        X_te = test_df[cols].copy()

        # Ridge (only when no missing values exist in selected feature set)
        if include_ridge and not X_tr.isna().any().any() and not X_val.isna().any().any() and not X_te.isna().any().any():
            best_alpha, best_v_mae, best_ridge = 10.0, float("inf"), None
            sc = StandardScaler()
            X_tr_s = sc.fit_transform(X_tr)
            X_val_s = sc.transform(X_val)
            X_te_s = sc.transform(X_te)
            for alpha in [1.0, 10.0, 100.0]:
                m = Ridge(alpha=alpha).fit(X_tr_s, y_tr)
                v_mae = float(mean_absolute_error(y_val, m.predict(X_val_s)))
                if v_mae < best_v_mae:
                    best_v_mae, best_alpha, best_ridge = v_mae, alpha, m
            p_val = best_ridge.predict(X_val_s)
            p_te = best_ridge.predict(X_te_s)
            rows.append(
                {
                    "suite": suite_name,
                    "feature_set": fs_name,
                    "model": f"Ridge(alpha={best_alpha:g})",
                    "n_train": len(train_df),
                    "n_val": len(val_df),
                    "n_test": len(test_df),
                    "val_mae_min": round(float(mean_absolute_error(y_val, p_val)), 2),
                    "val_rmse_min": round(float(root_mean_squared_error(y_val, p_val)), 2),
                    "test_mae_min": round(float(mean_absolute_error(y_te, p_te)), 2),
                    "test_rmse_min": round(float(root_mean_squared_error(y_te, p_te)), 2),
                }
            )

        # XGBoost (handles NaN natively without inventing missing values; tuned lightly on val)
        best_xgb, best_xgb_val_mae, best_depth = None, float("inf"), 3
        for depth in [3, 4]:
            xgb = XGBRegressor(
                n_estimators=400,
                max_depth=depth,
                learning_rate=0.04,
                subsample=0.8,
                colsample_bytree=0.8,
                reg_lambda=5.0,
                early_stopping_rounds=30,
                eval_metric="mae",
                random_state=42,
                n_jobs=4,
            )
            xgb.fit(X_tr, y_tr, eval_set=[(X_val, y_val)], verbose=False)
            v_mae = float(mean_absolute_error(y_val, xgb.predict(X_val)))
            if v_mae < best_xgb_val_mae:
                best_xgb_val_mae, best_xgb, best_depth = v_mae, xgb, depth

        p_val_x = best_xgb.predict(X_val)
        p_te_x = best_xgb.predict(X_te)
        rows.append(
            {
                "suite": suite_name,
                "feature_set": fs_name,
                "model": f"XGBoost(depth={best_depth})",
                "n_train": len(train_df),
                "n_val": len(val_df),
                "n_test": len(test_df),
                "val_mae_min": round(float(mean_absolute_error(y_val, p_val_x)), 2),
                "val_rmse_min": round(float(root_mean_squared_error(y_val, p_val_x)), 2),
                "test_mae_min": round(float(mean_absolute_error(y_te, p_te_x)), 2),
                "test_rmse_min": round(float(root_mean_squared_error(y_te, p_te_x)), 2),
            }
        )

        # CatBoost (also handles NaN natively)
        best_cb, best_cb_val_mae, best_cb_depth = None, float("inf"), 4
        for depth in [4, 6]:
            cb = CatBoostRegressor(
                iterations=500,
                depth=depth,
                learning_rate=0.04,
                l2_leaf_reg=6.0,
                loss_function="RMSE",
                eval_metric="MAE",
                random_seed=42,
                verbose=False,
            )
            cb.fit(X_tr, y_tr, eval_set=(X_val, y_val), early_stopping_rounds=40, verbose=False)
            v_mae = float(mean_absolute_error(y_val, cb.predict(X_val)))
            if v_mae < best_cb_val_mae:
                best_cb_val_mae, best_cb, best_cb_depth = v_mae, cb, depth

        p_val_c = best_cb.predict(X_val)
        p_te_c = best_cb.predict(X_te)
        rows.append(
            {
                "suite": suite_name,
                "feature_set": fs_name,
                "model": f"CatBoost(depth={best_cb_depth})",
                "n_train": len(train_df),
                "n_val": len(val_df),
                "n_test": len(test_df),
                "val_mae_min": round(float(mean_absolute_error(y_val, p_val_c)), 2),
                "val_rmse_min": round(float(root_mean_squared_error(y_val, p_val_c)), 2),
                "test_mae_min": round(float(mean_absolute_error(y_te, p_te_c)), 2),
                "test_rmse_min": round(float(root_mean_squared_error(y_te, p_te_c)), 2),
            }
        )

    return rows


def main() -> None:
    df = pd.read_csv(PROJECT_ROOT / "improved_joined_dataset.csv")
    obs = prepare_features(df)

    hist_cols = [
        "train_id_num",
        "segment_sequence",
        "sched_hour",
        "day_of_week",
        "is_weekend",
        "query_lat",
        "query_lon",
        "segment_haversine_km",
        "hist_station_mean_delay",
        "hist_station_std_delay",
        "hist_station_obs_count",
    ]
    noaa_cols = [
        "noaa_station_distance_km",
        "noaa_weather_age_min",
        "noaa_temp_c",
        "noaa_dew_point_c",
        "noaa_dew_point_depression_c",
        "noaa_humidity_pct",
        "noaa_wind_speed_ms",
        "noaa_pres_wx_fog_flag",
        "noaa_pres_wx_mist_flag",
        "noaa_pres_wx_haze_flag",
    ]
    era5_cols = [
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

    feature_sets = {
        "1_historical_only": hist_cols,
        "2_historical_plus_noaa": hist_cols + noaa_cols,
        "3_historical_plus_era5": hist_cols + era5_cols,
        "4_historical_plus_noaa_plus_era5": hist_cols + noaa_cols + era5_cols,
    }

    # Suite A: All records with causal history + ERA5 (99.8% of observed rows; XGBoost/CatBoost handle missing NOAA natively)
    base_ready = obs[hist_cols + era5_cols].notna().all(axis=1)
    df_a = obs[base_ready].copy()
    tr_a = df_a[df_a["journey_date"] < TRAIN_END]
    va_a = df_a[(df_a["journey_date"] >= TRAIN_END) & (df_a["journey_date"] < VAL_END)]
    te_a = df_a[df_a["journey_date"] >= VAL_END]

    results_a = evaluate_suite(
        tr_a, va_a, te_a, feature_sets, suite_name="A_full_era5_overlap_native_nan", include_ridge=True
    )

    # Suite B: Strict complete-case intersection where BOTH NOAA (<=60km) and ERA5 are non-null (excluding wind_speed which is sparser)
    noaa_core = [c for c in noaa_cols if c != "noaa_wind_speed_ms"]
    complete_ready = obs[hist_cols + era5_cols + noaa_core].notna().all(axis=1)
    df_b = obs[complete_ready].copy()
    tr_b = df_b[df_b["journey_date"] < TRAIN_END]
    va_b = df_b[(df_b["journey_date"] >= TRAIN_END) & (df_b["journey_date"] < VAL_END)]
    te_b = df_b[df_b["journey_date"] >= VAL_END]

    fs_b = {
        "1_historical_only": hist_cols,
        "2_historical_plus_noaa": hist_cols + noaa_core,
        "3_historical_plus_era5": hist_cols + era5_cols,
        "4_historical_plus_noaa_plus_era5": hist_cols + noaa_core + era5_cols,
    }
    results_b = evaluate_suite(
        tr_b, va_b, te_b, fs_b, suite_name="B_complete_noaa_era5_intersection", include_ridge=True
    )

    comp_df = pd.DataFrame(results_a + results_b)
    comp_df.to_csv(PROJECT_ROOT / "model_comparison.csv", index=False)

    summary = {
        "splits": {"train_lt": TRAIN_END, "val": f"{TRAIN_END}..{VAL_END}", "test_gte": VAL_END},
        "suite_A_counts": {"train": len(tr_a), "val": len(va_a), "test": len(te_a)},
        "suite_B_counts": {"train": len(tr_b), "val": len(va_b), "test": len(te_b)},
        "test_date_mean_delay_suite_A": round(float(te_a["arrival_delay_min"].mean()), 2),
        "val_date_mean_delay_suite_A": round(float(va_a["arrival_delay_min"].mean()), 2),
        "train_date_mean_delay_suite_A": round(float(tr_a["arrival_delay_min"].mean()), 2),
    }
    save_json(summary, DATA_CACHE / "audit_second_ml_experiment.json")
    print(json.dumps(summary, indent=2))
    print("\n=== MODEL COMPARISON ===")
    print(comp_df.to_string(index=False))


if __name__ == "__main__":
    main()
