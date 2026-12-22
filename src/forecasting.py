"""Bonus A (Daytime Spillover) and Bonus B (4-Week Night Demand Forecast)."""

import duckdb
import numpy as np
import pandas as pd
from scipy import stats
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, root_mean_squared_error
from src.config import DB_PATH, TABLES_DIR, ensure_directories


def run_daytime_spillover(con: duckdb.DuckDBPyConnection) -> dict[str, pd.DataFrame]:
    """Analyze daytime spillover: (1) ITT causal comparison T vs C, (2) Pre/post DiD night-adopters vs non-night users."""
    cust = con.execute("""
        WITH pre AS (
            SELECT
                customer_id,
                COUNT(*) AS pre_day_orders,
                SUM(gmv) AS pre_day_gmv,
                SUM(contribution_margin_inr) AS pre_day_cm
            FROM vw_order_unit_economics
            WHERE since_launch = FALSE AND is_night = FALSE
            GROUP BY customer_id
        ),
        post_day AS (
            SELECT
                customer_id,
                COUNT(*) AS post_day_orders,
                SUM(gmv) AS post_day_gmv,
                SUM(contribution_margin_inr) AS post_day_cm
            FROM vw_order_unit_economics
            WHERE since_launch = TRUE AND is_night = FALSE
            GROUP BY customer_id
        ),
        post_night AS (
            SELECT
                customer_id,
                COUNT(*) AS post_night_orders
            FROM fact_orders_clean
            WHERE since_launch = TRUE AND is_night = TRUE
            GROUP BY customer_id
        )
        SELECT
            ea.customer_id,
            ea.experiment_group,
            CASE WHEN COALESCE(pn.post_night_orders, 0) > 0 THEN 'Night_Adopter' ELSE 'Day_Only_Or_Inactive' END AS cohort,
            COALESCE(pr.pre_day_orders, 0) AS pre_day_orders,
            COALESCE(pr.pre_day_gmv, 0.0) AS pre_day_gmv,
            COALESCE(pr.pre_day_cm, 0.0) AS pre_day_cm,
            COALESCE(pd.post_day_orders, 0) AS post_day_orders,
            COALESCE(pd.post_day_gmv, 0.0) AS post_day_gmv,
            COALESCE(pd.post_day_cm, 0.0) AS post_day_cm,
            COALESCE(pd.post_day_orders, 0) - COALESCE(pr.pre_day_orders, 0) AS delta_day_orders,
            COALESCE(pd.post_day_gmv, 0.0) - COALESCE(pr.pre_day_gmv, 0.0) AS delta_day_gmv,
            COALESCE(pd.post_day_cm, 0.0) - COALESCE(pr.pre_day_cm, 0.0) AS delta_day_cm
        FROM fact_experiment_assignment ea
        LEFT JOIN pre pr ON ea.customer_id = pr.customer_id
        LEFT JOIN post_day pd ON ea.customer_id = pd.customer_id
        LEFT JOIN post_night pn ON ea.customer_id = pn.customer_id;
    """).df()

    # 1. Causal ITT spillover (free_delivery vs control on daytime metrics)
    t = cust[cust["experiment_group"] == "free_delivery"]
    c = cust[cust["experiment_group"] == "control"]
    itt_rows = []
    for col, label in [
        ("post_day_orders", "Post-launch day orders / user"),
        ("post_day_gmv", "Post-launch day GMV / user (INR)"),
        ("post_day_cm", "Post-launch day CM / user (INR)"),
        ("delta_day_orders", "Pre-to-Post change in day orders / user"),
    ]:
        _, p_val = stats.ttest_ind(t[col], c[col], equal_var=False)
        itt_rows.append({
            "comparison": "Causal ITT (Free Delivery vs Control)",
            "metric": label,
            "group_a_mean": round(float(t[col].mean()), 4),
            "group_b_mean": round(float(c[col].mean()), 4),
            "diff": round(float(t[col].mean() - c[col].mean()), 4),
            "p_value": round(float(p_val), 6),
        })

    # 2. Observational Pre/Post DiD (Night Adopters vs Non-Night)
    na = cust[cust["cohort"] == "Night_Adopter"]
    dn = cust[cust["cohort"] == "Day_Only_Or_Inactive"]
    for col, label in [
        ("pre_day_orders", "Pre-launch day orders / user"),
        ("post_day_orders", "Post-launch day orders / user"),
        ("delta_day_orders", "Pre-to-Post change in day orders / user (DiD)"),
        ("delta_day_gmv", "Pre-to-Post change in day GMV / user (INR)"),
        ("delta_day_cm", "Pre-to-Post change in day CM / user (INR)"),
    ]:
        _, p_val = stats.ttest_ind(na[col], dn[col], equal_var=False)
        itt_rows.append({
            "comparison": "Observational DiD (Night Adopters vs Non-Night)",
            "metric": label,
            "group_a_mean": round(float(na[col].mean()), 4),
            "group_b_mean": round(float(dn[col].mean()), 4),
            "diff": round(float(na[col].mean() - dn[col].mean()), 4),
            "p_value": round(float(p_val), 6),
        })

    df_spill = pd.DataFrame(itt_rows)
    df_spill.to_csv(TABLES_DIR / "bonus_daytime_spillover.csv", index=False)
    return {"spillover_summary": df_spill}


def run_night_demand_forecast(con: duckdb.DuckDBPyConnection) -> dict[str, pd.DataFrame]:
    """Bonus B: 4-week (28-day) night demand forecast with time-based validation."""
    daily = con.execute("""
        SELECT
            CAST(date_ist AS DATE) AS ds,
            city_clean AS city,
            COUNT(*) AS night_orders
        FROM fact_orders_clean
        WHERE since_launch = TRUE AND is_night = TRUE
        GROUP BY CAST(date_ist AS DATE), city_clean
        ORDER BY ds, city;
    """).df()
    daily["ds"] = pd.to_datetime(daily["ds"])

    # Total daily series (56 days: 2026-09-28 to 2026-11-22)
    tot = daily.groupby("ds", as_index=False)["night_orders"].sum().sort_values("ds").reset_index(drop=True)
    tot["t"] = np.arange(len(tot))
    tot["dow"] = tot["ds"].dt.dayofweek
    tot["is_weekend"] = tot["dow"].isin([4, 5, 6]).astype(int)

    # Time-based train/test split: first 42 days (6 weeks) train, last 14 days (2 weeks) validation
    train = tot.iloc[:42].copy()
    val = tot.iloc[42:].copy()

    # Baseline 1: Seasonal Naive (same day of week from prior week)
    dow_mean = train.groupby("dow")["night_orders"].mean().to_dict()
    val["pred_baseline"] = val["dow"].map(dow_mean)

    # Model 2: Ridge regression with linear trend + day-of-week one-hot
    X_train = pd.get_dummies(train[["t", "dow"]], columns=["dow"], drop_first=True, dtype=float)
    X_val = pd.get_dummies(val[["t", "dow"]], columns=["dow"], drop_first=True, dtype=float).reindex(columns=X_train.columns, fill_value=0.0)
    model = Ridge(alpha=1.0)
    model.fit(X_train, train["night_orders"])
    val["pred_ridge"] = model.predict(X_val)

    # Validation metrics
    metrics_rows = []
    for col, name in [("pred_baseline", "DOW Mean Baseline"), ("pred_ridge", "Trend + DOW Ridge")]:
        y_true = val["night_orders"].to_numpy()
        y_pred = val[col].to_numpy()
        mae = mean_absolute_error(y_true, y_pred)
        rmse = root_mean_squared_error(y_true, y_pred)
        mape = float(np.mean(np.abs((y_true - y_pred) / y_true)) * 100.0)
        metrics_rows.append({
            "model": name,
            "val_days": len(val),
            "MAE": round(mae, 2),
            "RMSE": round(rmse, 2),
            "MAPE_pct": round(mape, 2),
        })
    val_metrics = pd.DataFrame(metrics_rows)

    # Refit best model (or Ridge) on all 56 days and forecast next 28 days (4 weeks)
    X_full = pd.get_dummies(tot[["t", "dow"]], columns=["dow"], drop_first=True, dtype=float)
    full_model = Ridge(alpha=1.0)
    full_model.fit(X_full, tot["night_orders"])
    resid_std = float(np.std(tot["night_orders"] - full_model.predict(X_full), ddof=X_full.shape[1] + 1))

    future_dates = pd.date_range(tot["ds"].max() + pd.Timedelta(days=1), periods=28, freq="D")
    fut = pd.DataFrame({"ds": future_dates})
    fut["t"] = np.arange(len(tot), len(tot) + 28)
    fut["dow"] = fut["ds"].dt.dayofweek
    X_fut = pd.get_dummies(fut[["t", "dow"]], columns=["dow"], drop_first=True, dtype=float).reindex(columns=X_full.columns, fill_value=0.0)
    fut["forecast_orders"] = np.round(full_model.predict(X_fut), 1)
    fut["ci_95_low"] = np.round(np.maximum(0, fut["forecast_orders"] - 1.96 * resid_std), 1)
    fut["ci_95_high"] = np.round(fut["forecast_orders"] + 1.96 * resid_std, 1)
    fut["forecast_week"] = (np.arange(28) // 7) + 17

    # City-level 4-week forecast
    city_futs = []
    for city, grp in daily.groupby("city"):
        c_df = grp.sort_values("ds").reset_index(drop=True)
        c_df["t"] = np.arange(len(c_df))
        c_df["dow"] = c_df["ds"].dt.dayofweek
        Xc = pd.get_dummies(c_df[["t", "dow"]], columns=["dow"], drop_first=True, dtype=float)
        cm = Ridge(alpha=1.0).fit(Xc, c_df["night_orders"])
        c_std = float(np.std(c_df["night_orders"] - cm.predict(Xc), ddof=Xc.shape[1] + 1))
        Xf = pd.get_dummies(fut[["t", "dow"]], columns=["dow"], drop_first=True, dtype=float).reindex(columns=Xc.columns, fill_value=0.0)
        cf = pd.DataFrame({
            "ds": future_dates,
            "forecast_week": fut["forecast_week"],
            "city": city,
            "forecast_orders": np.round(cm.predict(Xf), 1),
        })
        cf["ci_95_low"] = np.round(np.maximum(0, cf["forecast_orders"] - 1.96 * c_std), 1)
        cf["ci_95_high"] = np.round(cf["forecast_orders"] + 1.96 * c_std, 1)
        city_futs.append(cf)
    city_forecast = pd.concat(city_futs, ignore_index=True)

    val.to_csv(TABLES_DIR / "forecast_validation_actuals.csv", index=False)
    val_metrics.to_csv(TABLES_DIR / "forecast_validation_metrics.csv", index=False)
    fut.to_csv(TABLES_DIR / "forecast_4week_total.csv", index=False)
    city_forecast.to_csv(TABLES_DIR / "forecast_4week_by_city.csv", index=False)

    return {"val_metrics": val_metrics, "forecast_total": fut, "city_forecast": city_forecast}


def run_all_bonuses() -> dict:
    """Run Bonus A and Bonus B."""
    ensure_directories()
    con = duckdb.connect(str(DB_PATH), read_only=True)
    spill = run_daytime_spillover(con)
    fcst = run_night_demand_forecast(con)
    con.close()
    return {**spill, **fcst}


if __name__ == "__main__":
    out = run_all_bonuses()
    print("=== BONUS A: DAYTIME SPILLOVER ===")
    print(out["spillover_summary"].to_string(index=False))
    print("\n=== BONUS B: FORECAST VALIDATION ===")
    print(out["val_metrics"].to_string(index=False))
    print("\n=== BONUS B: 4-WEEK TOTAL FORECAST SUMMARY BY WEEK ===")
    print(out["forecast_total"].groupby("forecast_week")[["forecast_orders", "ci_95_low", "ci_95_high"]].sum().round(1).to_string())
